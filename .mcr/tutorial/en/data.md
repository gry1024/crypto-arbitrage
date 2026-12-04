# Align the two markets

The demo reads two days of bundled observations for four pairs. The course configuration with --fetch first prepares monthly archives. Both paths reach load, which gives each symbol the same five-minute UTC grid. [runner.run](source:cryptolab/runner.py#L79-L96)

| Input | Role in a run |
|---|---|
| Spot and perpetual OHLCV | Strategies read closes and fills use the next open |
| Funding records | Supply settlement timestamps and rates |
| Mark-price candles | Supply the open mark of the settlement interval |

Some spot archives use microseconds. millis normalizes timestamps to milliseconds, candles checks the interval boundaries and converts opens to epoch seconds. If a leg is missing, load reports the number of gaps and the first affected time. [Timestamp and OHLCV checks](source:cryptolab/data.py#L75-L99) · [Window completeness](source:cryptolab/data.py#L160-L185)
