# 加密套利

用 Python 回测币安现货与永续合约，在 K 线上复盘每一笔交易。点一次开仓标记，就能查到哪根 K 线触发了信号、策略当时看到了什么、两条腿各以什么价格成交，以及最后赚亏来自哪里。

**[在线打开交互式仓库读本](https://gry1024.github.io/crypto-arbitrage/reader.html)** · **[进入 docs/ 文档中心](docs/)** · [快速开始](#快速开始)

展开 `cryptolab/` 可以查看各文件的职责。点下图直接进入回测模块关系图，沿着一笔交易从策略信号读到 K 线回放。

[![源码读本实录：展开仓库架构网络，从模块关系图进入双腿成交与逐笔账本的源码](docs/figures/architecture.gif)](https://gry1024.github.io/crypto-arbitrage/reader.html#chapter=01)

**docs/ 阅读入口**　[研究计划](docs/加密货币期现套利研究计划.md) · [文献梳理](docs/策略构建思路及文献梳理.md) · [论文复现报告](docs/论文复现报告.md) · [回测框架指南](docs/回测框架指南.md)

## 快速开始

在仓库根目录运行以下命令。推荐 Python 3.11。演示所需的两天行情与图表库已随仓库提供，安装依赖后可离线运行。

```bash
git clone https://github.com/gry1024/crypto-arbitrage.git
cd crypto-arbitrage
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m cryptolab demo
```

浏览器会打开本地回放页。试着在 **BTCUSDT** 交易明细中打开第一笔，再点「定位信号」。这笔演示交易在 **2024-12-01 01:05 UTC** 执行。切到永续图，可以看到同一时刻另一条腿的卖单。点右上角「下载报告」即可把含净值图、回撤、逐笔数据的 HTML 发给同学。

![回测工作台实录：在 BTC 现货与永续 K 线间切换，查看决策、两腿成交与单笔损益](docs/figures/replay.gif)

**演示用的交易由预设时刻触发**，方便核对成交与账本。课程配置默认空仓，团队成员可各自接入规则。

## 在课程样本上回测

```bash
python -m cryptolab run configs/course.json --fetch --out runs/course-v1
python -m cryptolab view runs/course-v1
```

这会获取并校验币安月包，按 UTC 对齐两腿行情与资金费，回测 **BTC、ETH、SOL、XRP** 从 2024 年 12 月 1 日至 2025 年 10 月 31 日的 5 分钟样本，并生成报告。四币合计 **385,920 根配对 K 线**。后续运行复用本地缓存。每次回测写入独立目录，省略 `--out` 时自动按时间命名。

| 你想做什么 | 入口 |
|---|---|
| 写自己的开平仓规则 | 复制 [空仓策略模板](examples/flat.py)，在 [配置](configs/course.json) 中设置策略文件与参数。每根 K 线返回目标方向、原因、指标快照 |
| 查某一时刻为什么持仓或空仓 | 在回放中选币种和现货／永续，点击 K 线或输入 UTC 时间。从「全期」可下钻到 5 分钟 |
| 核对某笔盈亏 | 在「交易明细」点「复盘」，逐项查看价差、资金费、双腿佣金、滑点与借币支出 |
| 比较两次研究结果 | 打开各自的 `report.html`，或读取 `summary.json`、`trades.csv` 和 `equity.csv`。配置和输入指纹保存在 `manifest.json` |

## 代码与研究资料

| 目录 | 内容 |
|---|---|
| [cryptolab/](cryptolab/) | 币安归档读取、共用市场时钟、事件分发、双腿成交与账户、报告、K 线回放 |
| [configs/](configs/) · [examples/](examples/) | 课程与演示配置、可复制的策略、两天真实行情 |
| [框架指南](docs/回测框架指南.md) | 配置字段、策略协议、成交假设、数据口径、报告字段和扩展方式 |
| [研究计划](docs/加密货币期现套利研究计划.md) · [文献梳理](docs/策略构建思路及文献梳理.md) | 课程目标、数据分析任务、资金费与期现套利的理论依据 |
| [replication/](replication/) · [复现报告 PDF](docs/论文复现报告.pdf) | *Fundamentals of Perpetual Futures* 的独立小时级复现，含原文对照、输入数据、源码及结果 |

课程研究使用 5 分钟行情。论文复现沿用作者截至 2024 年 3 月的小时样本，完整步骤见[论文复现说明](replication/README.md)。回放图表使用 [TradingView Lightweight Charts™](https://github.com/tradingview/lightweight-charts)。
