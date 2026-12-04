# 回测模块怎样连接

按箭头跟随一次运行。绿色节点准备输入，蓝色节点处理策略与成交，橙色节点将同一份账本交给报告和回放。

```mermaid
flowchart TD
C["命令入口 · CLI"] --> R["运行装配 · runner"]
D["双腿行情 · data"] -->|"配对行情"| E["市场时钟 · engine.replay"]
R --> E
R --> J["事件写入 · journal"]
E <--> S["策略插件 · on_bar"]
E --> A["成交账户 · Account"]
E -->|"bars"| L["逐笔账本 · SQLite"]
A -->|"trades"| L
J -->|"events"| L
L --> P["报告 · report.export"]
L --> V["回放 · server.query"]
classDef input fill:#e8f3ef,stroke:#448372,color:#183c34
classDef account fill:#edf0f9,stroke:#697aa8,color:#29354e
classDef result fill:#fff3df,stroke:#b28646,color:#60471f
class C,R,D input
class E,S,A,J account
class L,P,V result
```

runner 装载行情，把事件写入器注册到事件引擎。账户的成交与资金费、引擎的启动与信号都会到达这个订阅者。引擎直接将逐根决定写入 bars，账户直接更新 trades，事件订阅器另写 events。这三条写入路径在 SQLite 汇合。[装配入口](source:cryptolab/runner.py#L72-L98) · [批量写入逐根决定](source:cryptolab/engine.py#L330-L335) · [写入事件](source:cryptolab/events.py#L36-L48)
