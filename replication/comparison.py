"""Join independent estimates to the printed PDF cells. Use PDF numbering throughout."""

import re
import subprocess

import numpy as np
import pandas as pd
from market_data import PDF, RESULT, START

MEASURES = {
    "SR": "sr",
    "Return": "return",
    "Volatility": "vol",
    "MaxDD": "mdd",
    "α": "alpha",
    "tα": "t_alpha",
    "Active %": "active",
    "OtC time": "hours",
    "N": "n",
    "Funding": "funding",
    "Price": "price",
}
NUM = r"-?\d+(?:\.\d+)?"


def compare():
    pages = subprocess.check_output(
        ["pdftotext", "-layout", str(PDF), "-"], text=True
    ).split("\f")
    perf = pd.read_csv(RESULT / "performance.csv").set_index(
        ["asset", "rule", "tier", "side", "year"]
    )
    records = []

    def add(table, cell, metric, paper, estimate):
        records.append(
            dict(
                table=table,
                cell=cell,
                metric=metric,
                paper=paper,
                estimate=estimate,
                difference=estimate - paper,
            )
        )

    for x in pd.read_csv(RESULT / "sample.csv").itertuples():
        add(2, x.asset, "n", x.paper, x.hours)
    fees = pd.read_csv(RESULT / "fees.csv").set_index("tier")
    for line in pages[23].splitlines()[1:5]:
        tier, *numbers = line.split()
        for k, n in zip(("spot", "perp", "lower", "upper"), numbers):
            add(
                3,
                tier,
                k,
                float(n.strip("%")),
                100 * fees.at["zero" if tier == "No" else tier.lower(), k],
            )
    moments = pd.read_csv(RESULT / "deviations.csv").set_index(["asset", "variable"])
    for line in pages[26].splitlines():
        match = re.fullmatch(
            r"\s*(BTC|ETH|DOGE|BNB|ADA)\s+((?:[-.\d]+\s+){7}[-.\d]+)\s*", line
        )
        if match:
            v = list(map(float, match[2].split()))
            for j, kind in enumerate(("rho", "abs_rho")):
                for i, k in enumerate(("mean", "median", "std", "p_nw")):
                    add(
                        4,
                        match[1] + "/" + kind,
                        k,
                        v[4 * j + i],
                        moments.loc[(match[1], kind), k],
                    )
    corr = pd.read_csv(RESULT / "correlations.csv", index_col=0)
    row = 0
    for line in pages[28].splitlines():
        vals = re.findall(r"(?<!\S)(-?\d+\.\d\d)(?!\S)", line)
        if not vals:
            continue
        assert len(vals) == 14 - row
        for i, v in enumerate(vals, row + 1):
            add(5, corr.index[row], corr.columns[i], float(v), corr.iloc[row, i])
        row += 1
    assert row == 14
    for table, page in {
        6: 33,
        7: 35,
        8: 36,
        9: 37,
        11: 56,
        12: 57,
        13: 58,
        14: 60,
    }.items():
        by_fee = table in (6, 11)
        years = ["2020", "2021", "2022", "2023", "2024", "all"]
        tiers = ["zero", "low", "medium", "high"]
        side = "long_spot" if table in (8, 13) else "both"
        rule = "rolling" if table >= 11 else "theory"
        asset = None
        for line in pages[page - 1].splitlines():
            line = line.strip()
            if line.startswith("Table "):
                break
            parts = line.split(maxsplit=1)
            if parts and parts[0] in START:
                asset, line = parts
            if asset is None:
                continue
            match = re.match(
                r"^(SR|Return|Volatility|MaxDD|α|tα|Active %|OtC time|N|Funding|Price)\s+(.+)$",
                line,
            )
            if not match:
                continue
            k = MEASURES[match[1]]
            values = match[2].replace(",", "").split()
            dimensions = tiers if by_fee else years
            assert len(values) == len(dimensions), (page, asset, k, values)
            for d, v in zip(dimensions, values):
                tier = d if by_fee else ("zero" if table in (9, 14) else "high")
                year = "all" if by_fee else d
                paper = float(v) if re.fullmatch(NUM, v) else np.nan
                est = perf.loc[(asset, rule, tier, side, year), k]
                add(table, f"{asset}/{tier}/{side}/{year}", k, paper, est)
    # Table 10 layout repeats the time control in all three specifications.
    reg = pd.read_csv(RESULT / "panel_regression.csv")
    original = {
        "rho": {
            "time": [(-0.23, -4.52), (-0.14, -3.53), (-0.25, -6.47)],
            "ret": [(0.13, 4.52), (0.20, 10.43)],
            "vol": [(-0.04, -6.02)],
            "r2": [0.09, 0.26, 0.33],
        },
        "abs_rho": {
            "time": [(-0.11, -5.22), (-0.08, -4.88), (-0.10, -5.00)],
            "ret": [(0.05, 4.07), (0.06, 5.00)],
            "vol": [(-0.01, -1.50)],
            "r2": [0.07, 0.13, 0.14],
        },
    }
    for x in reg.itertuples():
        model = original[x.variable]
        cell = f"{x.variable}/{x.spec}"
        coef, t = model[x.term][x.spec - {"time": 1, "ret": 2, "vol": 3}[x.term]]
        add(10, cell, x.term, coef, x.coef)
        add(10, cell, "t_" + x.term, t, x.t)
        if x.term == "time":
            add(10, cell, "r2", model["r2"][x.spec - 1], x.r2)
            add(10, cell, "n", 7235, x.n)
    result = pd.DataFrame(records).sort_values(["table", "cell", "metric"])
    assert set(result.table) == set(range(2, 15))
    result.to_csv(RESULT / "paper_comparison.csv", index=False, float_format="%.9g")


if __name__ == "__main__":
    compare()
