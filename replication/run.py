"""Rebuild the empirical tables with the v6 data and the Python event ledger."""

import market_data
import pandas as pd
import paper_inputs
from engine import FEES, bounds, run, signals, summary
from estimates import describe, weekly_alpha
from market_data import INPUT, RESULT, START


def save(rows, name):
    pd.DataFrame(rows).to_csv(RESULT / name, index=False, float_format="%.9g")


def main():
    from theory import verify

    verify()
    market_data.prepare()
    paper_inputs.prepare()
    RESULT.mkdir(exist_ok=True)
    rates = pd.read_csv(INPUT / "aave_figure8.csv", index_col=0, parse_dates=True)
    treasury = pd.read_csv(
        INPUT / "treasury_daily.csv", index_col=0, parse_dates=True
    ).RF
    treasury = treasury.reindex(
        rates.index - pd.Timedelta(days=1), method="ffill"
    ).set_axis(rates.index)
    treasury_rates = pd.DataFrame({"borrow": treasury, "supply": treasury})
    factors = pd.read_csv(INPUT / "ltw_weekly.csv").set_index("yyww")
    panels = {a: pd.read_parquet(INPUT / f"{a}.parquet") for a in START}
    coverage, moments, daily, regressions, full_regressions = describe(panels, rates)
    save(coverage, "sample.csv")
    save(moments, "deviations.csv")
    daily.corr().to_csv(RESULT / "correlations.csv", float_format="%.7f")
    daily.to_parquet(RESULT / "daily.parquet")
    save(regressions, "panel_regression.csv")
    save(full_regressions, "panel_full_sample.csv")
    save(
        [
            dict(
                tier=k, spot=s, perp=f, lower=bounds((s, f))[0], upper=bounds((s, f))[1]
            )
            for k, (s, f) in FEES.items()
        ],
        "fees.csv",
    )
    performances, thresholds, sensitivity, audits = [], [], [], []
    for asset, panel in panels.items():
        frame = signals(panel, rates)
        for rolling in (False, True):
            rule = "rolling" if rolling else "theory"
            for tier, fees in FEES.items():
                for long_only in [False, True] if tier == "high" else [False]:
                    ledger, choices = run(frame, fees, long_only, rolling)
                    side = "long_spot" if long_only else "both"
                    key = dict(asset=asset, rule=rule, tier=tier, side=side)
                    for year, group in [
                        ("all", ledger),
                        *ledger.groupby(ledger.index.year),
                    ]:
                        stats = summary(group)
                        if year == "all":
                            stats.update(weekly_alpha(group, factors))
                        performances.append(
                            dict(**key, year=year, n=len(group), **stats)
                        )
                    thresholds.extend(
                        dict(
                            **key, month=m, train_start=a, train_end=b, exit=l, entry=u
                        )
                        for m, a, b, l, u in choices
                    )
                    if tier == "high" and not long_only:
                        audit = ledger.copy()
                        audit["asset"], audit["rule"] = asset, rule
                        audits.append(audit)
        for label, lag, next_open, carry in [
            ("published_close", 0, False, False),
            ("next_open", 0, True, False),
            ("prior_day_rates_next_open", 1, True, False),
            ("with_cash_financing", 0, False, True),
        ]:
            ledger, _ = run(
                signals(panel, rates, lag, next_open), FEES["high"], carry=carry
            )
            sensitivity.append(dict(asset=asset, assumption=label, **summary(ledger)))
        mixed_quotes, _ = run(signals(panel, rates, paired_marks=False), FEES["high"])
        sensitivity.append(
            dict(
                asset=asset,
                assumption="mark_each_leg_at_last_quote",
                **summary(mixed_quotes),
            )
        )
        tbill, _ = run(signals(panel, treasury_rates), FEES["high"])
        sensitivity.append(
            dict(asset=asset, assumption="treasury_proxy", **summary(tbill))
        )
        print(f"Finished {asset}", flush=True)
    save(performances, "performance.csv")
    save(thresholds, "monthly_thresholds.csv")
    save(sensitivity, "sensitivity.csv")
    pd.concat(audits).to_parquet(RESULT / "high_fee_ledger.parquet")
    from comparison import compare
    from figures import plot

    compare()
    plot()


if __name__ == "__main__":
    main()
