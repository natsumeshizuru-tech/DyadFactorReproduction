"""批量运行本地因子复现并保存可审计结果。"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from dyad_factor_reproduction.data import (
    audit_daily_database,
    load_daily_panels,
    select_liquid_universe,
)
from dyad_factor_reproduction.factors import FACTOR_REGISTRY, factor_catalog


@dataclass(frozen=True, slots=True)
class ReproductionConfig:
    """固定股票池与评价窗口配置。"""

    selection_start: int = 20220101
    selection_end: int = 20221231
    history_start: int = 20220101
    evaluation_start: int = 20230101
    evaluation_end: int = 20251231
    universe_size: int = 200
    minimum_selection_observations: int = 120
    minimum_cross_section: int = 50
    quantile: float = 0.2

    def validate(self) -> None:
        if not self.selection_end < self.evaluation_start:
            raise ValueError("股票池选择期必须严格早于因子评价期")
        if not self.history_start <= self.selection_start:
            raise ValueError("历史数据开始日期不能晚于股票池选择期")
        if not 0 < self.quantile < 0.5:
            raise ValueError("分组比例必须位于 (0, 0.5)")


def _spearman_row(factor: pd.Series, future_return: pd.Series, minimum: int) -> float:
    valid = factor.notna() & future_return.notna()
    if int(valid.sum()) < minimum:
        return float("nan")
    factor_rank = factor[valid].rank(method="average")
    return_rank = future_return[valid].rank(method="average")
    return float(factor_rank.corr(return_rank, method="pearson"))


def _spread_row(
    factor: pd.Series,
    future_return: pd.Series,
    *,
    minimum: int,
    quantile: float,
) -> float:
    valid = factor.notna() & future_return.notna()
    if int(valid.sum()) < minimum:
        return float("nan")
    ranks = factor[valid].rank(method="average", pct=True)
    upper = future_return[valid][ranks >= 1 - quantile]
    lower = future_return[valid][ranks <= quantile]
    if upper.empty or lower.empty:
        return float("nan")
    return float(upper.mean() - lower.mean())


def _maximum_drawdown(returns: pd.Series) -> float:
    clean = returns.dropna().clip(lower=-0.999)
    if clean.empty:
        return float("nan")
    equity = (1 + clean).cumprod()
    drawdown = equity / equity.cummax() - 1
    return float(drawdown.min())


def evaluate_one_factor(
    factor_code: str,
    factor_panel: pd.DataFrame,
    future_return: pd.DataFrame,
    *,
    evaluation_start: int,
    evaluation_end: int,
    minimum_cross_section: int,
    quantile: float,
) -> tuple[dict[str, int | float | str], pd.DataFrame]:
    """计算日度 RankIC 与原始方向的分组多空收益。"""

    evaluation_factor = factor_panel.loc[evaluation_start:evaluation_end]
    evaluation_return = future_return.reindex(index=evaluation_factor.index)
    daily_ic = pd.Series(
        [
            _spearman_row(
                evaluation_factor.loc[trade_date],
                evaluation_return.loc[trade_date],
                minimum_cross_section,
            )
            for trade_date in evaluation_factor.index
        ],
        index=evaluation_factor.index,
        dtype=float,
        name="秩相关系数",
    )
    daily_spread = pd.Series(
        [
            _spread_row(
                evaluation_factor.loc[trade_date],
                evaluation_return.loc[trade_date],
                minimum=minimum_cross_section,
                quantile=quantile,
            )
            for trade_date in evaluation_factor.index
        ],
        index=evaluation_factor.index,
        dtype=float,
        name="多空收益",
    )

    valid_observations = int(evaluation_factor.notna().sum().sum())
    possible_observations = int(evaluation_factor.shape[0] * evaluation_factor.shape[1])
    mean_ic = float(daily_ic.mean())
    ic_std = float(daily_ic.std(ddof=0))
    annualized_icir = float(mean_ic / ic_std * math.sqrt(252)) if ic_std > 0 else float("nan")
    mean_spread = float(daily_spread.mean())
    definition = FACTOR_REGISTRY[factor_code]
    summary: dict[str, int | float | str] = {
        "因子代码": factor_code,
        "来源论文": definition.paper,
        "公式": definition.expression,
        "有效观测数": valid_observations,
        "覆盖率": valid_observations / possible_observations if possible_observations else 0.0,
        "有效IC交易日": int(daily_ic.notna().sum()),
        "平均RankIC": mean_ic,
        "RankIC标准差": ic_std,
        "年化ICIR": annualized_icir,
        "IC为正比例": float((daily_ic.dropna() > 0).mean()),
        "日均多空收益": mean_spread,
        "年化多空收益_算术": mean_spread * 252,
        "多空最大回撤": _maximum_drawdown(daily_spread),
        "评价开始": evaluation_start,
        "评价结束": evaluation_end,
        "状态": "已在本地数据执行",
    }
    daily = pd.DataFrame(
        {
            "交易日": evaluation_factor.index.astype(int),
            "因子代码": factor_code,
            "秩相关系数": daily_ic.to_numpy(),
            "多空收益": daily_spread.to_numpy(),
            "横截面有效数": evaluation_factor.notna().sum(axis=1).to_numpy(),
        }
    )
    return summary, daily


def _latest_signals(
    factor_panels: dict[str, pd.DataFrame],
    summaries: pd.DataFrame,
    *,
    as_of_date: int,
    top_n: int = 20,
) -> pd.DataFrame:
    rows: list[dict[str, int | float | str]] = []
    summary_by_code = summaries.set_index("因子代码")
    for code, panel in factor_panels.items():
        eligible_panel = panel.loc[:as_of_date]
        cross_section_counts = eligible_panel.notna().sum(axis=1)
        valid_dates = cross_section_counts[cross_section_counts >= top_n].index
        if valid_dates.empty:
            continue
        trade_date = int(valid_dates[-1])
        values = panel.loc[trade_date].dropna()
        if not isinstance(values, pd.Series):
            raise TypeError(f"{code} 最新截面不是 Series")
        if values.empty:
            continue
        raw_rank = values.rank(method="average", pct=True)
        mean_ic = float(str(summary_by_code.loc[code, "平均RankIC"]))
        direction = 1 if mean_ic >= 0 else -1
        adjusted = raw_rank if direction > 0 else 1 - raw_rank
        for symbol in adjusted.nlargest(top_n).index:
            rows.append(
                {
                    "交易日": trade_date,
                    "因子代码": code,
                    "股票代码": str(symbol),
                    "原始因子值": float(values[symbol]),
                    "原始截面分位": float(raw_rank[symbol]),
                    "研究期方向": direction,
                    "方向调整分数": float(adjusted[symbol]),
                    "研究期平均RankIC": mean_ic,
                }
            )
    return pd.DataFrame(rows)


def run_reproduction(
    database: Path,
    output_dir: Path,
    config: ReproductionConfig | None = None,
) -> dict[str, object]:
    """运行全部可执行因子并写入中文结果文件。"""

    settings = config or ReproductionConfig()
    settings.validate()
    output_dir.mkdir(parents=True, exist_ok=True)

    audit = audit_daily_database(database)
    universe = select_liquid_universe(
        database,
        selection_start=settings.selection_start,
        selection_end=settings.selection_end,
        size=settings.universe_size,
        minimum_observations=settings.minimum_selection_observations,
    )
    panels = load_daily_panels(
        database,
        universe,
        start_date=settings.history_start,
        end_date=settings.evaluation_end + 10000,
    )
    open_price = panels.fields["open"]
    future_open_to_open = open_price.shift(-2) / open_price.shift(-1) - 1

    factor_panels: dict[str, pd.DataFrame] = {}
    summaries: list[dict[str, int | float | str]] = []
    daily_results: list[pd.DataFrame] = []
    for code, definition in FACTOR_REGISTRY.items():
        factor_panel = definition.calculate(panels.fields)
        factor_panels[code] = factor_panel
        summary, daily = evaluate_one_factor(
            code,
            factor_panel,
            future_open_to_open,
            evaluation_start=settings.evaluation_start,
            evaluation_end=settings.evaluation_end,
            minimum_cross_section=settings.minimum_cross_section,
            quantile=settings.quantile,
        )
        summaries.append(summary)
        daily_results.append(daily)

    summary_frame = pd.DataFrame(summaries).sort_values(
        "平均RankIC", key=lambda values: values.abs(), ascending=False
    )
    daily_frame = pd.concat(daily_results, ignore_index=True)
    signals = _latest_signals(
        factor_panels,
        summary_frame,
        as_of_date=settings.evaluation_end,
    )
    catalog = factor_catalog()

    summary_frame.to_csv(output_dir / "因子评价汇总.csv", index=False, encoding="utf-8-sig")
    daily_frame.to_csv(output_dir / "因子日度指标.csv", index=False, encoding="utf-8-sig")
    signals.to_csv(output_dir / "最新因子信号.csv", index=False, encoding="utf-8-sig")
    catalog.to_csv(output_dir / "可执行因子清单.csv", index=False, encoding="utf-8-sig")
    (output_dir / "股票池.txt").write_text("\n".join(universe) + "\n", encoding="utf-8")
    (output_dir / "数据质量审计.json").write_text(
        json.dumps(audit.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    metadata = {
        "状态": "方法复现",
        "数据指纹": panels.fingerprint,
        "配置": asdict(settings),
        "股票数量": len(universe),
        "可执行因子数量": len(FACTOR_REGISTRY),
        "数据审计": audit.to_dict(),
        "重要限制": [
            "股票池是评价期前成交额选出的固定流动性样本，不是论文原始股票池。",
            "未使用历史行业分类和历史指数成分快照，不做行业中性化。",
            "研究期方向来自同一评价样本，只供研究展示，不应直接视作样本外交易结论。",
            "未计入佣金、滑点、涨跌停、停牌后复牌成交约束和容量冲击。",
        ],
    }
    (output_dir / "运行元数据.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "summary": summary_frame,
        "daily": daily_frame,
        "signals": signals,
        "catalog": catalog,
        "metadata": metadata,
    }
