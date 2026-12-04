# Read the paper replication

The paper run starts in replication/run.py. Five hourly asset samples feed financing-adjusted signals, then separate loops run fixed and rolling rules, fee tiers and trade directions. replication/engine.py preserves the paper conventions. The five-minute course system uses cryptolab/engine.py. [Specification loop](source:replication/run.py#L48-L66) · [Hourly backtest](source:replication/engine.py#L157-L190)

To trace a reported number, look up the asset, year, fees and rule in performance.csv, then examine the original cell and difference by table in paper_comparison.csv. Reading backwards from the calls to compare and plot leads to the high-fee hourly ledger. [Outputs and figure checks](source:replication/run.py#L100-L109)
