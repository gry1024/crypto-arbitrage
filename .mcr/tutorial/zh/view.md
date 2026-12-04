# 在 K 线上复盘

选择 BTC 的一根 K 线，浏览器向 /api/bar 发送币种和开盘时间。服务端返回该根决策、按时刻排序的事件，以及成交或平仓信号关联的交易编号。点「复盘」后改按交易编号获取两腿成交细节和资金费记录。[按时间找决策](source:cryptolab/server.py#L80-L105) · [按编号找交易](source:cryptolab/server.py#L106-L121)

浏览器用 selectBar 绘制理由与指标，用 selectTrade 展开一笔完整交易。把全期图缩放到单根 5 分钟 K 线时，底层读取的是同一次回测的 SQLite 账本。静态报告与回放共享这份账本。[决策面板](source:cryptolab/web/app.js#L233-L260) · [逐笔面板](source:cryptolab/web/app.js#L292-L318)
