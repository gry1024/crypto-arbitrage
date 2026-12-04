# How the backtest modules connect

Follow one run along the arrows. Green nodes prepare inputs, blue nodes handle decisions and execution, and amber nodes connect the same ledger to reporting and replay.

```mermaid
flowchart TD
C["CLI"] --> R["Assembly · runner"]
D["Paired input · data"] -->|"paired bars"| E["Clock · engine.replay"]
R --> E
R --> J["Event sink · journal"]
E <--> S["Plug-in · on_bar"]
E --> A["Execution · Account"]
E -->|"bars"| L["Ledger · SQLite"]
A -->|"trades"| L
J -->|"events"| L
L --> P["Report · report.export"]
L --> V["Replay · server.query"]
classDef input fill:#e8f3ef,stroke:#448372,color:#183c34
classDef account fill:#edf0f9,stroke:#697aa8,color:#29354e
classDef result fill:#fff3df,stroke:#b28646,color:#60471f
class C,R,D input
class E,S,A,J account
class L,P,V result
```

The runner loads the market data and subscribes the journal to the event engine. The account sends fills and funding, and the engine sends starts and signals to this subscriber. The engine writes decisions to bars, the account updates trades, and an event subscriber writes events. These three paths meet in the same SQLite database. [Assembly](source:cryptolab/runner.py#L72-L98) · [Bar writes](source:cryptolab/engine.py#L330-L335) · [Event writes](source:cryptolab/events.py#L36-L48)
