"""Figure atlas for the 15 v6 figures and the performance comparison used in the report."""

from io import BytesIO

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pymupdf
from context_data import prepare
from engine import FEES, bounds, signals
from market_data import INPUT, PDF, RESULT, START
from matplotlib.backends.backend_pdf import PdfPages
from theory import funding_curve

BLUE, ORANGE = "#176c87", "#c25e28"


def plot():
    prepare()
    plt.rcParams.update(
        {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.2,
            "font.size": 9,
            "pdf.fonttype": 42,
        }
    )
    daily = pd.read_parquet(RESULT / "daily.parquet")
    rates = pd.read_csv(INPUT / "aave_figure8.csv", index_col=0, parse_dates=True)
    context = pd.read_csv(INPUT / "market_context.csv", parse_dates=["utc"])
    schedules = pd.read_csv(RESULT / "monthly_thresholds.csv", parse_dates=["month"])
    panels = {a: signals(pd.read_parquet(INPUT / f"{a}.parquet"), rates) for a in START}
    with PdfPages(RESULT / "figures.pdf") as pdf:

        def finish(fig):
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)

        fig, axes = plt.subplots(2, 1, figsize=(10, 6.5), layout="constrained")
        for ax, series, unit in [
            (axes[0], "perp_volume_bn", "Perpetual volume (USD bn)"),
            (axes[1], "perp_spot_ratio", "Perpetual / spot volume"),
        ]:
            s = context[context.series == series]
            ax.plot(s.utc, s.value, color=BLUE, lw=1)
            ax.set_ylabel(unit)
        fig.suptitle(
            "1   Market volume | 7-day averages digitized from the authors' plotted paths"
        )
        finish(fig)
        fig, ax = plt.subplots(figsize=(10, 4.5), layout="constrained")
        for label in ("Binance", "Bitfinex", "Huobi", "Bybit", "FTX"):
            s = context[context.series == label]
            ax.plot(s.utc, 100 * s.value, lw=0.75, label=label)
        native = daily.funding_BTC.loc[:"2022-12-09"].rolling(7).mean() * 1095
        ax.plot(
            native.index,
            100 * native,
            "k--",
            lw=0.9,
            label="Binance USDT (raw settlements)",
        )
        ax.set(
            ylabel="Annualized funding (%)",
            title="2   BTC funding | source-figure paths and an independent Binance series",
        )
        ax.legend(ncol=3)
        finish(fig)
        fig, ax = plt.subplots(figsize=(10, 4.3), layout="constrained")
        for a in START:
            ax.plot(
                daily.index, daily["rho_" + a].rolling(7).mean() * 100, lw=0.85, label=a
            )
        ax.set(
            ylabel="Annualized deviation (pp)",
            title="3   Seven-day mean pricing deviation",
        )
        ax.legend(ncol=5)
        finish(fig)

        def threshold_page(number, assets, tier, rolling):
            fig, axes = plt.subplots(
                len(assets),
                1,
                figsize=(10, max(3.5, 1.55 * len(assets))),
                sharex=True,
                squeeze=False,
                layout="constrained",
            )
            for a, ax in zip(assets, axes[:, 0]):
                x = panels[a].signal
                ax.scatter(
                    x.index, x * 100, s=0.18, alpha=0.35, c=BLUE, rasterized=True
                )
                if rolling:
                    sched = schedules.query(
                        "asset==@a and tier==@tier and side=='both'"
                    ).set_index("month")
                    lo, up = bounds(FEES[tier])
                    for col, sign, initial, color in [
                        ("entry", 1, up, ORANGE),
                        ("entry", -1, lo, ORANGE),
                        ("exit", 1, 0, "#793a68"),
                        ("exit", -1, 0, "#793a68"),
                    ]:
                        y = pd.concat(
                            [pd.Series([initial], index=x.index[:1]), sign * sched[col]]
                        )
                        y.loc[x.index[-1]] = y.iloc[-1]
                        ax.step(y.index, y * 100, where="post", c=color, lw=0.9)
                else:
                    tiers = list(FEES)[1:] if number == 9 else [tier]
                    for k in tiers:
                        for level in bounds(FEES[k]):
                            ax.axhline(100 * level, c=ORANGE, lw=0.75, alpha=0.7)
                    ax.axhline(0, c="#793a68", lw=0.8)
                ax.set_ylabel(a + " (pp)")
                ax.set_ylim(-350, 400)
            label = "Monthly estimated bands" if rolling else "Theoretical fee bands"
            fig.suptitle(
                f"{number}   {label} | {tier if number != 9 else 'all fee tiers'} | hourly observations (vertical range clipped)"
            )
            finish(fig)

        threshold_page(4, ["BTC"], "high", False)
        # Figures 5–7 are historical screenshots; display the published artifacts with attribution.
        with pymupdf.open(PDF) as original:
            for page_num in (46, 47, 48):
                page = original[page_num - 1]
                pix = page.get_pixmap(matrix=pymupdf.Matrix(1.3, 1.3))
                fig, ax = plt.subplots(figsize=(6.8, 8.8))
                ax.imshow(plt.imread(BytesIO(pix.tobytes("png"))))
                ax.axis("off")
                ax.set_title("Source exhibit | He et al., arXiv v6 (CC BY 4.0)")
                finish(fig)
        fig, ax = plt.subplots(figsize=(10, 3.8), layout="constrained")
        ax.plot(rates.index, rates.supply * 100, lw=0.8, label="Supply")
        ax.plot(rates.index, rates.borrow * 100, lw=0.8, label="Borrow")
        ax.set(
            ylabel="Annual rate (%)",
            title="8   Aave stablecoin rates | reconstructed from Figure 8 vectors",
        )
        ax.legend()
        finish(fig)
        threshold_page(9, list(START), "high", False)
        fig, ax = plt.subplots(figsize=(7, 3.7), layout="constrained")
        p = np.linspace(-0.0015, 0.0015, 401)
        ax.plot(p * 1e4, funding_curve(p) * 1e4, c=BLUE)
        ax.set(
            xlabel="Weighted premium (bp)",
            ylabel="Funding rate (bp)",
            title="10   Binance funding clamp before contract-specific caps",
        )
        finish(fig)
        threshold_page(11, ["BTC"], "high", True)
        for number, tier in enumerate(FEES, 12):
            threshold_page(number, list(START), tier, True)
    # The report table compares levels. This figure locates gains and drawdowns in time.
    ledger = pd.read_parquet(RESULT / "high_fee_ledger.parquet").query("asset=='BTC'")
    fig, (top, bottom) = plt.subplots(
        2,
        1,
        sharex=True,
        figsize=(8.5, 4.5),
        height_ratios=[2, 1],
        layout="constrained",
    )
    for rule, label, color in [
        ("theory", "Fixed thresholds", BLUE),
        ("rolling", "Rolling thresholds", ORANGE),
    ]:
        returns = ledger.loc[ledger.rule == rule, "net"]
        wealth = (1 + returns).cumprod()
        drawdown = 100 * (wealth / wealth.cummax().clip(lower=1) - 1)
        top.plot(wealth.resample("D").last(), c=color, lw=1.25, label=label)
        bottom.plot(drawdown.resample("D").min(), c=color, lw=0.85)
    top.legend(frameon=False)
    top.set(
        ylabel="Equity (start = 1)", title="BTC | high fees | both trading directions"
    )
    bottom.set(ylabel="Drawdown (%)", xlabel="UTC")
    fig.savefig(RESULT / "btc_equity.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    plot()
