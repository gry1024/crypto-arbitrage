"""Hourly event ledger for a cash-and-carry trade. All code, including grid search, is Python."""

from itertools import combinations

import numpy as np
import pandas as pd
from numba import njit

KAPPA = 1095.0
HOURS = 365 * 24
FEES = {
    "zero": (0.0, 0.0),
    "low": (0.000225, 0.000018),
    "medium": (0.00045, 0.000072),
    "high": (0.000675, 0.000144),
}
COLUMNS = ["price", "funding", "fees", "carry", "position", "held", "closed_hours"]
GRID = list(combinations(np.arange(21) / 10, 2))  # (exit, entry), 210 strict pairs


def bounds(fees):
    cost = 2 * sum(fees)
    return KAPPA * np.log1p(-cost), KAPPA * np.log1p(cost)


@njit
def events(
    data,
    upper,
    lower,
    exit_band,
    spot_fee,
    perp_fee,
    long_only,
    charge_carry,
    band_rule=False,
):
    """Settle the old position, mark to market, then execute the signal. Liquidate at sample end."""
    n = len(data)
    out = np.zeros((n, 7))
    equity = 1.0
    qty = 0.0  # signed spot units; the linear perpetual holds the opposite quantity
    entry = -1
    side = 0
    for t in range(n):
        spot, perp, signal, funding, borrow, supply = data[t]
        old_equity = equity
        if side:
            ds = spot - data[t - 1, 0]
            df = perp - data[t - 1, 1]
            out[t, 0] = qty * (ds - df)
            out[t, 1] = qty * funding
            if charge_carry:
                rate = borrow if side > 0 else supply
                out[t, 3] = -qty * data[t - 1, 0] * rate / HOURS
            equity += out[t, 0] + out[t, 1] + out[t, 3]
        target = side
        if t == n - 1:
            target = 0
        elif np.isfinite(signal):
            # Appendix C specifies an open interval. At zero width use a zero crossing.
            if band_rule and exit_band[t] > 0:
                close = abs(signal) < exit_band[t]
                reverse = (side == -1 and signal > upper[t]) or (
                    side == 1 and not long_only and signal < lower[t]
                )
                close = close or reverse
            else:
                close = (side == 1 and signal <= 0) or (side == -1 and signal >= 0)
            if close:
                target = 0
            if target == 0 and signal > upper[t]:
                target = 1
            elif target == 0 and not long_only and signal < lower[t]:
                target = -1
        if target != side:
            unit_fee = spot * spot_fee + perp * perp_fee
            if side:
                cost = abs(qty) * unit_fee
                out[t, 2] -= cost
                equity -= cost
                out[t, 6] = t - entry
            qty = 0.0
            if target:
                # Normalize invested capital to gross notional (spot plus perpetual).
                qty = target * equity / (spot + perp + unit_fee)
                cost = abs(qty) * unit_fee
                out[t, 2] -= cost
                equity -= cost
                entry = t
        if equity <= 0:
            raise ValueError("Nonpositive simulated equity")
        out[t, :4] /= old_equity
        out[t, 4] = target
        out[t, 5] = side != 0
        side = target
    return out


@njit
def score(ledger):
    total, squares, active = 0.0, 0.0, 0
    for t in range(len(ledger)):
        ret = ledger[t, :4].sum()
        if ledger[t, 5] or ret != 0:
            total += ret
            squares += ret * ret
            active += 1
    if active < 2:
        return -np.inf
    variance = (squares - total * total / active) / (active - 1)
    if variance <= 0:
        return -np.inf
    return (total / active) / np.sqrt(variance) * np.sqrt(HOURS * active / len(ledger))


@njit
def choose(data, grid, fees, long_only, charge_carry):
    best, choice = -np.inf, -1
    for i, (exit_band, entry) in enumerate(grid):
        ledger = events(
            data,
            np.full(len(data), entry),
            np.full(len(data), -entry),
            np.full(len(data), exit_band),
            fees[0],
            fees[1],
            long_only,
            charge_carry,
            True,
        )
        value = score(ledger)
        if value > best:
            best, choice = value, i
    return choice


def signals(panel, rates, lag_days=0, next_open=False, paired_marks=True):
    day = panel.index.normalize() - pd.Timedelta(days=lag_days)
    daily = rates.reindex(day).ffill()
    r = np.where(panel.perp > panel.spot, daily.borrow, daily.supply)
    signal = KAPPA * np.log(panel.perp / panel.spot) - r
    prices = panel[["spot_open", "perp_open"] if next_open else ["spot", "perp"]].copy()
    prices.columns = ["spot", "perp"]
    # Gaps suspend orders. Retain the last valuation until both venues quote again.
    prices["signal"] = signal.where(prices.notna().all(axis=1))
    paired = prices[["spot", "perp"]].notna().all(axis=1)
    if paired_marks:
        prices.loc[~paired, ["spot", "perp"]] = np.nan
    prices[["spot", "perp"]] = prices[["spot", "perp"]].ffill()
    prices["funding"] = panel.funding_cash
    prices["borrow"] = daily.borrow.to_numpy()
    prices["supply"] = daily.supply.to_numpy()
    return prices.dropna(subset=["spot", "perp", "borrow", "supply"])


def run(frame, fees, long_only=False, rolling=False, carry=False):
    data = np.ascontiguousarray(frame.to_numpy(dtype=float))
    index = frame.index
    lo, up = bounds(fees)
    thresholds = pd.DataFrame({"upper": up, "lower": lo, "exit": 0.0}, index=index)
    selections = []
    if rolling:
        # Before six complete months exist, use the prespecified theoretical rule.
        first = index[0]
        for month in pd.date_range(
            first.normalize().replace(day=1), index[-1], freq="MS"
        ):
            left = month - pd.DateOffset(months=6)
            if left < first:
                continue
            a, b, c = index.searchsorted([left, month, month + pd.DateOffset(months=1)])
            training = data[a:b]
            choice = choose(training, np.asarray(GRID), fees, long_only, carry)
            if choice < 0:
                continue
            exit_band, entry = GRID[choice]
            thresholds.iloc[b:c] = (entry, -entry, exit_band)
            selections.append((month, left, index[b - 1], exit_band, entry))
    values = events(
        data,
        *(thresholds[k].to_numpy() for k in ("upper", "lower", "exit")),
        *fees,
        long_only,
        carry,
        rolling,
    )
    ledger = pd.DataFrame(values, index=thresholds.index, columns=COLUMNS)
    ledger["net"] = ledger[["price", "funding", "fees", "carry"]].sum(axis=1)
    return ledger, selections


def summary(ledger):
    active = ledger.held.astype(bool) | ledger.net.ne(0)
    x = ledger.loc[active, "net"]
    scale = HOURS * active.mean()
    ret = ledger.net.mean() * HOURS
    vol = x.std() * np.sqrt(scale) if len(x) > 1 else 0.0
    wealth = (1 + ledger.net).cumprod()
    peaks = wealth.cummax().clip(lower=1.0)
    return {
        "sr": ret / vol if vol else np.nan,
        "return": 100 * ret,
        "vol": 100 * vol,
        "mdd": 100 * (wealth / peaks - 1).min(),
        "active": 100 * active.mean(),
        "hours": ledger.closed_hours.replace(0, np.nan).mean(),
        **{
            k: 100 * HOURS * ledger[k].mean()
            for k in ("price", "funding", "fees", "carry")
        },
    }
