# How a trade crosses the repository

Select a node to open its walkthrough. The first four nodes follow one five-minute trade. The paper replication has its own hourly data, engine and outputs.

```mermaid
flowchart TD
  A["Align the two markets"]
  B["From signal to paired fill"]
  C["Reconcile one trade"]
  D["Inspect the replay"]
  E["Read the paper replication"]
  A -->|"Paired bars"| B
  B -->|"Fills and funding"| C
  C -->|"Time or trade ID"| D
```

## Reading route

1. [How the backtest modules connect](network.md)
2. [Align the two markets](data.md)
3. [From signal to paired fill](signal.md)
4. [Reconcile one trade](ledger.md)
5. [Inspect the replay](view.md)
6. [Read the paper replication](paper.md)
