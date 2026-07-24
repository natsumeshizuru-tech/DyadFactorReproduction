from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_qmt_templates_default_to_no_live_orders() -> None:
    root = Path(__file__).resolve().parents[1]
    mini = _load_module(root / "qmt/miniqmt_factor_strategy.py", "miniqmt_factor_strategy")
    big = _load_module(root / "qmt/bigqmt_xtquant_executor.py", "bigqmt_xtquant_executor")
    assert mini.ENABLE_LIVE_TRADING is False
    assert big.DRY_RUN is True
    assert mini.QUICK_TRADE == 0
