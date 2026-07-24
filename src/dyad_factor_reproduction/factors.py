"""当前 DyadResearch 日线字段可以执行的论文因子源码。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from dyad_factor_reproduction.operators import (
    Panel,
    correlation,
    count,
    covariance,
    delay,
    delta,
    finite,
    mean,
    panel_abs,
    panel_log,
    panel_sign,
    rank,
    safe_divide,
    signed_power,
    sma,
    stddev,
    ts_min,
    ts_rank,
    ts_sum,
)

Calculator = Callable[[Mapping[str, Panel]], Panel]


@dataclass(frozen=True, slots=True)
class FactorDefinition:
    """单个论文因子的可审计定义。"""

    code: str
    paper: str
    title: str
    expression: str
    required_fields: tuple[str, ...]
    history: int
    calculator: Calculator

    def calculate(self, fields: Mapping[str, Panel]) -> Panel:
        missing = sorted(set(self.required_fields) - fields.keys())
        if missing:
            raise KeyError(f"{self.code} 缺少输入字段：{missing}")
        result = finite(self.calculator(fields))
        if not isinstance(result, pd.DataFrame):
            raise TypeError(f"{self.code} 没有返回 DataFrame")
        return result


def _panel_max(value: Panel, floor: float) -> Panel:
    return pd.DataFrame(
        np.maximum(value.to_numpy(dtype=float), floor),
        index=value.index,
        columns=value.columns,
    )


def _gtja_alpha143(fields: Mapping[str, Panel]) -> Panel:
    close = fields["close"]
    output = close.copy() * np.nan
    if len(close.index) == 0:
        return output
    output.iloc[0] = 1.0
    for position in range(1, len(close.index)):
        previous_factor = output.iloc[position - 1].fillna(1.0)
        previous_close = close.iloc[position - 1]
        current_close = close.iloc[position]
        one_day_return = (current_close - previous_close) / previous_close.replace(0, np.nan)
        output.iloc[position] = np.where(
            current_close > previous_close,
            previous_factor * one_day_return,
            previous_factor,
        )
    return output


WQ = "WorldQuant《101 Formulaic Alphas》"
GTJA = "国泰君安《基于短周期价量特征的多因子选股体系》"


FACTOR_REGISTRY: dict[str, FactorDefinition] = {}


def _add(
    code: str,
    paper: str,
    expression: str,
    fields: tuple[str, ...],
    history: int,
    calculator: Calculator,
) -> None:
    FACTOR_REGISTRY[code] = FactorDefinition(
        code=code,
        paper=paper,
        title=f"{paper.split('《', 1)[0]} {code.split('_')[-1].upper()}",
        expression=expression,
        required_fields=fields,
        history=history,
        calculator=calculator,
    )


# WorldQuant：当前日线字段可直接计算的 15 个公式。
_add(
    "wq_alpha002",
    WQ,
    "-1 * correlation(rank(delta(log(volume), 2)), rank((close-open)/open), 6)",
    ("open", "close", "volume"),
    8,
    lambda f: (
        -correlation(
            rank(delta(panel_log(f["volume"].where(f["volume"] > 0)), 2)),
            rank(safe_divide(f["close"] - f["open"], f["open"])),
            6,
        )
    ),
)
_add(
    "wq_alpha003",
    WQ,
    "-1 * correlation(rank(open), rank(volume), 10)",
    ("open", "volume"),
    10,
    lambda f: -correlation(rank(f["open"]), rank(f["volume"]), 10),
)
_add(
    "wq_alpha004",
    WQ,
    "-1 * ts_rank(rank(low), 9)",
    ("low",),
    9,
    lambda f: -ts_rank(rank(f["low"]), 9),
)
_add(
    "wq_alpha005",
    WQ,
    "rank(open-mean(vwap,10)) * -1 * abs(rank(close-vwap))",
    ("open", "close", "vwap"),
    10,
    lambda f: rank(f["open"] - mean(f["vwap"], 10)) * -panel_abs(rank(f["close"] - f["vwap"])),
)
_add(
    "wq_alpha006",
    WQ,
    "-1 * correlation(open, volume, 10)",
    ("open", "volume"),
    10,
    lambda f: -correlation(f["open"], f["volume"], 10),
)
_add(
    "wq_alpha012",
    WQ,
    "sign(delta(volume,1)) * -1 * delta(close,1)",
    ("close", "volume"),
    2,
    lambda f: panel_sign(delta(f["volume"], 1)) * -delta(f["close"], 1),
)
_add(
    "wq_alpha013",
    WQ,
    "-1 * rank(covariance(rank(close), rank(volume), 5))",
    ("close", "volume"),
    5,
    lambda f: -rank(covariance(rank(f["close"]), rank(f["volume"]), 5)),
)
_add(
    "wq_alpha015",
    WQ,
    "-1 * sum(rank(correlation(rank(high), rank(volume), 3)), 3)",
    ("high", "volume"),
    5,
    lambda f: -ts_sum(rank(correlation(rank(f["high"]), rank(f["volume"]), 3)), 3),
)
_add(
    "wq_alpha018",
    WQ,
    "-1 * rank(stddev(abs(close-open),5)+(close-open)+correlation(close,open,10))",
    ("open", "close"),
    10,
    lambda f: (
        -rank(
            stddev(panel_abs(f["close"] - f["open"]), 5)
            + (f["close"] - f["open"])
            + correlation(f["close"], f["open"], 10)
        )
    ),
)
_add(
    "wq_alpha020",
    WQ,
    "-1*rank(open-delay(high,1))*rank(open-delay(close,1))*rank(open-delay(low,1))",
    ("open", "high", "low", "close"),
    2,
    lambda f: (
        -rank(f["open"] - delay(f["high"], 1))
        * rank(f["open"] - delay(f["close"], 1))
        * rank(f["open"] - delay(f["low"], 1))
    ),
)
_add(
    "wq_alpha037",
    WQ,
    "rank(correlation(delay(open-close,1),close,200))+rank(open-close)",
    ("open", "close"),
    201,
    lambda f: (
        rank(correlation(delay(f["open"] - f["close"], 1), f["close"], 200))
        + rank(f["open"] - f["close"])
    ),
)
_add(
    "wq_alpha042",
    WQ,
    "rank(vwap-close) / rank(vwap+close)",
    ("close", "vwap"),
    1,
    lambda f: safe_divide(rank(f["vwap"] - f["close"]), rank(f["vwap"] + f["close"])),
)
_add(
    "wq_alpha054",
    WQ,
    "-1*((low-close)*(open**5))/((low-high)*(close**5))",
    ("open", "high", "low", "close"),
    1,
    lambda f: (
        -safe_divide(
            (f["low"] - f["close"]) * (f["open"] ** 5),
            (f["low"] - f["high"]) * (f["close"] ** 5),
        )
    ),
)
_add(
    "wq_alpha065",
    WQ,
    "-1*rank(correlation(open,mean(volume,60),6))*rank(open-ts_min(open,14))",
    ("open", "volume"),
    65,
    lambda f: (
        -rank(correlation(f["open"], mean(f["volume"], 60), 6))
        * rank(f["open"] - ts_min(f["open"], 14))
    ),
)
_add(
    "wq_alpha101",
    WQ,
    "(close-open)/(high-low+0.001)",
    ("open", "high", "low", "close"),
    1,
    lambda f: safe_divide(f["close"] - f["open"], f["high"] - f["low"] + 0.001),
)


# 国泰君安短周期价量因子：当前日线字段可直接计算的 28 个公式。
_add(
    "gtja_alpha001",
    GTJA,
    "-1*correlation(rank(delta(log(volume),1)),rank((close-open)/open),6)",
    ("open", "close", "volume"),
    7,
    lambda f: (
        -correlation(
            rank(delta(panel_log(f["volume"].where(f["volume"] > 0)), 1)),
            rank(safe_divide(f["close"] - f["open"], f["open"])),
            6,
        )
    ),
)
_add(
    "gtja_alpha002",
    GTJA,
    "-1*delta(((close-low)-(high-close))/(high-low),1)",
    ("high", "low", "close"),
    2,
    lambda f: (
        -delta(
            safe_divide((f["close"] - f["low"]) - (f["high"] - f["close"]), f["high"] - f["low"]),
            1,
        )
    ),
)
_add(
    "gtja_alpha006",
    GTJA,
    "-1*rank(sign(delta(open*0.85+high*0.15,4)))",
    ("open", "high"),
    5,
    lambda f: -rank(panel_sign(delta(f["open"] * 0.85 + f["high"] * 0.15, 4))),
)
_add(
    "gtja_alpha008",
    GTJA,
    "-1*rank(delta(((high+low)/2)*0.2+vwap*0.8,4))",
    ("high", "low", "vwap"),
    5,
    lambda f: -rank(delta(((f["high"] + f["low"]) / 2) * 0.2 + f["vwap"] * 0.8, 4)),
)
_add(
    "gtja_alpha009",
    GTJA,
    "sma((mid-delay(mid,1))*(high-low)/volume,7,2)",
    ("high", "low", "volume"),
    8,
    lambda f: sma(
        safe_divide(
            ((f["high"] + f["low"]) / 2 - delay((f["high"] + f["low"]) / 2, 1))
            * (f["high"] - f["low"]),
            f["volume"],
        ),
        7,
        2,
    ),
)
_add(
    "gtja_alpha013",
    GTJA,
    "signed_power(high*low,0.5)-vwap",
    ("high", "low", "vwap"),
    1,
    lambda f: signed_power(f["high"] * f["low"], 0.5) - f["vwap"],
)
_add(
    "gtja_alpha014",
    GTJA,
    "close-delay(close,5)",
    ("close",),
    6,
    lambda f: f["close"] - delay(f["close"], 5),
)
_add(
    "gtja_alpha015",
    GTJA,
    "open/delay(close,1)-1",
    ("open", "close"),
    2,
    lambda f: safe_divide(f["open"], delay(f["close"], 1)) - 1,
)
_add(
    "gtja_alpha018",
    GTJA,
    "close/delay(close,5)",
    ("close",),
    6,
    lambda f: safe_divide(f["close"], delay(f["close"], 5)),
)
_add(
    "gtja_alpha020",
    GTJA,
    "(close-delay(close,6))/delay(close,6)*100",
    ("close",),
    7,
    lambda f: safe_divide(f["close"] - delay(f["close"], 6), delay(f["close"], 6)) * 100,
)
_add(
    "gtja_alpha031",
    GTJA,
    "(close-mean(close,12))/mean(close,12)*100",
    ("close",),
    12,
    lambda f: safe_divide(f["close"] - mean(f["close"], 12), mean(f["close"], 12)) * 100,
)
_add(
    "gtja_alpha034",
    GTJA,
    "mean(close,12)/close",
    ("close",),
    12,
    lambda f: safe_divide(mean(f["close"], 12), f["close"]),
)
_add(
    "gtja_alpha053",
    GTJA,
    "count(close>delay(close,1),12)/12*100",
    ("close",),
    13,
    lambda f: count(f["close"] > delay(f["close"], 1), 12) / 12 * 100,
)
_add(
    "gtja_alpha058",
    GTJA,
    "count(close>delay(close,1),20)/20*100",
    ("close",),
    21,
    lambda f: count(f["close"] > delay(f["close"], 1), 20) / 20 * 100,
)
_add(
    "gtja_alpha065",
    GTJA,
    "mean(close,6)/close",
    ("close",),
    6,
    lambda f: safe_divide(mean(f["close"], 6), f["close"]),
)
_add(
    "gtja_alpha066",
    GTJA,
    "(close-mean(close,6))/mean(close,6)*100",
    ("close",),
    6,
    lambda f: safe_divide(f["close"] - mean(f["close"], 6), mean(f["close"], 6)) * 100,
)
_add("gtja_alpha070", GTJA, "stddev(amount,6)", ("amount",), 6, lambda f: stddev(f["amount"], 6))
_add(
    "gtja_alpha071",
    GTJA,
    "(close-mean(close,24))/mean(close,24)*100",
    ("close",),
    24,
    lambda f: safe_divide(f["close"] - mean(f["close"], 24), mean(f["close"], 24)) * 100,
)
_add(
    "gtja_alpha080",
    GTJA,
    "(volume-delay(volume,5))/delay(volume,5)*100",
    ("volume",),
    6,
    lambda f: safe_divide(f["volume"] - delay(f["volume"], 5), delay(f["volume"], 5)) * 100,
)
_add("gtja_alpha081", GTJA, "sma(volume,21,2)", ("volume",), 21, lambda f: sma(f["volume"], 21, 2))
_add(
    "gtja_alpha088",
    GTJA,
    "(close-delay(close,20))/delay(close,20)*100",
    ("close",),
    21,
    lambda f: safe_divide(f["close"] - delay(f["close"], 20), delay(f["close"], 20)) * 100,
)
_add("gtja_alpha095", GTJA, "stddev(amount,20)", ("amount",), 20, lambda f: stddev(f["amount"], 20))
_add("gtja_alpha097", GTJA, "stddev(volume,10)", ("volume",), 10, lambda f: stddev(f["volume"], 10))
_add("gtja_alpha100", GTJA, "stddev(volume,20)", ("volume",), 20, lambda f: stddev(f["volume"], 20))
_add(
    "gtja_alpha102",
    GTJA,
    "sma(max(volume-delay(volume,1),0),6,1)/sma(abs(volume-delay(volume,1)),6,1)*100",
    ("volume",),
    7,
    lambda f: (
        safe_divide(
            sma(_panel_max(f["volume"] - delay(f["volume"], 1), 0), 6, 1),
            sma(panel_abs(f["volume"] - delay(f["volume"], 1)), 6, 1),
        )
        * 100
    ),
)
_add(
    "gtja_alpha106",
    GTJA,
    "close-delay(close,20)",
    ("close",),
    21,
    lambda f: f["close"] - delay(f["close"], 20),
)
_add("gtja_alpha143", GTJA, "SELF 递归公式", ("close",), 2, _gtja_alpha143)
_add(
    "gtja_alpha191",
    GTJA,
    "correlation(mean(volume,20),low,5)+(high+low)/2-close",
    ("high", "low", "close", "volume"),
    24,
    lambda f: (
        correlation(mean(f["volume"], 20), f["low"], 5) + (f["high"] + f["low"]) / 2 - f["close"]
    ),
)


def factor_catalog() -> pd.DataFrame:
    """返回适合写入中文报告的因子清单。"""

    return pd.DataFrame(
        [
            {
                "因子代码": factor.code,
                "来源论文": factor.paper,
                "公式": factor.expression,
                "所需字段": ", ".join(factor.required_fields),
                "最少历史交易日": factor.history,
                "状态": "可执行",
            }
            for factor in FACTOR_REGISTRY.values()
        ]
    )
