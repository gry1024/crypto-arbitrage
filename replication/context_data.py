"""Digitize only the two contextual market charts from the authors' v6 EPS sources."""

import re
import sys
import tarfile
from io import BytesIO

import numpy as np
import pandas as pd
import requests
from market_data import INPUT

SOURCE = "https://arxiv.org/src/2212.06888v6"
STROKE = re.compile(
    r"([\d. ]+ set(?:gray|rgbcolor))\ngsave\n[^\n]*clipbox\n"
    r"((?:(?:[-\d.]+ [-\d.]+ [lm])\n)+)"
)


def coordinates(eps):
    ticks = np.array(re.findall(r"^([\d.]+) ([\d.]+) o$", eps, re.M), float)
    paths = []
    for _, lines in STROKE.findall(eps):
        points = np.array([line.split()[:2] for line in lines.splitlines()], float)
        if len(points) > 500:
            paths.append(points)
    return ticks, paths


def prepare(source_file=None):
    target = INPUT / "market_context.csv"
    if target.exists():
        return
    if source_file is None:
        response = requests.get(SOURCE, timeout=90)
        response.raise_for_status()
        source_file = BytesIO(response.content)
    else:
        source_file = open(source_file, "rb")
    observations = []
    with source_file, tarfile.open(fileobj=source_file, mode="r:gz") as source:
        for name in ("exchange_volume_v2", "exchanges_fr_bitcoin"):
            eps = source.extractfile(f"figures/{name}.eps").read().decode("latin1")
            ticks, paths = coordinates(eps)
            if name.startswith("exchange_volume"):
                # First two x ticks: Jan/May 2020. Left axis billions; right axis multiples.
                start, days = "2020-01-01", 121
                axes = [
                    ("perp_volume_bn", ticks[9, 1], ticks[10, 1], 0, 50),
                    ("perp_spot_ratio", ticks[16, 1], ticks[17, 1], 1, 0.5),
                ]
            else:
                # May/Sep 2020; left y ticks are -200%, 0%, 200%, 400%.
                start, days = "2020-05-01", 123
                axes = [
                    (k, ticks[9, 1], ticks[10, 1], 0, 2)
                    for k in ("Binance", "Bitfinex", "Huobi", "Bybit", "FTX")
                ]
            assert len(axes) == len(paths)
            for path, (series, y0, y1, v0, increment) in zip(paths, axes):
                day = (path[:, 0] - ticks[0, 0]) * days / (ticks[1, 0] - ticks[0, 0])
                value = v0 + (path[:, 1] - y0) * increment / (y1 - y0)
                index = pd.Timestamp(start, tz="UTC") + pd.to_timedelta(
                    np.rint(day * 24).astype(int), unit="h"
                )
                observations.append(
                    pd.DataFrame({"utc": index, "series": series, "value": value})
                )
    pd.concat(observations).to_csv(target, index=False, float_format="%.8g")


if __name__ == "__main__":
    prepare(sys.argv[1] if len(sys.argv) > 1 else None)
