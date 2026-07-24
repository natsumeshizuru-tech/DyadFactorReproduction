from __future__ import annotations

import numpy as np
import pandas as pd

from dyad_factor_reproduction.operators import delay, rank, safe_divide, sma


def _panel() -> pd.DataFrame:
    return pd.DataFrame(
        np.arange(1, 121, dtype=float).reshape(30, 4),
        columns=["A", "B", "C", "D"],
    )


def test_delay_and_safe_divide_keep_shape() -> None:
    panel = _panel()
    result = safe_divide(panel - delay(panel), delay(panel))
    assert result.shape == panel.shape
    assert result.iloc[0].isna().all()


def test_rank_requires_cross_section_by_default() -> None:
    panel = _panel()
    assert rank(panel).isna().all().all()
    ranked = rank(panel, minimum_sample=4)
    assert ranked.iloc[-1].tolist() == [0.25, 0.5, 0.75, 1.0]


def test_chinese_sma_is_bounded_for_positive_input() -> None:
    panel = _panel()
    result = sma(panel, 6, 1)
    assert result.iloc[-1].min() > 0
    assert result.iloc[-1].max() <= panel.iloc[-1].max()
