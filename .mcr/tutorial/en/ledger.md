# Reconcile one trade

A test trade gives a hand calculation. With zero fees and slippage, 1,000 USDT of capital and both opening prices at 100, fully allocated quantity equals 1,000 ÷ (100 + 100) = 5. The spot exits at 104 and the perpetual at 101, producing 5 × (4 − 1) = 15 in spread P&L. A pre-exit funding payment contributes 5 × 100 × 2% = 10, making 25 USDT net. [Test and expected values](source:tests/test_framework.py#L56-L79)

Account.fill records reference price, execution price and fees for each leg under one trade ID. Account.fund books cash against the position held at settlement. A reversal closes one trade before assigning a fresh ID to the next. [Per-leg costs](source:cryptolab/engine.py#L103-L128) · [Funding cash](source:cryptolab/engine.py#L167-L180)

At the end, the report assembles portfolio equity from bars and adds individual net results from trades. It checks the total against the change in equity before writing its summary. Bars, events and trades provide three ways to audit the same run. [Portfolio equity](source:cryptolab/report.py#L65-L85) · [Reconciliation](source:cryptolab/report.py#L100-L112)
