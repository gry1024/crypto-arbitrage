"""Generate the inline Chinese figures for the replication report from saved results."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from engine import FEES, bounds, signals
from market_data import INPUT, RESULT, ROOT, START
from matplotlib import font_manager

OUTPUT = ROOT.parent / "docs" / "figures"
ASSETS = list(START)
TEAL, ORANGE, INK = "#087778", "#BC5B24", "#203445"
COLORS = [TEAL, "#4270AE", ORANGE, "#785594", "#759128"]


def finish(fig, filename):
    fig.savefig(OUTPUT / filename, dpi=180, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


def deviations():
    daily = pd.read_parquet(RESULT / "daily.parquet")
    keys = ["rho_" + a for a in ASSETS]
    corr = pd.read_csv(RESULT / "correlations.csv", index_col=0).loc[keys, keys]
    fig, (ax, heat) = plt.subplots(
        1, 2, figsize=(11, 3.35), width_ratios=[1.85, 1], layout="constrained"
    )
    for a, color in zip(ASSETS, COLORS):
        ax.plot(
            daily.index,
            100 * daily["rho_" + a].rolling(7).mean(),
            lw=1.1,
            label=a,
            color=color,
        )
    ax.axhline(0, color=INK, lw=0.65)
    ax.set(title="五币定价偏离的七日均值", ylabel="年化百分点")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(ncol=5, fontsize=8, loc="upper right")
    heat.grid(False)
    heat.imshow(corr, vmin=0, vmax=1, cmap="GnBu")
    for i, a in enumerate(ASSETS):
        for j, b in enumerate(ASSETS):
            v = corr.iloc[i, j]
            heat.text(
                j,
                i,
                f"{v:.2f}",
                ha="center",
                va="center",
                fontsize=9,
                color="white" if v > 0.73 else INK,
            )
    heat.set(
        xticks=range(5),
        xticklabels=ASSETS,
        yticks=range(5),
        yticklabels=ASSETS,
        title="日均偏离的相关系数",
    )
    finish(fig, "pricing.png")


def trade(ledger):
    start = pd.Timestamp("2021-01-02 14:00", tz="UTC")
    stop = pd.Timestamp("2021-01-04 15:00", tz="UTC")
    rates = pd.read_csv(INPUT / "aave_figure8.csv", index_col=0, parse_dates=True)
    panel = pd.read_parquet(INPUT / "BTC.parquet")
    rho = signals(panel, rates).signal.loc[start:stop]
    book = ledger.query("rule=='theory'").loc[start:stop]
    hours = (book.index - start).total_seconds() / 3600
    assert book.position.iloc[0] == 1 and book.closed_hours.iloc[-1] == 49
    # Each component is expressed as a percentage of equity immediately before entry.
    equity = (1 + book.net).cumprod().shift(1, fill_value=1.0)
    contrib = book[["price", "funding", "fees"]].mul(equity, axis=0).cumsum() * 100
    fig, (a, b) = plt.subplots(1, 2, figsize=(10.5, 3.05), layout="constrained")
    a.plot(hours, rho * 100, color=TEAL, lw=1.4)
    a.axhline(
        100 * bounds(FEES["high"])[1], ls="--", color=ORANGE, label="开仓上界", lw=1.2
    )
    a.axhline(0, ls=":", color=INK, label="平仓线", lw=1.2)
    a.scatter(hours[[0, -1]], 100 * rho.iloc[[0, -1]], color=INK, zorder=4)
    a.set(title="开仓与平仓时的信号", ylabel="年化偏离（百分点）")
    a.legend(loc="upper right", fontsize=8)
    b.plot(hours, contrib.price, color="#4270AE", label="价差")
    b.step(hours, contrib.funding, color=TEAL, where="post", label="资金费")
    b.step(hours, contrib.fees, color=ORANGE, where="post", label="佣金")
    b.plot(hours, contrib.sum(axis=1), color=INK, lw=1.9, label="净收益")
    b.set(title="持仓期间的累计损益", ylabel="占开仓前权益（%）")
    b.legend(loc="upper left", ncol=2, fontsize=8)
    for ax in (a, b):
        ax.set(xlabel="开仓后小时", xticks=[0, 12, 24, 36, 49])
    finish(fig, "btc-trade.png")


def yearly():
    comp = pd.read_csv(RESULT / "paper_comparison.csv")
    x = comp.query(
        "table==7 and cell.str.startswith('BTC/') and not cell.str.endswith('/all')",
        engine="python",
    ).copy()
    x["year"] = x.cell.str.split("/").str[-1]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3), layout="constrained")
    for ax, k, title in zip(
        axes, ["return", "vol"], ["分年年化收益", "分年年化波动率"]
    ):
        s = x[x.metric == k].set_index("year").sort_index()
        i = np.arange(len(s))
        ax.bar(i - 0.18, s.paper, 0.35, label="原文", color=ORANGE)
        ax.bar(i + 0.18, s.estimate, 0.35, label="复现", color=TEAL)
        ax.set(
            title=title,
            ylabel="%",
            xticks=i,
            xticklabels=["2020", "2021", "2022", "2023", "2024*"],
        )
        ax.legend(fontsize=8)
    finish(fig, "btc-years.png")


def attribution():
    p = pd.read_csv(RESULT / "performance.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.1), layout="constrained")
    for ax, tier, title in zip(axes, ["zero", "high"], ["零费率档", "高费率档"]):
        s = (
            p.query("year=='all' and rule=='theory' and side=='both' and tier==@tier")
            .set_index("asset")
            .loc[ASSETS]
        )
        ax.bar(ASSETS, s.price, color="#5686A3", label="价差")
        ax.bar(ASSETS, s.funding, bottom=s.price, color="#76BBB6", label="资金费")
        ax.bar(ASSETS, s.fees, color="#D18B61", label="佣金")
        ax.scatter(
            ASSETS, s["return"], marker="D", s=24, color=INK, label="净收益", zorder=4
        )
        ax.axhline(0, color=INK, lw=0.6)
        ax.set(title=title, ylabel="年化贡献（百分点）", ylim=(-17, 83))
    axes[0].legend(ncol=2, loc="upper left", fontsize=8)
    finish(fig, "pnl-components.png")


def equity(ledger):
    fig, (a, b) = plt.subplots(
        2,
        1,
        figsize=(10.5, 3.35),
        height_ratios=[1.6, 1],
        sharex=True,
        layout="constrained",
    )
    for rule, label, color in [
        ("theory", "固定阈值", TEAL),
        ("rolling", "滚动阈值", ORANGE),
    ]:
        w = (1 + ledger.loc[ledger.rule == rule, "net"]).cumprod()
        dd = 100 * (w / w.cummax().clip(lower=1) - 1)
        a.plot(w.resample("D").last(), c=color, lw=1.35, label=label)
        b.plot(dd.resample("D").min(), c=color, lw=0.85)
    a.set_ylabel("净值（起点为 1）")
    a.legend(ncol=2, loc="upper left", fontsize=8)
    b.set_ylabel("回撤（%）")
    b.xaxis.set_major_locator(mdates.YearLocator())
    b.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    finish(fig, "btc-equity.png")


def thresholds():
    t = pd.read_csv(RESULT / "monthly_thresholds.csv", parse_dates=["month"])
    s = t.query("asset=='BTC' and tier=='high' and side=='both'").set_index("month")
    end = pd.read_csv(RESULT / "sample.csv").set_index("asset").at["BTC", "end"]
    s = s[["entry", "exit"]].copy()
    s.loc[pd.Timestamp(end)] = s.iloc[-1]
    fig, ax = plt.subplots(figsize=(10.5, 2.45), layout="constrained")
    ax.step(
        s.index, 100 * s.entry, where="post", lw=1.65, color=TEAL, label="滚动开仓线"
    )
    ax.step(
        s.index,
        100 * s.exit,
        where="post",
        lw=1.5,
        color="#4270AE",
        label="滚动平仓带上沿",
    )
    ax.axhline(
        100 * bounds(FEES["high"])[1],
        ls="--",
        lw=1.3,
        color=ORANGE,
        label="固定开仓上界",
    )
    ax.set(ylabel="年化百分点", ylim=(-10, 255), yticks=[0, 50, 100, 150, 200])
    ax.legend(loc="upper left", ncol=3, fontsize=8)
    finish(fig, "btc-thresholds.png")


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    families = font_manager.fontManager.get_font_names()
    chinese = next(
        (
            n
            for n in (
                "Noto Sans CJK SC",
                "Microsoft YaHei",
                "Noto Sans CJK JP",
                "PingFang SC",
                "SimHei",
            )
            if n in families
        ),
        None,
    )
    if not chinese:
        raise RuntimeError(
            "Install a Chinese font (for example Noto Sans CJK SC) to render the report charts."
        )
    plt.rcParams.update(
        {
            "font.family": chinese,
            "font.size": 10,
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "axes.axisbelow": True,
            "grid.alpha": 0.18,
            "legend.frameon": False,
            "axes.unicode_minus": False,
            "axes.labelcolor": INK,
            "text.color": INK,
            "axes.titlepad": 9,
        }
    )
    ledger = pd.read_parquet(RESULT / "high_fee_ledger.parquet").query("asset=='BTC'")
    deviations()
    trade(ledger)
    yearly()
    attribution()
    equity(ledger)
    thresholds()


if __name__ == "__main__":
    main()
