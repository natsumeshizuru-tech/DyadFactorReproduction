"""论文公式使用的矩阵算子。行表示交易日，列表示股票。"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

Panel = pd.DataFrame


def _window(value: int | float) -> int:
    result = math.floor(float(value))
    if result < 1:
        raise ValueError("滚动窗口必须为正整数")
    return result


def finite(value: Panel) -> Panel:
    return value.replace([np.inf, -np.inf], np.nan)


def panel_abs(value: Panel) -> Panel:
    return value.abs()


def panel_log(value: Panel) -> Panel:
    return pd.DataFrame(
        np.log(value.to_numpy(dtype=float)), index=value.index, columns=value.columns
    )


def panel_sign(value: Panel) -> Panel:
    return pd.DataFrame(
        np.sign(value.to_numpy(dtype=float)), index=value.index, columns=value.columns
    )


def rank(value: Panel, *, minimum_sample: int = 20) -> Panel:
    ranked = value.rank(axis=1, method="average", pct=True, na_option="keep")
    return ranked.where(value.notna().sum(axis=1) >= minimum_sample, np.nan)


def delay(value: Panel, periods: int | float = 1) -> Panel:
    return value.shift(_window(periods))


def delta(value: Panel, periods: int | float = 1) -> Panel:
    return value - delay(value, periods)


def ts_sum(value: Panel, window: int | float) -> Panel:
    size = _window(window)
    return value.rolling(size, min_periods=size).sum()


def mean(value: Panel, window: int | float) -> Panel:
    size = _window(window)
    return value.rolling(size, min_periods=size).mean()


def stddev(value: Panel, window: int | float) -> Panel:
    size = _window(window)
    return value.rolling(size, min_periods=size).std(ddof=0)


def correlation(left: Panel, right: Panel, window: int | float) -> Panel:
    size = _window(window)
    return finite(left.rolling(size, min_periods=size).corr(right))


def covariance(left: Panel, right: Panel, window: int | float) -> Panel:
    size = _window(window)
    return finite(left.rolling(size, min_periods=size).cov(right, ddof=0))


def ts_min(value: Panel, window: int | float) -> Panel:
    size = _window(window)
    return value.rolling(size, min_periods=size).min()


def ts_rank(value: Panel, window: int | float) -> Panel:
    size = _window(window)

    def last_rank(row: np.ndarray[tuple[int], np.dtype[np.float64]]) -> float:
        if np.isnan(row[-1]):
            return float("nan")
        return float(pd.Series(row).rank(method="average", pct=True).iloc[-1])

    return value.rolling(size, min_periods=size).apply(last_rank, raw=True)


def signed_power(value: Panel, exponent: float) -> Panel:
    array = value.to_numpy(dtype=float)
    return pd.DataFrame(
        np.sign(array) * np.power(np.abs(array), exponent),
        index=value.index,
        columns=value.columns,
    )


def where(condition: Panel, when_true: Panel | float, when_false: Panel | float) -> Panel:
    return pd.DataFrame(
        np.where(condition, when_true, when_false),
        index=condition.index,
        columns=condition.columns,
    )


def sma(value: Panel, window: int | float, weight: int | float) -> Panel:
    size = _window(window)
    numerator = float(weight)
    if not 0 < numerator <= size:
        raise ValueError("SMA 权重必须位于 (0, window]")
    return value.ewm(alpha=numerator / size, adjust=False, min_periods=size).mean()


def count(condition: Panel, window: int | float) -> Panel:
    return ts_sum(condition.astype(float), window)


def safe_divide(numerator: Panel, denominator: Panel | float) -> Panel:
    if isinstance(denominator, pd.DataFrame):
        denominator = denominator.replace(0, np.nan)
    elif denominator == 0:
        raise ValueError("分母不能为零")
    return finite(numerator / denominator)
