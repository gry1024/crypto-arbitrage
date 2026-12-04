# 加密套利

在币安上买入 BTC 现货，同时卖出等量的 BTC 永续合约，如果两边价格都上涨，这笔交易怎样赚钱？我们用逐小时行情和资金费结算记录，复现论文 *Fundamentals of Perpetual Futures* 的期现套利策略，分别算出价差、资金费和佣金对账户收益的贡献。

**[在线阅读复现报告](docs/论文复现报告.md)** · [下载图文 PDF](docs/论文复现报告.pdf) · [查看回测代码](replication/engine.py)

## 看一笔交易

2021 年 1 月 2 日至 4 日，BTC 永续相对现货的溢价从 **75.34 USDT** 降到 **−6.49 USDT**。策略在这 49 小时内一直持有现货、做空永续，按开仓前账户权益计，价差收窄赚了 **0.130%**，六次资金费结算收入 **0.472%**，开平仓佣金支出 **0.083%**，净收益为 **0.519%**。

![一笔 BTC 交易的 49 小时。左图标出开仓和平仓信号，右图拆出价差、资金费、佣金和净收益。](docs/figures/btc-trade.png)

## 论文复现与课程研究

| | 论文复现 · 已完成主要检验 | 课程研究 · 已制定计划 |
|---|---|---|
| 币种 | BTC、ETH、BNB、DOGE、ADA | BTC、ETH、SOL、XRP |
| 行情与区间 | 各币种自 2020 年起至 2024-03-11，1 小时 | 2024–2025 年，5 分钟。回测取 2024 年底至 2025 年 10 月底 |
| 研究问题 | 固定和滚动开平仓阈值在四档手续费下表现如何？ | 计入两腿的佣金、买卖价差与滑点后，策略在哪些市场环境下仍有收益？ |

在论文的高费率、固定阈值双向回测中，五币年化净收益为 **5.70%–22.65%**。差异最大的是风险估计。BTC 年化波动率在原文为 **3.55%**，复现为 **1.42%**，相应夏普比率为 **1.80** 和 **4.01**。报告第 7 节列出了改用下一根开盘价成交、单独估值和计入融资后的结果。[原文与复现逐项对照](replication/results/paper_comparison.csv)

| 想了解什么 | 从哪里看 |
|---|---|
| 策略的理论依据、作者怎样设计交易 | [核心论文笔记与相关文献](docs/策略构建思路及文献梳理.md) · [英文原文](文献/Fundamentals-of-Perpetual-Futures-v6.pdf) · [中文译本](文献/永续合约基础-中文译本-v6.pdf) |
| 币种选择、数据需求与课程评分要求 | [研究计划](docs/加密货币期现套利研究计划.md) · [币安数据类型与体积](data/Binance数据类型及体积统计.md) · [作业原题](高频数据分析大作业题目.docx) |
| 单个币种、年份或费率档的结果 | [完整绩效表](replication/results/performance.csv) · [原文 15 图对照图册](replication/results/figures.pdf) |

## 在本地复算

用 Python 3.11，并安装 Poppler 的 `pdftotext`（Ubuntu 软件包 `poppler-utils`，macOS 软件包 `poppler`）。复现所需的行情、资金费和利率输入已随仓库提供，约 7 MiB。以下命令适用于 macOS 和 Linux。

```bash
git clone https://github.com/gry1024/crypto-arbitrage.git
cd crypto-arbitrage/replication
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v test_replication
python run.py
```

运行结束后，在 `replication/results/` 查看各币种绩效、逐月阈值和逐小时账本。数据字段、成交顺序、年化方法和原文表号均可在复现说明中查到。[复现说明](replication/README.md)
