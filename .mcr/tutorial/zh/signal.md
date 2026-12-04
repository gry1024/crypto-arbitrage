# 从收盘信号到成交

演示以 00:00 UTC 为第一根，序号从 0 开始。第 12 根覆盖 01:00–01:05。它收盘时，演示插件返回目标 +1、开仓理由和当时的基差。课程配置默认使用另一个空仓插件。[定时演示插件](source:examples/replay_fixture.py#L12-L26) · [策略输入输出](source:cryptolab/strategy.py#L16-L36)

目标与当前仓位不同，on_close 才把信号放入 pending。引擎到下一根开盘取出它：先结束已有方向，再按新目标建仓。因而上根收盘与下根开盘可以拥有相同的钟表时刻 01:05，账本仍能区分信号属于哪根 K 线。[保存待执行指令](source:cryptolab/engine.py#L235-L248) · [在开盘成交](source:cryptolab/engine.py#L192-L203)

四个币对共用时钟，各用自己的策略实例与子账户。若恰在开盘时刻结算，资金费先归旧仓；落在该根内部的结算按实际毫秒排序。这个差异决定本次收款人。[市场时钟](source:cryptolab/engine.py#L311-L332)
