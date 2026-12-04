# Inspect the replay

Select a BTC candle. The browser calls /api/bar with the symbol and bar-open time. The server returns its decision, ordered events and trade IDs associated with fills or originating signals. Opening the trade switches to lookup by ID for paired fills and funding. [Time lookup](source:cryptolab/server.py#L80-L105) · [Trade lookup](source:cryptolab/server.py#L106-L121)

selectBar displays the reasoning and indicators, and selectTrade expands a round trip. Zooming from the full period to one five-minute candle still reads the same run’s SQLite ledger. That ledger also underlies the static report. [Decision inspector](source:cryptolab/web/app.js#L233-L260) · [Trade inspector](source:cryptolab/web/app.js#L292-L318)
