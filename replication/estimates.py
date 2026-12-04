"""Paper tables 2–5, panel regressions and weekly factor alphas."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from engine import signals
from market_data import INPUT, START
from scipy.stats import norm

PAPER_N = dict(BTC=36578, ETH=36578, BNB=35777, DOGE=32152, ADA=36017)


def weekly_alpha(ledger, factors):
    # LTW week 1 = Jan 1–7. Week 52 absorbs the remaining days of the year.
    idx = ledger.index
    key = idx.year * 100 + np.minimum(52, (idx.dayofyear - 1) // 7 + 1)
    weekly = (1 + ledger.net).groupby(key).prod() - 1
    # Keep complete strategy weeks, including weeks with zero trading.
    first = idx[0].normalize()
    weekly = (
        weekly.loc[weekly.index > key[0]]
        if first.dayofyear % 7 != 1 or idx[0].hour != 0
        else weekly
    )
    weekly = weekly.iloc[:-1] if len(weekly) and weekly.index[-1] == key[-1] else weekly
    data = factors.join(weekly.rename("strategy"), how="inner")
    model = sm.OLS(
        data.strategy, sm.add_constant(data[["cmkt", "csize", "cmom"]])
    ).fit()
    return {
        "alpha": 5200 * model.params["const"],
        "t_alpha": model.tvalues["const"],
        "weeks": len(data),
    }


def newey_west_p(series):
    # The paper omits this bandwidth for Table 4. Use daily means and 120 daily lags.
    daily = series.resample("D").mean().dropna().to_numpy()
    model = sm.OLS(daily, np.ones((len(daily), 1))).fit(
        cov_type="HAC", cov_kwds={"maxlags": 120}
    )
    return 2 * norm.sf(abs(model.tvalues[0]))


def describe(panels, rates):
    coverage, moments, series, regressors = [], [], {}, []
    for asset, panel in panels.items():
        signal = signals(panel, rates).signal
        price = panel.spot.dropna()
        assert len(signal) == PAPER_N[asset]
        coverage.append(
            dict(
                asset=asset,
                start=signal.index[0],
                end=signal.index[-1],
                hours=len(signal),
                observed=int(signal.count()),
                paper=PAPER_N[asset],
                settlements=int(panel.funding_rate.notna().sum()),
            )
        )
        for label, values in (("rho", signal), ("abs_rho", signal.abs())):
            moments.append(
                dict(
                    asset=asset,
                    variable=label,
                    mean=values.mean(),
                    median=values.median(),
                    std=values.std(),
                    p_nw=newey_west_p(values),
                )
            )
        daily = signal.resample("D").mean()
        # A price stamped midnight is the close of the preceding trading day.
        closes = price.shift(freq="-1s").resample("D").last()
        prior = pd.read_parquet(INPUT / f"{asset}_prior_days.parquet").spot
        spot = pd.concat([prior, closes]).groupby(level=0).last().sort_index()
        ret = np.log(spot).diff()
        series["rho_" + asset] = daily
        series["funding_" + asset] = panel.funding_rate.resample("D").mean()
        series["return_" + asset] = ret.reindex(daily.index)
        regressors.append(
            pd.DataFrame(
                {
                    "asset": asset,
                    "rho": daily,
                    "abs_rho": daily.abs(),  # Equation (10) uses the magnitude of the daily deviation.
                    "time": (daily.index - pd.Timestamp(START["BTC"], tz="UTC")).days
                    / 365,
                    "ret": (ret.shift(1).rolling(120).mean() * 365).reindex(
                        daily.index
                    ),
                    "vol": (ret.shift(1).rolling(120).std() * np.sqrt(365)).reindex(
                        daily.index
                    ),
                }
            )
        )
    observations = pd.concat(regressors).dropna().sort_index()
    # Paper Table 10 has 150 fewer coin-days than the full daily panel.
    # A 30-day initial exclusion per asset reproduces N; report the untrimmed fit as well.
    days_from_start = observations.groupby("asset").cumcount()
    matched = panel_fit(observations.loc[days_from_start >= 30])
    full = panel_fit(observations)
    daily_data = pd.DataFrame(series)
    order = [kind + "_" + a for kind in ("rho", "funding", "return") for a in START]
    return (
        pd.DataFrame(coverage),
        pd.DataFrame(moments),
        daily_data[order],
        matched,
        full,
    )


def panel_fit(observations):
    coefs = []
    for y in ("rho", "abs_rho"):
        for spec, terms in enumerate(
            [["time"], ["time", "ret"], ["time", "ret", "vol"]], 1
        ):
            fixed = pd.get_dummies(observations.asset, drop_first=True, dtype=float)
            design = sm.add_constant(pd.concat([observations[terms], fixed], axis=1))
            days = pd.factorize(observations.index, sort=True)[0]
            fit = sm.OLS(observations[y], design).fit(
                cov_type="hac-groupsum",
                cov_kwds={"time": days, "maxlags": 120, "use_correction": False},
            )
            for term in terms:
                coefs.append(
                    dict(
                        variable=y,
                        spec=spec,
                        term=term,
                        coef=fit.params[term],
                        t=fit.tvalues[term],
                        r2=fit.rsquared,
                        n=len(design),
                    )
                )
    return pd.DataFrame(coefs)
