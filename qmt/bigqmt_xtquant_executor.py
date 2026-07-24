"""大 QMT 外部 Python 执行模板。默认 DRY_RUN=True。"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path

DRY_RUN = True
FACTOR_CODE = "gtja_alpha014"
TOP_N = 10
MAX_SINGLE_WEIGHT = 0.10
MAX_TOTAL_WEIGHT = 0.95


@dataclass(frozen=True)
class Target:
    stock_code: str
    target_weight: float
    signal_date: str
    order_id: str


def load_targets(signal_file: Path, factor_code: str = FACTOR_CODE) -> list[Target]:
    with signal_file.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["因子代码"] == factor_code]
    rows.sort(key=lambda row: float(row["方向调整分数"]), reverse=True)
    selected = rows[:TOP_N]
    if not selected:
        raise ValueError(f"没有找到因子信号：{factor_code}")
    weight = min(1 / len(selected), MAX_SINGLE_WEIGHT, MAX_TOTAL_WEIGHT / len(selected))
    targets = []
    for row in selected:
        payload = f"{row['交易日']}|{factor_code}|{row['股票代码']}|{weight:.8f}"
        targets.append(
            Target(
                stock_code=row["股票代码"],
                target_weight=weight,
                signal_date=row["交易日"],
                order_id=hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24],
            )
        )
    return targets


def build_order_plan(
    targets: list[Target],
    *,
    total_asset: float,
    latest_prices: dict[str, float],
    current_positions: dict[str, int],
) -> list[dict[str, float | int | str]]:
    """按 100 股取整，先返回卖单再返回买单。"""

    orders: list[dict[str, float | int | str]] = []
    target_by_symbol = {target.stock_code: target for target in targets}
    symbols = sorted(set(current_positions) | set(target_by_symbol))
    for symbol in symbols:
        price = float(latest_prices.get(symbol, 0))
        if price <= 0:
            continue
        target = target_by_symbol.get(symbol)
        weight = 0.0 if target is None else target.target_weight
        target_shares = int(total_asset * weight / price / 100) * 100
        current_shares = int(current_positions.get(symbol, 0))
        delta_shares = target_shares - current_shares
        if delta_shares == 0:
            continue
        orders.append(
            {
                "股票代码": symbol,
                "方向": "买入" if delta_shares > 0 else "卖出",
                "数量": abs(delta_shares),
                "参考价格": price,
                "目标权重": weight,
                "委托ID": "清仓" if target is None else target.order_id,
            }
        )
    return sorted(orders, key=lambda row: 0 if row["方向"] == "卖出" else 1)


def connect_and_submit(order_plan: list[dict[str, float | int | str]]) -> None:
    """接入券商前必须在 local_config.py 填写 userdata 路径与账户。"""

    if DRY_RUN:
        for order in order_plan:
            print(order)
        return
    try:
        from local_config import ACCOUNT_ID, SESSION_ID, USERDATA_PATH
        from xtquant.xttrader import XtQuantTrader
        from xtquant.xttype import StockAccount
    except ImportError as exc:
        raise RuntimeError("大 QMT 实盘需要 xtquant 和不提交 Git 的 local_config.py") from exc

    trader = XtQuantTrader(USERDATA_PATH, SESSION_ID)
    trader.start()
    if trader.connect() != 0:
        raise RuntimeError("连接大 QMT 失败")
    account = StockAccount(ACCOUNT_ID)
    if trader.subscribe(account) != 0:
        raise RuntimeError("订阅交易账户失败")
    raise RuntimeError("安全保护：请根据券商版本补齐异步委托回报处理后再开放真实委托")
