# 阅读论文复现

复现入口在 replication/run.py。它按论文五币的小时样本构造融资调整信号，把固定／滚动阈值、费率档、交易方向逐项回放。replication/engine.py 保留论文口径；课程 5 分钟框架使用 cryptolab/engine.py。[论文规格循环](source:replication/run.py#L48-L66) · [小时回测入口](source:replication/engine.py#L157-L190)

追查报告中的数字时，先查 performance.csv 的币种、年份、费率和规则。再到 paper_comparison.csv 按表号看原文值和差额。查看实现时从 compare 和 plot 的调用点往前读，能找到高费率逐小时账本的来源。[输出与表图核查](source:replication/run.py#L100-L109)
