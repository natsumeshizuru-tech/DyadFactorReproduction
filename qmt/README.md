# QMT 适配说明

研究端输出 `outputs/最新因子信号.csv`。其中“方向调整分数”只是使用研究期内平均
RankIC 调整后的展示分数，**不是样本外已验证信号**。

## MiniQMT

`miniqmt_factor_strategy.py` 使用 QMT 策略编辑器常见的 `init(ContextInfo)` 与
`handlebar(ContextInfo)` 入口。默认只打印目标权重，不发送委托。部署前应：

1. 将文件另存为终端要求的编码（部分版本要求 GBK）；
2. 在本地配置账户 ID、信号文件绝对路径与交易日期；
3. 先在模拟账户验证股票代码、持仓查询和 `passorder` 参数；
4. 明确设置 `ENABLE_LIVE_TRADING = True` 才会发送订单。

## 大 QMT

`bigqmt_xtquant_executor.py` 使用外部 Python 的 `xtquant.xttrader` 接口。模板默认
`DRY_RUN = True`，只生成委托计划。不同券商客户端的 userdata 路径、账号类型和
交易权限不同，必须写入不提交 Git 的 `local_config.py`。

## 共用安全原则

- 信号日期必须与交易日一致；
- 单票目标权重、股票数量、总权重和换手率均设上限；
- 委托 ID 由日期、因子、股票与信号哈希生成，避免重复提交；
- 卖单优先于买单；
- 不在仓库中保存账号、券商路径、令牌或成交回报。
