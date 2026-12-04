"""Verify the cash-flow identities in Table 1 and the two no-arbitrage propositions."""

import numpy as np
import sympy as sy


def funding_curve(premium):
    return premium + np.clip(0.0001 - premium, -0.0005, 0.0005)


def verify():
    k, r, dividend, spot, future, ds, df, cost = sy.symbols("k r dividend S F dS dF C")
    weight = k / (k - r + dividend)
    u = future - weight * spot
    # Integrands before discounting. The reverse trade changes every cash-flow sign.
    legs = (
        -df + k * (future - spot) + weight * (ds + dividend * spot) - weight * r * spot
    )
    reduced = -(df - weight * ds) + k * u
    assert sy.simplify(legs - reduced) == 0
    assert sy.simplify((-legs) - (-reduced)) == 0
    assert sy.simplify(weight - 1 - (r - dividend) * weight / k) == 0
    # Integration by parts produces the same instantaneous discounted gain.
    t = sy.symbols("t")
    dev = sy.Function("u")(t)
    direct = sy.exp(-r * t) * (-dev.diff(t) + k * dev)
    parts = -sy.diff(sy.exp(-r * t) * dev, t) + (k - r) * sy.exp(-r * t) * dev
    assert sy.simplify(direct - parts) == 0
    # If profit never occurs outside the cost band, the comparison path grows
    # exponentially from u0-C (or u0+C). This contradicts the assumed bounded gap.
    u0 = sy.symbols("u0")
    for start in (u0 - cost, u0 + cost):
        bound = start * sy.exp(k * t)
        assert (
            sy.simplify(
                sy.diff(sy.exp(-r * t) * bound, t) - (k - r) * sy.exp(-r * t) * bound
            )
            == 0
        )
    assert np.allclose(
        funding_curve(np.array([-0.001, -0.0004, 0.0001, 0.0006, 0.001])),
        [-0.0005, 0.0001, 0.0001, 0.0001, 0.0005],
    )


if __name__ == "__main__":
    verify()
