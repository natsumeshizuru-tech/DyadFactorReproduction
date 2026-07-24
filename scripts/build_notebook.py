"""根据已验证 CSV 结果生成中文 Jupyter Notebook。"""

from __future__ import annotations

from pathlib import Path

import nbformat
import pandas as pd
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs"
NOTEBOOK = ROOT / "notebooks" / "01_本地数据因子复现.ipynb"


def main() -> None:
    summary = pd.read_csv(OUTPUT / "因子评价汇总.csv")
    audit = pd.read_json(OUTPUT / "数据质量审计.json", typ="series")
    top = summary.iloc[0]
    notebook = new_notebook(
        cells=[
            new_markdown_cell(
                f"""# DyadResearch 本地数据因子复现

## 摘要

- 已在只读 DyadResearch 日线库上实际执行 **{len(summary)} 个因子**：WorldQuant 15 个、国泰君安 28 个。
- 评价股票池为 2022 年成交额预先选出的固定 200 股样本，评价期为 2023-01-01 至 2025-12-31。
- 本样本中平均 RankIC 绝对值最高的是 **{top["因子代码"]}**，平均 RankIC 为 **{float(top["平均RankIC"]):.4f}**；这是描述性结果，不是样本外有效性证明。
- 数据库主键重复为 **{int(audit["duplicate_key_count"])}**，5,352 行非正价格在加载时被排除。
- 结论级别为**方法复现，可分享但必须附带限制**，不能替代论文原始股票池或真实交易回测。
"""
            ),
            new_markdown_cell(
                """## 背景与方法

### 关键假设

1. 因子在交易日收盘后产生，使用下一交易日开盘建仓、再下一交易日开盘平仓。
2. 股票池只使用评价期之前的 2022 年成交额选择，评价期内保持固定。
3. RankIC 为每日 Spearman 秩相关；多空收益为原始因子最高 20% 减最低 20%。
4. 没有历史行业分类与指数成分快照，因此不做行业中性化，也不声称完全复现论文数值。
5. 研究期方向调整只用于生成演示信号，存在样本内选择偏差。
"""
            ),
            new_markdown_cell("## 数据与可复现设置"),
            new_code_cell(
                """import json
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

项目根目录 = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
输出目录 = 项目根目录 / "outputs"
sys.path.insert(0, str(项目根目录 / "src"))

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
pd.set_option("display.max_columns", 20)
pd.set_option("display.width", 140)

重新计算 = False
数据库路径 = Path(
    os.environ.get(
        "DYADRESEARCH_DAILY_DB",
        str((项目根目录.parent / "DyadResearch/data/sqlite/bars_1d.db").resolve()),
    )
)

if 重新计算:
    from dyad_factor_reproduction.evaluate import run_reproduction
    run_reproduction(数据库路径, 输出目录)

因子汇总 = pd.read_csv(输出目录 / "因子评价汇总.csv")
日度指标 = pd.read_csv(输出目录 / "因子日度指标.csv")
最新信号 = pd.read_csv(输出目录 / "最新因子信号.csv")
with (输出目录 / "运行元数据.json").open("r", encoding="utf-8") as 文件:
    运行元数据 = json.load(文件)

print(f"结果状态：{运行元数据['状态']}")
print(f"数据指纹：{运行元数据['数据指纹']}")
print(f"因子数量：{len(因子汇总)}；股票数量：{运行元数据['股票数量']}")
"""
            ),
            new_markdown_cell("### 数据质量审计"),
            new_code_cell(
                """审计 = pd.Series(运行元数据["数据审计"], name="值")
审计.index = [
    "数据库文件", "总行数", "代码数量", "开始日期", "结束日期", "重复主键数",
    "非正价格行数", "负成交量行数", "开盘价空值", "收盘价空值", "文件字节数", "SHA-256"
]
display(审计.to_frame())
"""
            ),
            new_markdown_cell(
                """## 结果一：43 个公式均产生了可评价输出

下表按平均 RankIC 绝对值排序。平均 RankIC 的正负只表示公式原始方向；绝对值较高也不代表
统计显著或未来可交易。覆盖率反映评价窗口内实际有值的比例。
"""
            ),
            new_code_cell(
                """展示列 = [
    "因子代码", "来源论文", "平均RankIC", "年化ICIR", "IC为正比例",
    "年化多空收益_算术", "多空最大回撤", "覆盖率", "有效IC交易日"
]
display(
    因子汇总[展示列].head(15).style.format({
        "平均RankIC": "{:.4f}", "年化ICIR": "{:.2f}", "IC为正比例": "{:.1%}",
        "年化多空收益_算术": "{:.1%}", "多空最大回撤": "{:.1%}", "覆盖率": "{:.1%}"
    })
)
"""
            ),
            new_markdown_cell(
                """## 结果二：平均 RankIC 的方向和量级存在明显差异

横向条形图展示绝对值排名前 15 的因子。零轴用于同时读取正负方向；图形只做样本内描述，
不能据此把最靠前的因子直接部署到实盘。
"""
            ),
            new_code_cell(
                """排行 = 因子汇总.assign(绝对RankIC=因子汇总["平均RankIC"].abs()).nlargest(15, "绝对RankIC")
排行 = 排行.sort_values("平均RankIC")
颜色 = ["#C49A3A" if 值 < 0 else "#315B7D" for 值 in 排行["平均RankIC"]]

图, 坐标轴 = plt.subplots(figsize=(10, 6.5))
坐标轴.barh(排行["因子代码"], 排行["平均RankIC"], color=颜色, edgecolor="#263238", linewidth=0.5)
坐标轴.axvline(0, color="#263238", linewidth=0.9)
坐标轴.set_title("平均 RankIC 绝对值前 15 个因子")
坐标轴.set_xlabel("平均 RankIC（2023–2025，固定 200 股样本）")
坐标轴.grid(axis="x", color="#D7DCE0", linewidth=0.6, alpha=0.8)
图.tight_layout()
plt.show()
"""
            ),
            new_markdown_cell(
                """## 结果三：方向调整后的多空净值并非单调

为便于比较，下图把平均 RankIC 为负的因子多空收益反向，再绘制绝对 RankIC 前五名的累计
净值。方向来自同一研究期，因此图形用于观察路径、波动和回撤，不构成样本外验证。
"""
            ),
            new_code_cell(
                """前五 = 因子汇总.assign(绝对RankIC=因子汇总["平均RankIC"].abs()).nlargest(5, "绝对RankIC")
方向 = dict(zip(前五["因子代码"], np.sign(前五["平均RankIC"]), strict=True))
日度子集 = 日度指标[日度指标["因子代码"].isin(前五["因子代码"])].copy()
日度子集["方向调整收益"] = 日度子集.apply(
    lambda 行: 行["多空收益"] * 方向[行["因子代码"]], axis=1
)
净值 = 日度子集.pivot(index="交易日", columns="因子代码", values="方向调整收益")
净值 = (1 + 净值.fillna(0).clip(lower=-0.999)).cumprod()

图, 坐标轴 = plt.subplots(figsize=(10.5, 5.8))
线型 = ["-", "--", "-.", ":", "-"]
颜色表 = ["#315B7D", "#C49A3A", "#D8763A", "#788C4A", "#A95D75"]
for 序号, 因子代码 in enumerate(净值.columns):
    坐标轴.plot(净值.index.astype(str), 净值[因子代码], label=因子代码,
             color=颜色表[序号], linestyle=线型[序号], linewidth=1.4)
刻度位置 = np.linspace(0, len(净值.index) - 1, 8, dtype=int)
坐标轴.set_xticks(刻度位置, 净值.index[刻度位置].astype(str), rotation=30, ha="right")
坐标轴.set_title("绝对 RankIC 前五因子的方向调整多空累计净值")
坐标轴.set_ylabel("累计净值（起点 1.0）")
坐标轴.grid(color="#D7DCE0", linewidth=0.6, alpha=0.8)
坐标轴.legend(ncol=3, frameon=False, loc="upper left")
图.tight_layout()
plt.show()
"""
            ),
            new_markdown_cell(
                """## QMT 交付检查

最新信号固定在评价窗口内最后一个完整截面 2025-12-31。每个因子输出 20 只股票；
MiniQMT 与大 QMT 模板默认关闭实盘，只读取这些信号并生成目标计划。
"""
            ),
            new_code_cell(
                """信号检查 = pd.DataFrame({
    "指标": ["信号日期", "因子数量", "信号总行数", "每因子最少行数", "每因子最多行数"],
    "值": [
        int(最新信号["交易日"].max()), 最新信号["因子代码"].nunique(), len(最新信号),
        int(最新信号.groupby("因子代码").size().min()),
        int(最新信号.groupby("因子代码").size().max()),
    ],
})
display(信号检查)
display(最新信号.head(10))
"""
            ),
            new_markdown_cell(
                """## 结论与下一步

1. **可以确认的部分**：43 个价量公式在当前字段上可执行；数据主键无重复；评价与信号文件可重复生成。
2. **只能附带限制分享的部分**：样本内 RankIC、ICIR 和多空收益用于方法比较，不代表论文原始结果或未来收益。
3. **下一步**：增加滚动训练/验证/测试切分、历史 PIT 行业与指数成分、交易成本和涨跌停成交模型。
4. **QMT 前置条件**：先以模拟账户核对信号日期、代码格式、持仓查询、100 股取整和委托回报，再考虑打开实盘开关。
"""
            ),
        ],
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3.12"},
        },
    )
    NOTEBOOK.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(notebook, NOTEBOOK)
    print(f"已生成：{NOTEBOOK}")


if __name__ == "__main__":
    main()
