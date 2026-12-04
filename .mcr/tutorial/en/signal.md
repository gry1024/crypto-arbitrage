# From signal to paired fill

The demo starts at 00:00 UTC with bar zero. Bar 12 spans 01:00–01:05. At its close the fixture returns target +1, an entry reason and the observed basis. The course configuration uses a separate flat plug-in. [Scheduled demo](source:examples/replay_fixture.py#L12-L26) · [Strategy contract](source:cryptolab/strategy.py#L16-L36)

on_close stores a pending instruction when the target differs from the position. The next open first closes an existing side and then opens the requested exposure. The prior close and next open can both read 01:05 on the clock. The ledger retains the source candle for the signal. [Queue the target](source:cryptolab/engine.py#L235-L248) · [Fill at the open](source:cryptolab/engine.py#L192-L203)

The four pairs share one clock and have separate rule instances and capital. Exact-boundary funding belongs to the old position. Later settlements within that candle use the position after the fill and are ordered by actual milliseconds. [Market clock](source:cryptolab/engine.py#L311-L332)
