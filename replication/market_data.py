"""Build only the observations needed by the v6 paper from Binance monthly ZIPs."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import local
from zipfile import ZipFile

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "inputs"
RESULT = ROOT / "results"
PDF = ROOT.parent / "文献" / "Fundamentals-of-Perpetual-Futures-v6.pdf"
START = dict(
    BTC="2020-01-08",
    ETH="2020-01-08",
    BNB="2020-02-10",
    DOGE="2020-07-10",
    ADA="2020-01-31",
)
END = pd.Timestamp("2024-03-11 02:00", tz="UTC")  # Table 7 has 1,682 hours in 2024.
HOSTS = (
    "https://s3.ap-northeast-1.amazonaws.com/data.binance.vision/data",
    "https://data.binance.vision/data",
)
threads = local()


def download(path):
    if not hasattr(threads, "http"):
        threads.http = requests.Session()
    for attempt in range(4):
        try:
            response = threads.http.get(
                f"{HOSTS[attempt % 2]}/{path}", timeout=(12, 35)
            )
            response.raise_for_status()
            with (
                ZipFile(BytesIO(response.content)) as archive,
                archive.open(archive.namelist()[0]) as f,
            ):
                return pd.read_csv(f, header=None, dtype=str)
        except (requests.RequestException, OSError):
            if attempt == 3:
                raise


def month_data(job):
    asset, kind, month = job
    symbol = asset + "USDT"
    if kind == "funding":
        frame = download(
            f"futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"
        )
        frame = frame[frame[0].str.isnumeric()].astype(float)
        times = pd.to_datetime(frame[0].astype("int64"), unit="ms", utc=True)
        return pd.DataFrame({"rate": frame[2].to_numpy()}, index=times)
    segment = "spot" if kind in ("spot", "warmup") else "futures/um"
    field = "markPriceKlines" if kind == "mark" else "klines"
    interval = "1d" if kind == "warmup" else "1h"
    frame = download(
        f"{segment}/monthly/{field}/{symbol}/{interval}/{symbol}-{interval}-{month}.zip"
    )
    frame = frame[frame[0].str.isnumeric()]
    dates = pd.to_datetime(frame[0].astype("int64"), unit="ms", utc=True)
    if kind == "mark":
        return pd.DataFrame({"mark": frame[1].astype(float).to_numpy()}, index=dates)
    if kind == "warmup":
        return pd.DataFrame({"spot": frame[4].astype(float).to_numpy()}, index=dates)
    complete = frame[6].astype("int64") + 1 == frame[0].astype("int64") + 3_600_000
    return pd.DataFrame(
        {
            kind + "_open": frame[1].astype(float).to_numpy(),
            kind: frame[4].astype(float).where(complete).to_numpy(),
        },
        index=dates,
    )


def build_asset(asset):
    start = pd.Timestamp(START[asset], tz="UTC")
    # Include the preceding bar, which closes exactly at the left boundary.
    months = pd.period_range(
        (start - pd.Timedelta(hours=1)).date(), END.date(), freq="M"
    )
    history = pd.period_range(
        (start - pd.Timedelta(days=122)).date(), start.date(), freq="M"
    )
    jobs = [
        (asset, k, str(m))
        for k in ("spot", "perp", "funding", "mark")
        for m in months
        if k == "spot" or m >= start.tz_localize(None).to_period("M")
    ]
    jobs += [(asset, "warmup", str(m)) for m in history]
    with ThreadPoolExecutor(max_workers=12) as pool:
        chunks = list(pool.map(month_data, jobs))

    def joined(kind):
        frame = pd.concat(
            [chunk for job, chunk in zip(jobs, chunks) if job[1] == kind]
        ).sort_index()
        if not frame.index.is_unique:
            raise ValueError(f"Duplicate {asset} {kind} timestamp")
        return frame

    clock = pd.date_range(start, END, inclusive="left", freq="h", name="utc")
    panel = pd.DataFrame(index=clock)
    for market in ("spot", "perp"):
        candles = joined(market)
        panel[market] = candles[market].shift(freq="h")
        panel[market + "_open"] = candles[market + "_open"]
    f = joined("funding")
    f = f.loc[(f.index >= start) & (f.index < END)].copy()
    hour = f.index.floor("h")
    if hour.has_duplicates or ((f.index - hour) > pd.Timedelta(minutes=1)).any():
        raise ValueError(f"Unexpected funding settlement clock for {asset}")
    f["mark"] = joined("mark")["mark"].reindex(hour).to_numpy()
    f["mark_source"] = "hour_open"
    for timestamp in f.index[f.mark.isna()]:
        # Binance omits some early mark bars. Try the settlement record itself first.
        url = "https://fapi.binance.com/fapi/v1/fundingRate"
        params = {
            "symbol": asset + "USDT",
            "startTime": timestamp.value // 10**6,
            "limit": 1,
        }
        try:
            response = requests.get(url, params=params, timeout=8)
            response.raise_for_status()
            event = response.json()[0]
            mark = (
                float(event["markPrice"])
                if event["fundingTime"] == params["startTime"]
                else np.nan
            )
        except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
            mark = np.nan
        source = "settlement_api"
        if not np.isfinite(mark):
            mark = panel.at[timestamp.floor("h"), "perp_open"]
            source = "trade_open_proxy"
        f.loc[timestamp, ["mark", "mark_source"]] = [mark, source]
    if f.isna().any().any():
        raise ValueError(f"Missing settlement mark for {asset}")
    f.index.name = "settlement_utc"
    panel["funding_cash"] = pd.Series((f.rate * f.mark).to_numpy(), index=hour).reindex(
        clock, fill_value=0
    )
    panel["funding_rate"] = pd.Series(f.rate.to_numpy(), index=hour).reindex(clock)
    warmup = joined("warmup").loc[
        lambda x: (x.index >= start - pd.Timedelta(days=122)) & (x.index < start)
    ]
    warmup.index.name = "utc"
    if not (panel[["spot", "perp"]].stack() > 0).all():
        raise ValueError("Nonpositive price")
    # Write the completed symbol last so a failed fetch can be retried.
    f.to_parquet(INPUT / f"{asset}_settlements.parquet")
    warmup.to_parquet(INPUT / f"{asset}_prior_days.parquet")
    temp = INPUT / f"{asset}.tmp"
    panel.to_parquet(temp)
    temp.replace(INPUT / f"{asset}.parquet")
    print(
        f"{asset}: {panel[['spot', 'perp']].dropna().shape[0]:,} paired closes; {len(f):,} settlements",
        flush=True,
    )


def prepare():
    INPUT.mkdir(exist_ok=True)
    for asset in START:
        if any(
            not (INPUT / f"{asset}{suffix}.parquet").exists()
            for suffix in ("", "_prior_days", "_settlements")
        ):
            build_asset(asset)


if __name__ == "__main__":
    prepare()
