# 核对逐笔账本

可以用测试中的交易手算一次。在无佣金和滑点的设定下，账户有 1,000 USDT，两腿开仓都是 100，资金全部分配给这对头寸，数量为 1,000 ÷ (100 + 100) = 5。平仓现货为 104、永续为 101，价差损益是 5 × (4 − 1) = 15。平仓前还收到一次 5 × 100 × 2% = 10 的资金费，总收益为 25 USDT。[测试与预期结果](source:tests/test_framework.py#L56-L79)

Account.fill 分腿计算参考价、成交价和佣金，同一笔交易用相同的 ID 关联。Account.fund 按结算时仓位记现金。成交方向反转时，先关掉旧交易，再给新交易分配 ID。[分腿计费](source:cryptolab/engine.py#L103-L128) · [资金费入账](source:cryptolab/engine.py#L167-L180)

回测结束，报告从 bars 拼合组合权益，从 trades 汇总每笔净损益。总净损益与权益变动相符后才写出汇总。逐时点、逐事件、逐交易的三个视角可以交叉核查。[组合权益](source:cryptolab/report.py#L65-L85) · [损益核对](source:cryptolab/report.py#L100-L112)
