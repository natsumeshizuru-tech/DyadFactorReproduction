"""以只读方式加载 DyadResearch 日线数据。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = (
    "symbol",
    "ts",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "pre_close",
    "suspend_flag",
)


@dataclass(frozen=True, slots=True)
class DataAudit:
    """用于报告的数据质量审计摘要。"""

    database_name: str
    row_count: int
    symbol_count: int
    start_date: int
    end_date: int
    duplicate_key_count: int
    invalid_price_count: int
    negative_volume_count: int
    null_open_count: int
    null_close_count: int
    database_size_bytes: int
    sha256: str

    def to_dict(self) -> dict[str, int | str]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PanelData:
    """按交易日 × 股票排列的行情矩阵。"""

    fields: dict[str, pd.DataFrame]
    symbols: tuple[str, ...]
    start_date: int
    end_date: int
    fingerprint: str


def _readonly_connection(database: Path) -> sqlite3.Connection:
    resolved = database.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"找不到 DyadResearch 日线数据库：{resolved}")
    connection = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def _file_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def audit_daily_database(database: Path) -> DataAudit:
    """检查数据覆盖、主键重复和关键字段有效性。"""

    resolved = database.resolve()
    with _readonly_connection(resolved) as connection:
        columns = {
            str(row["name"]) for row in connection.execute("PRAGMA table_info(bars)").fetchall()
        }
        missing = sorted(set(REQUIRED_COLUMNS) - columns)
        if missing:
            raise ValueError(f"bars 表缺少字段：{missing}")

        summary = connection.execute(
            "SELECT COUNT(*) AS rows, COUNT(DISTINCT symbol) AS symbols, "
            "MIN(trade_date) AS start_date, MAX(trade_date) AS end_date, "
            "SUM(CASE WHEN open IS NULL THEN 1 ELSE 0 END) AS null_open, "
            "SUM(CASE WHEN close IS NULL THEN 1 ELSE 0 END) AS null_close, "
            "SUM(CASE WHEN open <= 0 OR high <= 0 OR low <= 0 OR close <= 0 "
            "THEN 1 ELSE 0 END) AS invalid_price, "
            "SUM(CASE WHEN volume < 0 THEN 1 ELSE 0 END) AS negative_volume "
            "FROM bars"
        ).fetchone()
        duplicates = connection.execute(
            "SELECT COALESCE(SUM(c - 1), 0) FROM "
            "(SELECT COUNT(*) AS c FROM bars GROUP BY symbol, ts HAVING c > 1)"
        ).fetchone()[0]

    return DataAudit(
        database_name=resolved.name,
        row_count=int(summary["rows"]),
        symbol_count=int(summary["symbols"]),
        start_date=int(summary["start_date"]),
        end_date=int(summary["end_date"]),
        duplicate_key_count=int(duplicates),
        invalid_price_count=int(summary["invalid_price"] or 0),
        negative_volume_count=int(summary["negative_volume"] or 0),
        null_open_count=int(summary["null_open"] or 0),
        null_close_count=int(summary["null_close"] or 0),
        database_size_bytes=resolved.stat().st_size,
        sha256=_file_sha256(resolved),
    )


def select_liquid_universe(
    database: Path,
    *,
    selection_start: int,
    selection_end: int,
    size: int = 200,
    minimum_observations: int = 120,
) -> tuple[str, ...]:
    """仅使用评价期之前的数据选择固定流动性股票池。"""

    if selection_start > selection_end:
        raise ValueError("股票池选择开始日期不能晚于结束日期")
    if size < 20:
        raise ValueError("股票池至少需要 20 只股票")
    sql = (
        "SELECT symbol, AVG(amount) AS average_amount, COUNT(*) AS observations "
        "FROM bars WHERE trade_date BETWEEN ? AND ? "
        "AND amount > 0 AND close > 0 AND volume > 0 "
        "AND (symbol LIKE '%.SZ' OR symbol LIKE '%.SH') "
        "GROUP BY symbol HAVING observations >= ? "
        "ORDER BY average_amount DESC, symbol ASC LIMIT ?"
    )
    with _readonly_connection(database) as connection:
        rows = connection.execute(
            sql, (selection_start, selection_end, minimum_observations, size)
        ).fetchall()
    symbols = tuple(str(row["symbol"]) for row in rows)
    if len(symbols) < 20:
        raise ValueError(f"可用股票仅 {len(symbols)} 只，无法进行稳健横截面评价")
    return symbols


def load_daily_panels(
    database: Path,
    symbols: tuple[str, ...],
    *,
    start_date: int,
    end_date: int,
) -> PanelData:
    """加载并转换为交易日 × 股票矩阵；停牌和无效价格保留为缺失值。"""

    if not symbols:
        raise ValueError("股票池不能为空")
    frames: list[pd.DataFrame] = []
    with _readonly_connection(database) as connection:
        for offset in range(0, len(symbols), 800):
            batch = symbols[offset : offset + 800]
            placeholders = ",".join("?" for _ in batch)
            sql = (
                "SELECT symbol, trade_date, open, high, low, close, volume, amount, "
                "pre_close, suspend_flag FROM bars "
                f"WHERE symbol IN ({placeholders}) AND trade_date BETWEEN ? AND ? "
                "ORDER BY trade_date, symbol"
            )
            frames.append(pd.read_sql_query(sql, connection, params=[*batch, start_date, end_date]))

    raw = pd.concat(frames, ignore_index=True)
    if raw.empty:
        raise ValueError("指定股票池和日期范围没有日线数据")
    for column in ("open", "high", "low", "close", "volume", "amount", "pre_close"):
        raw[column] = pd.to_numeric(raw[column], errors="coerce")
    invalid = (
        raw["suspend_flag"].fillna(0).astype(int).ne(0)
        | raw["volume"].fillna(0).le(0)
        | raw[["open", "high", "low", "close"]].le(0).any(axis=1)
    )
    raw.loc[invalid, ["open", "high", "low", "close", "volume", "amount"]] = np.nan
    raw["vwap"] = raw["amount"] / raw["volume"].replace(0, np.nan)

    fields: dict[str, pd.DataFrame] = {}
    for field in ("open", "high", "low", "close", "volume", "amount", "pre_close", "vwap"):
        fields[field] = raw.pivot(index="trade_date", columns="symbol", values=field).sort_index()
    fields["returns"] = fields["close"].pct_change(fill_method=None)

    fingerprint_payload = {
        "database": database.resolve().name,
        "symbols": list(symbols),
        "start_date": start_date,
        "end_date": end_date,
        "rows": len(raw),
        "first_trade_date": int(raw["trade_date"].min()),
        "last_trade_date": int(raw["trade_date"].max()),
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return PanelData(
        fields=fields,
        symbols=symbols,
        start_date=int(raw["trade_date"].min()),
        end_date=int(raw["trade_date"].max()),
        fingerprint=fingerprint,
    )
