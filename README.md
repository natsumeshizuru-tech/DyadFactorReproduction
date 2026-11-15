# DyadFactorReproduction

这是一个独立于 [DyadResearch](https://github.com/NatsumeShizuru/DyadResearch) 主工程的**中文因子复现项目**。项目读取 DyadResearch
本地只读 SQLite 日线库，复现了一部分当前数据字段能够支持的 WorldQuant 101 与国泰君安
短周期价量因子，再输出：

- 可从头执行的中文 Jupyter Notebook；
- 自包含的中文静态 HTML 技术报告；
- 每个已复现因子的 Python 源码；
- MiniQMT 事件策略模板与大 QMT `xtquant` 执行模板；
- 因子日度 IC、分组多空收益、最新截面信号与数据质量审计结果。

## 当前口径

- 数据源：本机 DyadResearch `bars_1d.db`，全程只读。
- 股票池：使用评价期开始前的历史成交额选择固定流动性样本，避免使用未来成交额选股。
- 因子时点：交易日收盘后得到因子值。
- 收益口径：下一交易日开盘建仓，再下一交易日开盘平仓的开盘到开盘收益。
- 结论级别：方法复现与本地数据验证，不冒充论文原始市场、原始股票池或原始数值结果。

## 本次复现结果

- 已直接编码并执行 43 个因子：国泰君安短周期价量公式 28 个、WorldQuant 公式 15 个。
- 固定股票池 200 只，评价期为 2023-01-01 至 2025-12-31。
- 43 个因子均产生有效评价结果；结果只能视为本地样本内研究证据。
- 动态研究入口：[01_本地数据因子复现.ipynb](notebooks/01_%E6%9C%AC%E5%9C%B0%E6%95%B0%E6%8D%AE%E5%9B%A0%E5%AD%90%E5%A4%8D%E7%8E%B0.ipynb)。
- 静态阅读入口：[因子复现技术报告.html](reports/%E5%9B%A0%E5%AD%90%E5%A4%8D%E7%8E%B0%E6%8A%80%E6%9C%AF%E6%8A%A5%E5%91%8A.html)。
- 完整验证结论：[验证报告.md](docs/%E9%AA%8C%E8%AF%81%E6%8A%A5%E5%91%8A.md)。

## 快速开始

将下面的路径替换为你本机的 DyadResearch 日线库 `bars_1d.db`。只查看已有结果时，可以直接打开上面的 Notebook 或静态报告。

```powershell
git clone https://github.com/NatsumeShizuru/Quantitative_Factor_Reproduction.git
cd Quantitative_Factor_Reproduction
python -m pip install -e ".[report,dev]"
$env:DYADRESEARCH_DAILY_DB = 'C:/path/to/bars_1d.db'
dyad-factor-run audit --database "$env:DYADRESEARCH_DAILY_DB"
dyad-factor-run run --database "$env:DYADRESEARCH_DAILY_DB"
python scripts/build_notebook.py
python -m jupyter nbconvert --execute --to notebook --inplace notebooks/01_本地数据因子复现.ipynb
python -m jupyter nbconvert --to html notebooks/01_本地数据因子复现.ipynb --output-dir reports
```

## 目录

```text
src/dyad_factor_reproduction/   数据读取、算子、因子与评价逻辑
notebooks/                      已执行的中文 Notebook
reports/                        静态 HTML 报告与 Notebook HTML
outputs/                        可提交的汇总结果、IC、收益与最新信号
qmt/                            MiniQMT / 大 QMT 适配源码
docs/                           方法、数据口径、因子清单与限制说明
tests/                          算子、因子和 QMT 安全测试
```

## 安全边界

QMT 模板默认 `实盘开关 = False`。已隐藏/留空账号、会话 ID、券商路径、令牌、本地数据库。真实委托都必须由使用者显式填写本地配置并打开实盘开关。
