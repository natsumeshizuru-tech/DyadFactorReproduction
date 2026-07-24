"""本地一键执行：因子计算、Notebook 生成、执行与 HTML 导出。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from dyad_factor_reproduction.evaluate import run_reproduction

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    database = Path(
        os.environ.get(
            "DYADRESEARCH_DAILY_DB",
            str((ROOT.parent / "DyadResearch/data/sqlite/bars_1d.db").resolve()),
        )
    )
    run_reproduction(database, ROOT / "outputs")
    subprocess.run([sys.executable, str(ROOT / "scripts/build_notebook.py")], check=True)
    notebook = ROOT / "notebooks/01_本地数据因子复现.ipynb"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "nbconvert",
            "--execute",
            "--to",
            "notebook",
            "--inplace",
            str(notebook),
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "nbconvert",
            "--to",
            "html",
            str(notebook),
            "--output-dir",
            str(ROOT / "reports"),
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    main()
