"""Recover v6 Figure 8 daily rates and the original LTW weekly factor workbook."""

from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pymupdf
import requests
from market_data import END, INPUT, PDF

FACTOR_URL = "https://dl.dropboxusercontent.com/s/ziyh9pjooroxali/LTW_3factor.xlsx"


def daily_rates():
    # PDF p.49. The blue/orange vector paths retain the authors' plotted vertices.
    with pymupdf.open(PDF) as doc:
        page = doc[48]
        assert "Annualized interest rate from Aave" in page.get_text()
        drawings = page.get_drawings()
    curves = [d for d in drawings if len(d["items"]) > 1000]
    ticks = [
        d["items"][0]
        for d in drawings
        if len(d["items"]) == 1 and d["items"][0][0] == "l"
    ]
    y_grid = sorted(
        {a.y for _, a, b in ticks if 0 < a.x - b.x < 2 and a.y == b.y}, reverse=True
    )
    x_ticks = sorted({a.x for _, a, b in ticks if 0 < b.y - a.y < 2 and a.x == b.x})
    # Horizontal grid lines are 0.05 apart. The first two date ticks are July/Jan.
    dx = (x_ticks[1] - x_ticks[0]) / 184
    dates = pd.date_range(
        pd.Timestamp("2020-01-08", tz="UTC"), END.normalize(), tz="UTC", name="utc"
    )
    offsets = (dates - pd.Timestamp("2020-07-01", tz="UTC")).days
    result = pd.DataFrame(index=dates)
    assert len(y_grid) == 9 and len(x_ticks) == 8 and len(curves) == 2
    for d in curves:
        name = "borrow" if d["color"][0] > 0.9 else "supply"
        path = d["items"]
        points = np.array([list(path[0][1])] + [list(item[2]) for item in path])
        days = (points[:, 0] - x_ticks[0]) / dx
        assert np.abs(np.rint(days) - days).max() < 0.01
        days = np.rint(days).astype(int)
        # Matplotlib removes nearly collinear vertices; retain flags for interpolated days.
        rates = (y_grid[0] - points[:, 1]) * 0.05 / (y_grid[0] - y_grid[1])
        assert (
            days[0] == offsets[0] and days[-1] == offsets[-1] - 1
        )  # March 11 carries March 10.
        result[name] = np.interp(offsets, days, rates)
        result[name + "_vertex"] = np.isin(offsets, days)
    assert result[["borrow", "supply"]].min().min() >= 0
    return result


def prepare():
    INPUT.mkdir(exist_ok=True)
    treasury = INPUT / "treasury_daily.csv"
    if not treasury.exists():
        url = (
            "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
            "F-F_Research_Data_Factors_daily_CSV.zip"
        )
        response = requests.get(url, timeout=35)
        response.raise_for_status()
        with ZipFile(BytesIO(response.content)) as z:
            raw = pd.read_csv(z.open(z.namelist()[0]), skiprows=4)
        key = raw.iloc[:, 0].astype(str).str.strip()
        rows = raw[key.str.fullmatch(r"\d{8}")].copy()
        rows.index = pd.to_datetime(key.loc[rows.index], format="%Y%m%d", utc=True)
        # A business-day RF percentage converted to an annual decimal, usable next day.
        rates = (rows.RF.astype(float) * 252 / 100).loc["2020-01-01":"2024-03-11"]
        rates.index.name = "utc"
        rates.to_csv(treasury)
    aave = INPUT / "aave_figure8.csv"
    if not aave.exists():
        daily_rates().to_csv(aave, float_format="%.9f")
    target = INPUT / "ltw_weekly.csv"
    if not target.exists():
        response = requests.get(FACTOR_URL, timeout=30)
        response.raise_for_status()
        factors = pd.read_excel(BytesIO(response.content), header=5)
        factors = factors.loc[factors.yyww.between(202001, 202314)]
        assert factors.yyww.is_unique and factors.yyww.iloc[-1] == 202314
        factors.to_csv(target, index=False)


if __name__ == "__main__":
    prepare()
