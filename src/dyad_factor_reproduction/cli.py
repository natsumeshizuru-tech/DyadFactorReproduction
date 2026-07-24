"""中文命令行入口。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from dyad_factor_reproduction.data import audit_daily_database
from dyad_factor_reproduction.evaluate import ReproductionConfig, run_reproduction


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DyadResearch 本地数据因子复现")
    subparsers = parser.add_subparsers(dest="command", required=True)

    audit = subparsers.add_parser("audit", help="审计 DyadResearch 日线数据库")
    audit.add_argument("--database", type=Path, required=True, help="bars_1d.db 路径")

    run = subparsers.add_parser("run", help="运行全部可执行因子")
    run.add_argument("--database", type=Path, required=True, help="bars_1d.db 路径")
    run.add_argument("--output", type=Path, default=Path("outputs"), help="结果目录")
    run.add_argument("--universe-size", type=int, default=200, help="固定股票池数量")
    run.add_argument("--evaluation-start", type=int, default=20230101, help="评价开始日期")
    run.add_argument("--evaluation-end", type=int, default=20251231, help="评价结束日期")
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "audit":
        print(
            json.dumps(audit_daily_database(args.database).to_dict(), ensure_ascii=False, indent=2)
        )
        return
    config = ReproductionConfig(
        universe_size=args.universe_size,
        evaluation_start=args.evaluation_start,
        evaluation_end=args.evaluation_end,
    )
    result = run_reproduction(args.database, args.output, config)
    summary = result["summary"]
    if not isinstance(summary, pd.DataFrame):
        raise TypeError("运行结果缺少因子汇总表")
    print(f"完成：{len(summary)} 个因子已在 DyadResearch 本地数据上执行。")
    print(f"结果目录：{args.output.resolve()}")


if __name__ == "__main__":
    main()
