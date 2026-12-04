# Fundamentals of Perpetual Futures · v6 复现

[中文报告](../docs/论文复现报告.md) ｜ [图文 PDF](../docs/论文复现报告.pdf) ｜ [逐格对照](results/paper_comparison.csv) ｜ [15 图图册](results/figures.pdf)

## 运行

在 `replication/` 下运行。环境为 Python 3.10 或 3.11，另需 Poppler 的 `pdftotext`。Numba 编译 Python 事件循环，加速附录 C 的滚动搜索。随项目提供的输入约 7 MiB，可离线复算。独立环境复跑通过 8 项测试，300 行绩效结果、1,065 次月度选参和 1,542 个原文对照单元格一致。

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
sha256sum -c inputs/SHA256SUMS
.venv/bin/python run.py
.venv/bin/python -m unittest -v test_replication
```

| 文件 | 用途 |
|---|---|
| `market_data.py`、`paper_inputs.py`、`context_data.py` | 获取币安月包、读出图 8 利率、读取 LTW 周因子和脚注 7 的美债利率、提取市场背景图曲线 |
| `theory.py`、`engine.py` | 核验表 1 现金流恒等式和命题中的边界过程，按小时结算、估值、成交及扣费 |
| `estimates.py`、`comparison.py`、`figures.py` | 偏离分布、相关系数、面板回归、Alpha、对照表和图册 |
| `inputs/` | 五个币种的行情、逐次资金费、120 日回归需要的样本前现货日线、外部序列及校验清单 |
| `results/` | 完整绩效表、月度阈值、高费率逐小时账本、回归、敏感性分析与图表 |

`run.py` 会补取缺失的输入。在含有中文字体的环境中，运行 `python report_figures.py` 可用已保存的结果重新生成中文报告正文的六幅配图。仅核对 BTC 的样本、费率和偏离时，可运行 `python check_btc_v6_inputs.py`。

## 数据口径

| 来源 | 本次用法 |
|---|---|
| Binance 官方月度归档 | USDT 现货、同名 U 本位永续的 1 小时成交 K 线。历史资金费率及结算时刻所在小时的开盘标记价。每个 ZIP 在内存中解析。[官方格式](https://github.com/binance/binance-public-data) |
| Aave | 从作者图 8 的矢量路径还原 USDT、USDC、DAI 已取平均的日利率。日期用半年刻度校准，利率用 0.05 刻度校准。存款和借款分别保留 1,408 和 1,400 个日顶点，中间缺点做线性插值，3 月 11 日沿用 3 月 10 日。CSV 的 `*_vertex` 列标出原图顶点。[英文 PDF](../文献/Fundamentals-of-Perpetual-Futures-v6.pdf) |
| Liu、Tsyvinski、Wu | 从作者工作簿取市场、规模、动量三因子，截取 2020 年第 1 周至 2023 年第 14 周。[原始工作簿](https://dl.dropboxusercontent.com/s/ziyh9pjooroxali/LTW_3factor.xlsx) |
| Kenneth French | 脚注 7 的稳健性检验取上一可用交易日的 RF，按一年 252 个交易日换算成年率。[数据说明](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html) |
| CoinGecko、Glassnode | 从作者 v6 源码包的两张矢量图读取已平滑的曲线。图 2 另绘制由币安 BTCUSDT 实际结算记录计算的序列。[原文源码包](https://arxiv.org/src/2212.06888v6) |

时区统一为 UTC。年度表给出 2024 年 1,682 个小时，据此取最后一个时点为 3 月 11 日 01:00。信号使用上一根完整 K 线的收盘价。两腿行情缺失时暂停交易，主回测沿用最近一次双方同时有报价的估值。资金费按历史结算记录入账，小时内的毫秒偏移并入该整点。22,143 笔结算中有 66 笔缺少标记价，采用同小时永续成交开盘价，原始时刻和取价来源在 `*_settlements.parquet` 中。

## 实现口径

| 项目 | 规则 |
|---|---|
| 理论与信号 | 表 1 一手永续配 λ 单位现货，λ = κ/(κ − r + r′)。固定利率、有界偏离和 κ > r 给出无摩擦基准 F = λS。加入绝对往返成本 C 后，价格界为 λS ± C。实证取 κ = 1,095、r′ = 0、ρ = κ ln(F/S) − r。合约高于现货用借款利率，低于或等于现货用存款利率。 |
| 固定阈值 | 按表 3 的 maker 费率计算往返比例成本 c 与上下界 κ ln(1 ± c)。越界开仓，首次穿越零点平仓，若已越过另一侧开仓线可同小时反手。 |
| 滚动阈值 | 每个自然月初，在此前六个完整月从空仓开始回放，以活跃小时年化夏普选择阈值。按 0 至 2、步长 0.1、开仓线严格大于平仓线生成 210 对。平仓带宽大于零时取带内观测或对向开仓信号，带宽为零时用过零。测试期仓位跨月延续。暖启动采用固定阈值，论文报告了首六个月的收益，正文未给出起始规则。 |
| 成交与收益 | 先结算旧仓的资金费和价格损益，再按信号成交。两腿持有等量币，开仓总名义价值约为账户权益，持有期币数固定。开、平仓分别按两腿各自的成交额付费，样本末平仓。表 9、14 主口径拆为价差与资金费，净收益再扣佣金。另列计入现货融资、两腿分别估值、下一根开盘成交、前日利率及美债替代的结果。 |
| 年化与风险 | 每年 8,760 小时。按持仓或发生净收付的小时算均值、样本标准差，再按年均活跃小时数年化。最大回撤取逐小时复利净值相对前高的最大跌幅。分年持仓时长按平仓所在年归属。 |
| 因子与面板 | 按 LTW 每年 52 周的口径复合策略周收益，三因子 OLS 截距乘 52，报告常规 t 值。表 4 用每日均值及双侧 Newey–West 检验，带宽设 120 日。表 5 是日均偏离、当日平均结算费率和日现货对数收益的两两相关。表 10 含币种固定效应，过去 120 日对数收益均值与标准差年化，信息截至前日。按日期聚合得分后使用 120 日 Newey–West 标准误。 |
| 回归起点 | 完整日面板有 7,385 个币种日，原文为 7,235。主对照每币先留出 30 日，这一处理匹配原文样本数。原文未列被剔除日期。完整样本回归另存 `panel_full_sample.csv`。 |

## 输出索引

| 原文位置 | 对应输出 |
|---|---|
| 表 1–5 | `theory.py`、`sample.csv`、`fees.csv`、`deviations.csv`、`correlations.csv` |
| 表 6–9、11–14 | `performance.csv`，按币种、年份、费率、方向和策略区分。含收益、波动、夏普、回撤、活跃时间、持仓时长、周因子 Alpha 及损益分解 |
| 表 10、脚注 7 | `panel_regression.csv`、`panel_full_sample.csv`、`sensitivity.csv` |
| 附录 C | `monthly_thresholds.csv` 含每次选参的训练起止时间。`high_fee_ledger.parquet` 含双向高费率主策略及滚动策略的每小时记账 |
| 图 1–15 | `figures.pdf` 按原顺序排列。图 1、2 从作者曲线重绘。图 5–7 保留原始历史界面和费率截图。图 8 从作者矢量利率重绘。其余由公式或回测结果生成。 |

`paper_comparison.csv` 按英文 PDF 的表号排列。收益、波动、回撤和活跃时间以百分数计。表 4 的年化偏离以小数计。差异列为复现值减原文值。表 8 中 ADA 在 2022 年的空白格按原样保留。

原文另引用 Kaiko 的一个月订单簿及 Cong 等人的 2022 版五因子。前者缺少具体月份与逐档快照，后者的公开发表版本后来采用四因子。[Kaiko 订单簿产品](https://www.kaiko.com/products/l1-l2-data) · [Cong 等 2022 年工作论文](https://abfer.org/media/abfer-events-2022/annual-conference/papers-investfin/AC22P3048_Value-Premium-Network-Adoption-and-Factor-Pricing-of-Crypto-Assets.pdf) · [后续发表版](https://doi.org/10.1287/mnsc.2024.05875)
