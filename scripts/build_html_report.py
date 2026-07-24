"""把已验证结果整理为 Data Analytics 标准 HTML 报告输入。"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs"
REPORTS = ROOT / "reports"


def _records(frame: pd.DataFrame) -> list[dict[str, object]]:
    return json.loads(frame.to_json(orient="records", force_ascii=False))


def main() -> None:
    summary = pd.read_csv(OUTPUT / "因子评价汇总.csv")
    daily = pd.read_csv(OUTPUT / "因子日度指标.csv")
    metadata = json.loads((OUTPUT / "运行元数据.json").read_text(encoding="utf-8"))
    generated_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    top = summary.iloc[0]
    headline = pd.DataFrame(
        [
            {
                "因子数量": len(summary),
                "股票数量": int(metadata["股票数量"]),
                "最高绝对RankIC因子": str(top["因子代码"]),
                "最高绝对RankIC": float(abs(top["平均RankIC"])),
                "重复主键数": int(metadata["数据审计"]["duplicate_key_count"]),
            }
        ]
    )
    top15 = summary.assign(绝对RankIC=summary["平均RankIC"].abs()).nlargest(15, "绝对RankIC")
    top15 = top15[["因子代码", "来源论文", "平均RankIC", "年化ICIR", "覆盖率", "绝对RankIC"]]

    top5 = summary.assign(绝对RankIC=summary["平均RankIC"].abs()).nlargest(5, "绝对RankIC")
    direction = dict(zip(top5["因子代码"], np.sign(top5["平均RankIC"]), strict=True))
    daily_top = daily[daily["因子代码"].isin(top5["因子代码"])].copy()
    daily_top["方向调整收益"] = daily_top.apply(
        lambda row: row["多空收益"] * direction[row["因子代码"]], axis=1
    )
    equity = daily_top.pivot(index="交易日", columns="因子代码", values="方向调整收益")
    equity = (1 + equity.fillna(0).clip(lower=-0.999)).cumprod()
    sampled = equity.iloc[::5].copy()
    if sampled.index[-1] != equity.index[-1]:
        sampled = pd.concat([sampled, equity.iloc[[-1]]])
    equity_long = sampled.reset_index().melt(
        id_vars="交易日", var_name="因子代码", value_name="累计净值"
    )
    equity_long["交易日"] = pd.to_datetime(
        equity_long["交易日"].astype(str), format="%Y%m%d"
    ).dt.strftime("%Y-%m-%d")
    equity_long["研究期方向"] = equity_long["因子代码"].map(direction)

    detail = summary.head(20)[
        [
            "因子代码",
            "来源论文",
            "平均RankIC",
            "年化ICIR",
            "IC为正比例",
            "年化多空收益_算术",
            "多空最大回撤",
            "覆盖率",
            "有效IC交易日",
        ]
    ]

    source_queries = {
        "headline_source": "SELECT * FROM headline",
        "rankic_source": "SELECT * FROM top15_rankic ORDER BY 绝对RankIC DESC",
        "equity_source": "SELECT * FROM equity_top5 ORDER BY 交易日, 因子代码",
        "detail_source": "SELECT * FROM factor_detail ORDER BY ABS(平均RankIC) DESC",
    }
    frames = {
        "headline": headline,
        "top15_rankic": top15,
        "equity_top5": equity_long,
        "factor_detail": detail,
    }
    with sqlite3.connect(":memory:") as connection:
        for table_name, frame in frames.items():
            frame.to_sql(table_name, connection, index=False, if_exists="replace")
        datasets = {
            dataset_name: _records(pd.read_sql_query(source_queries[source_id], connection))
            for dataset_name, source_id in (
                ("headline", "headline_source"),
                ("top15_rankic", "rankic_source"),
                ("equity_top5", "equity_source"),
                ("factor_detail", "detail_source"),
            )
        }

    manifest_sources = [
        {
            "id": source_id,
            "label": "本项目已验证因子输出",
            "path": "outputs/因子评价汇总.csv",
        }
        for source_id in source_queries
    ]
    sources = [
        {
            "id": source_id,
            "path": "outputs/因子评价汇总.csv",
            "query": {
                "engine": "SQLite",
                "sql": sql,
                "description": "从已验证结果构建对应的报告快照数据集。",
                "language": "sql",
                "executed_at": generated_at,
                "tables_used": [sql.split("FROM ", 1)[1].split(" ", 1)[0]],
                "filters": [
                    "股票池选择期：2022-01-01 至 2022-12-31",
                    "评价期：2023-01-01 至 2025-12-31",
                    "固定流动性样本：200 只",
                ],
                "metric_definitions": {
                    "平均RankIC": "每日因子与下一期开盘到开盘收益的 Spearman 秩相关均值",
                    "年化ICIR": "平均RankIC / RankIC标准差 × sqrt(252)",
                    "多空收益": "原始因子最高20%股票平均收益减最低20%股票平均收益",
                },
            },
        }
        for source_id, sql in source_queries.items()
    ]
    artifact = {
        "surface": "report",
        "manifest": {
            "version": 1,
            "surface": "report",
            "title": "DyadResearch 本地数据因子复现报告",
            "description": "43 个可执行价量因子的中文方法复现、数据验证与 QMT 交付说明。",
            "generatedAt": generated_at,
            "filters": [],
            "cards": [
                {
                    "id": "factor_count",
                    "description": "在本地数据上实际执行并产生评价结果的公式数量。",
                    "dataset": "headline",
                    "sourceId": "headline_source",
                    "metrics": [{"label": "已执行因子", "field": "因子数量", "format": "number"}],
                },
                {
                    "id": "universe_count",
                    "description": "使用评价期开始前成交额选出的固定流动性样本。",
                    "dataset": "headline",
                    "sourceId": "headline_source",
                    "metrics": [{"label": "固定股票池", "field": "股票数量", "format": "number"}],
                },
                {
                    "id": "top_ic",
                    "description": "43 个因子中样本内平均 RankIC 绝对值最高的数值。",
                    "dataset": "headline",
                    "sourceId": "headline_source",
                    "metrics": [
                        {
                            "label": "最高绝对 RankIC",
                            "field": "最高绝对RankIC",
                            "format": "number",
                        }
                    ],
                },
                {
                    "id": "duplicate_count",
                    "description": "全库按 symbol 与 ts 检查的重复记录数量。",
                    "dataset": "headline",
                    "sourceId": "headline_source",
                    "metrics": [{"label": "重复主键", "field": "重复主键数", "format": "number"}],
                },
            ],
            "charts": [
                {
                    "id": "rankic_chart",
                    "title": "平均 RankIC 绝对值前 15 个因子",
                    "subtitle": "2023–2025，固定 200 股样本；正负表示公式原始方向。",
                    "type": "bar",
                    "dataset": "top15_rankic",
                    "sourceId": "rankic_source",
                    "valueFormat": "number",
                    "encodings": {
                        "x": {"field": "因子代码", "type": "nominal", "label": "因子代码"},
                        "y": {
                            "field": "平均RankIC",
                            "type": "quantitative",
                            "label": "平均 RankIC",
                            "format": "number",
                        },
                        "tooltip": [
                            {
                                "field": "年化ICIR",
                                "type": "quantitative",
                                "label": "年化 ICIR",
                                "format": "number",
                            },
                            {
                                "field": "覆盖率",
                                "type": "quantitative",
                                "label": "覆盖率",
                                "format": "percent",
                            },
                        ],
                    },
                },
                {
                    "id": "equity_chart",
                    "title": "绝对 RankIC 前五因子的方向调整多空累计净值",
                    "subtitle": "每五个交易日取一个展示点；方向来自同一研究期，不是样本外信号。",
                    "type": "line",
                    "dataset": "equity_top5",
                    "sourceId": "equity_source",
                    "valueFormat": "number",
                    "encodings": {
                        "x": {"field": "交易日", "type": "temporal", "label": "交易日"},
                        "y": {
                            "field": "累计净值",
                            "type": "quantitative",
                            "label": "累计净值",
                            "format": "number",
                        },
                        "color": {"field": "因子代码", "type": "nominal", "label": "因子代码"},
                        "tooltip": [
                            {
                                "field": "研究期方向",
                                "type": "quantitative",
                                "label": "研究期方向",
                                "format": "number",
                            }
                        ],
                    },
                },
            ],
            "tables": [
                {
                    "id": "factor_table",
                    "title": "因子评价明细（绝对 RankIC 前 20）",
                    "subtitle": "所有指标均为 2023–2025 固定 200 股样本内描述。",
                    "dataset": "factor_detail",
                    "sourceId": "detail_source",
                    "defaultSort": {"field": "平均RankIC", "direction": "desc"},
                    "columns": [
                        {"field": "因子代码", "label": "因子代码", "type": "text"},
                        {"field": "来源论文", "label": "来源论文", "type": "text"},
                        {"field": "平均RankIC", "label": "平均 RankIC", "format": "number"},
                        {"field": "年化ICIR", "label": "年化 ICIR", "format": "number"},
                        {"field": "IC为正比例", "label": "IC 为正比例", "format": "percent"},
                        {
                            "field": "年化多空收益_算术",
                            "label": "年化多空收益（算术）",
                            "format": "percent",
                        },
                        {"field": "多空最大回撤", "label": "多空最大回撤", "format": "percent"},
                        {"field": "覆盖率", "label": "覆盖率", "format": "percent"},
                        {"field": "有效IC交易日", "label": "有效 IC 交易日", "format": "number"},
                    ],
                }
            ],
            "sources": manifest_sources,
            "blocks": [
                {
                    "id": "title",
                    "type": "markdown",
                    "body": "# DyadResearch 本地数据因子复现报告",
                },
                {
                    "id": "technical_summary",
                    "type": "markdown",
                    "body": (
                        "## 技术摘要\n\n"
                        f"- 已在只读日线库上实际执行 **{len(summary)} 个因子**，其中 "
                        "WorldQuant 15 个、国泰君安 28 个。\n"
                        f"- 样本内平均 RankIC 绝对值最高的是 **{top['因子代码']}**（"
                        f"{abs(float(top['平均RankIC'])):.4f}）；这只是描述性排序。\n"
                        "- 数据主键没有重复；5,352 行非正价格已转为缺失值。\n"
                        "- 综合结论为 **可分享，但必须附带限制**：本报告不是论文原始数值复刻，"
                        "也不构成实盘收益承诺。"
                    ),
                },
                {
                    "id": "metrics",
                    "type": "metric-strip",
                    "cardIds": ["factor_count", "universe_count", "top_ic", "duplicate_count"],
                },
                {
                    "id": "finding_rankic",
                    "type": "markdown",
                    "body": (
                        "## 因子方向与量级存在差异\n\n"
                        "下图比较平均 RankIC 绝对值前 15 的公式。正负方向保留原始公式含义，"
                        "不因表现好坏自动翻转。多个公式同时检验会放大偶然排名，因此图中靠前"
                        "不等于统计显著或未来可交易。"
                    ),
                },
                {"id": "rankic", "type": "chart", "chartId": "rankic_chart"},
                {
                    "id": "finding_equity",
                    "type": "markdown",
                    "body": (
                        "## 多空路径显示收益并不稳定\n\n"
                        "为观察路径，把平均 RankIC 为负的公式反向后绘制累计净值。该方向使用同一"
                        "研究期估计，存在样本内偏差；图形的主要用途是暴露波动、回撤和阶段失效，"
                        "而不是证明可直接部署。"
                    ),
                },
                {"id": "equity", "type": "chart", "chartId": "equity_chart"},
                {
                    "id": "scope",
                    "type": "markdown",
                    "body": (
                        "## 数据、样本与指标定义\n\n"
                        "股票池使用 2022 年成交额预先选出的固定 200 股样本，评价期为 2023–2025。"
                        "因子在收盘后形成，收益为下一交易日开盘建仓、再下一交易日开盘平仓。"
                        "RankIC 是每日 Spearman 秩相关；多空收益为原始因子最高 20% 减最低 20%。"
                    ),
                },
                {"id": "detail", "type": "table", "tableId": "factor_table"},
                {
                    "id": "method",
                    "type": "markdown",
                    "body": (
                        "## 方法实现可从源码与 Notebook 复核\n\n"
                        "公式实现位于 `src/dyad_factor_reproduction/factors.py`，矩阵算子位于 "
                        "`operators.py`。已执行 Notebook 同时保存输入指纹、表格和图形。MiniQMT "
                        "与大 QMT 模板只读取 2025-12-31 的完整截面信号，默认禁止真实委托。"
                    ),
                },
                {
                    "id": "limitations",
                    "type": "markdown",
                    "body": (
                        "## 限制与稳健性边界\n\n"
                        "- 股票池不是论文原始指数或市场域。\n"
                        "- 缺少历史 PIT 行业分类和指数成分快照，未做行业中性化。\n"
                        "- 未计佣金、滑点、冲击成本、涨跌停、T+1 与容量。\n"
                        "- 同期方向估计和 43 因子多重比较会抬高样本内选择偏差。\n"
                        "- 因此当前结论属于方法复现，不是严格论文结果复现。"
                    ),
                },
                {
                    "id": "next_steps",
                    "type": "markdown",
                    "body": (
                        "## 建议下一步\n\n"
                        "1. 使用滚动训练、验证和测试窗口决定因子方向与组合权重。\n"
                        "2. 补齐历史 PIT 行业、指数成分与可交易状态数据。\n"
                        "3. 加入佣金、滑点、涨跌停、T+1 和容量模型。\n"
                        "4. 先在 QMT 模拟账户验证代码、持仓、委托回报和幂等控制。"
                    ),
                },
                {
                    "id": "questions",
                    "type": "markdown",
                    "body": (
                        "## 仍需回答的问题\n\n"
                        "样本外方向是否稳定？加入行业中性化和交易成本后结果如何变化？不同股票池"
                        "与调仓频率是否一致？这些问题需要新增数据和独立测试窗口才能回答。"
                    ),
                },
            ],
        },
        "snapshot": {
            "version": 1,
            "generatedAt": generated_at,
            "status": "ready",
            "datasets": datasets,
            "accessIssues": [],
        },
        "sources": sources,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / "artifact.json"
    path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已生成：{path}")


if __name__ == "__main__":
    main()
