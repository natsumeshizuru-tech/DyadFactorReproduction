"""MiniQMT 因子选股模板。默认仅打印计划，不发送真实委托。"""

import csv
import datetime
import hashlib
import os

ENABLE_LIVE_TRADING = False
ACCOUNT_ID = ""
ACCOUNT_TYPE = "STOCK"
FACTOR_CODE = "gtja_alpha014"
SIGNAL_FILE = os.path.join(os.path.dirname(__file__), "..", "outputs", "最新因子信号.csv")
TOP_N = 10
MAX_SINGLE_WEIGHT = 0.10
STRATEGY_NAME = "DyadFactorReproduction"
QUICK_TRADE = 0


def init(ContextInfo):
    """初始化股票池；实盘仍保持关闭。"""
    rows = load_signals(SIGNAL_FILE, FACTOR_CODE)
    symbols = [row["股票代码"] for row in rows[:TOP_N]]
    if hasattr(ContextInfo, "set_universe"):
        ContextInfo.set_universe(symbols)
    print("[初始化] 因子=%s 股票数=%d 实盘=%s" % (FACTOR_CODE, len(symbols), ENABLE_LIVE_TRADING))


def handlebar(ContextInfo):
    """在每个交易日仅处理一次目标权重。"""
    trade_date = context_trade_date(ContextInfo)
    rows = load_signals(SIGNAL_FILE, FACTOR_CODE)
    if not rows:
        raise RuntimeError("信号文件中没有指定因子")
    signal_date = str(rows[0]["交易日"])
    if signal_date != trade_date:
        print("[阻止] 信号日期=%s，当前日期=%s" % (signal_date, trade_date))
        return
    targets = equal_weight_targets(rows[:TOP_N])
    for symbol, weight in targets:
        user_order_id = idempotent_order_id(trade_date, FACTOR_CODE, symbol, weight)
        print("[目标] %s 权重=%.4f 委托ID=%s" % (symbol, weight, user_order_id))
        if ENABLE_LIVE_TRADING:
            submit_target_weight(ContextInfo, symbol, weight, user_order_id)


def load_signals(path, factor_code):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["因子代码"] == factor_code]
    return sorted(rows, key=lambda row: float(row["方向调整分数"]), reverse=True)


def equal_weight_targets(rows):
    if not rows:
        return []
    weight = min(1.0 / len(rows), MAX_SINGLE_WEIGHT)
    return [(row["股票代码"], weight) for row in rows]


def submit_target_weight(ContextInfo, symbol, weight, user_order_id):
    if not ACCOUNT_ID:
        raise RuntimeError("实盘前必须在本地填写 ACCOUNT_ID")
    api = globals().get("passorder")
    if api is None:
        raise RuntimeError("当前 MiniQMT 环境没有注入 passorder")
    api(
        23,
        1101,
        ACCOUNT_ID,
        symbol,
        5,
        -1,
        weight,
        STRATEGY_NAME,
        QUICK_TRADE,
        user_order_id,
        ContextInfo,
    )


def context_trade_date(ContextInfo):
    if hasattr(ContextInfo, "get_bar_timetag"):
        raw = str(ContextInfo.get_bar_timetag(ContextInfo.barpos))
        digits = "".join(character for character in raw if character.isdigit())
        if len(digits) >= 8:
            return digits[:8]
    return datetime.datetime.now().strftime("%Y%m%d")


def idempotent_order_id(trade_date, factor_code, symbol, weight):
    payload = "%s|%s|%s|%.8f" % (trade_date, factor_code, symbol, weight)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
