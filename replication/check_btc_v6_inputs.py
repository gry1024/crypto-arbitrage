"""Quick BTC-only check of Tables 2–4, using the same inputs as the full replication."""

import numpy as np
import pandas as pd
from engine import FEES, bounds, signals
from market_data import INPUT, build_asset
from paper_inputs import prepare


def main():
    INPUT.mkdir(exist_ok=True)
    if not (INPUT / "BTC.parquet").exists():
        build_asset("BTC")
    prepare()
    panel = pd.read_parquet(INPUT / "BTC.parquet")
    rates = pd.read_csv(INPUT / "aave_figure8.csv", index_col=0, parse_dates=True)
    treasury = pd.read_csv(
        INPUT / "treasury_daily.csv", index_col=0, parse_dates=True
    ).RF
    daily = treasury.reindex(
        rates.index - pd.Timedelta(days=1), method="ffill"
    ).set_axis(rates.index)
    print("Table 3 fee-implied annualized bounds")
    for tier, fee in FEES.items():
        low, high = bounds(fee)
        print(f"  {tier}: {low:.1%} to {high:.1%}")
    print(
        f"Table 2: {len(panel):,} calendar hours; {panel[['spot', 'perp']].dropna().shape[0]:,} observed pairs"
    )
    for label, r in [
        ("Aave (Figure 8)", rates),
        ("T-bill (footnote 7)", pd.DataFrame({"borrow": daily, "supply": daily})),
    ]:
        rho = signals(panel, r).signal.dropna()
        print(
            f"{label}: mean {rho.mean():.2%}, median {rho.median():.2%}, SD {rho.std():.2%}, mean |rho| {np.abs(rho).mean():.2%}"
        )


if __name__ == "__main__":
    main()
