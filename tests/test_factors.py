from __future__ import annotations

import numpy as np
import pandas as pd

from dyad_factor_reproduction.factors import FACTOR_REGISTRY


def _inputs(rows: int = 260, columns: int = 30) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(20260725)
    base = np.cumsum(rng.normal(0, 0.2, size=(rows, columns)), axis=0) + 20
    close = pd.DataFrame(base, columns=[f"S{index:03d}" for index in range(columns)])
    open_price = close * (
        1 + pd.DataFrame(rng.normal(0, 0.005, close.shape), columns=close.columns)
    )
    high = pd.DataFrame(np.maximum(open_price, close), columns=close.columns) * 1.01
    low = pd.DataFrame(np.minimum(open_price, close), columns=close.columns) * 0.99
    volume = pd.DataFrame(rng.lognormal(14, 0.3, close.shape), columns=close.columns)
    amount = volume * close
    return {
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "amount": amount,
        "vwap": amount / volume,
        "pre_close": close.shift(1),
        "returns": close.pct_change(fill_method=None),
    }


def test_all_43_registered_factors_execute_on_synthetic_panel() -> None:
    inputs = _inputs()
    assert len(FACTOR_REGISTRY) == 43
    for code, definition in FACTOR_REGISTRY.items():
        result = definition.calculate(inputs)
        assert result.shape == inputs["close"].shape, code
        assert int(result.notna().sum().sum()) > 0, code


def test_paper_counts_are_explicit() -> None:
    worldquant = [code for code in FACTOR_REGISTRY if code.startswith("wq_")]
    gtja = [code for code in FACTOR_REGISTRY if code.startswith("gtja_")]
    assert len(worldquant) == 15
    assert len(gtja) == 28
