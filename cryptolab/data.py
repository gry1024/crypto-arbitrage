"""Binance monthly archives → UTC, paired 5-minute candles and funding events."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests

STEP = 300
FIELDS = ("open", "high", "low", "close", "volume")
HOSTS = (
    "https://data.binance.vision/data",
    "https://s3.ap-northeast-1.amazonaws.com/data.binance.vision/data",
)


def utc(value):
    t = pd.Timestamp(value)
    return t.tz_localize("UTC") if t.tz is None else t.tz_convert("UTC")


def period(start, end):
    a, b = utc(start), utc(end)
    if b <= a or any(t.value % (STEP * 10**9) for t in (a, b)):
        raise ValueError("起止时间必须对齐 5 分钟，且结束晚于开始（UTC，左闭右开）")
    return a, b


def symbols(values):
    result = list(values)
    if (
        not result
        or len(result) != len(set(result))
        or not all(re.fullmatch(r"[A-Z0-9]{2,15}USDT", x) for x in result)
    ):
        raise ValueError("交易对需为不重复的 USDT 币对，如 BTCUSDT")
    return result


def months(start, end):
    a, b = period(start, end)
    return pd.period_range(
        a.tz_localize(None), (b - pd.Timedelta(seconds=1)).tz_localize(None), freq="M"
    ).astype(str)


def archive(path):
    for i in range(4):
        url = HOSTS[i % 2] + "/" + path
        try:
            r = requests.get(url, timeout=(8, 35))
            r.raise_for_status()
            check = requests.get(url + ".CHECKSUM", timeout=(8, 15))
            check.raise_for_status()
            digest = sha256(r.content).hexdigest()
            if check.text.split()[0].lower() != digest:
                raise OSError("SHA256 mismatch: " + url)
            with ZipFile(BytesIO(r.content)) as z, z.open(z.namelist()[0]) as src:
                data = pd.read_csv(src, header=None, dtype=str)
            return data.loc[data[0].str.fullmatch(r"\d+")].copy(), digest
        except (requests.RequestException, OSError) as exc:
            if i == 3:
                raise RuntimeError(f"下载失败 {url}: {exc}") from exc


def millis(column):
    ticks = column.astype("int64")
    return ticks.where(ticks < 10**15, ticks // 1000)


def candles(raw, name):
    start = millis(raw[0])
    if (start % (STEP * 1000)).any() or not (
        millis(raw[6]) == start + STEP * 1000 - 1
    ).all():
        raise ValueError(f"{name} K 线时间边界异常")
    df = raw.loc[:, 1:5].astype(float)
    df.columns = list(FIELDS)
    if (
        not np.isfinite(df).all().all()
        or (df.low <= 0).any()
        or (df.volume < 0).any()
        or (df.high < df[["open", "close", "low"]].max(axis=1)).any()
        or (df.low > df[["open", "close"]].min(axis=1)).any()
    ):
        raise ValueError(f"{name} OHLCV 异常")
    df.index = start.to_numpy() // 1000
    if not df.index.is_unique:
        raise ValueError(f"{name} 时间戳重复")
    return df.add_prefix(name + "_").sort_index()


def cache_file(root, symbol, month):
    return Path(root) / symbol / (month + ".parquet")


def prepare_month(root, symbol, month):
    out = cache_file(root, symbol, month)
    if out.is_file():
        return out
    files = {}

    def get(path):
        raw, digest = archive(path)
        files[path] = digest
        return raw

    def bars(base, kind):
        return get(f"{base}/monthly/{kind}/{symbol}/5m/{symbol}-5m-{month}.zip")

    spot = candles(bars("spot", "klines"), "spot")
    perp = candles(bars("futures/um", "klines"), "perp")
    mark = candles(bars("futures/um", "markPriceKlines"), "mark")
    fund = get(
        f"futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"
    )
    fund_times = millis(fund[0])
    f = pd.DataFrame(
        {"settled_ms": fund_times.to_numpy(), "rate": fund[2].astype(float).to_numpy()},
        index=fund_times.to_numpy() // (STEP * 1000) * STEP,
    )
    if not f.index.is_unique or not np.isfinite(f.rate).all():
        raise ValueError("资金费记录异常")
    f["mark"] = mark.mark_open.reindex(f.index)
    if f.mark.isna().any():
        raise ValueError(f"{symbol} 缺少资金费标记价")
    df = spot.join(perp, how="outer").join(f, how="outer").sort_index().rename_axis("t")
    df["settled_ms"] = df.settled_ms.astype("Int64")
    table = pa.Table.from_pandas(df)
    table = table.replace_schema_metadata(
        {**table.schema.metadata, b"archives": json.dumps(files).encode()}
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=out.parent, delete=False, suffix=".tmp") as tmp:
        name = Path(tmp.name)
    try:
        pq.write_table(table, name, compression="zstd")
        name.replace(out)
    finally:
        name.unlink(missing_ok=True)
    return out


def fetch(root, assets, start, end):
    jobs = [(root, s, m) for s in symbols(assets) for m in months(start, end)]
    with ThreadPoolExecutor(6) as pool:
        for path in pool.map(lambda args: prepare_month(*args), jobs):
            print(path, flush=True)


def load(root, symbol, start, end):
    a, b = period(start, end)
    files = [cache_file(root, symbol, m) for m in months(a, b)]
    parts = []
    sources = {}
    for f in files:
        if not f.is_file():
            raise ValueError(f"缺少 {f}，请按该区间运行 fetch")
        parts.append(pd.read_parquet(f))
        sources[str(f.relative_to(root))] = sha256(f.read_bytes()).hexdigest()
    expected = pd.RangeIndex(int(a.timestamp()), int(b.timestamp()), STEP, name="t")
    full = pd.concat(parts)
    if not full.index.is_unique:
        raise ValueError(f"{symbol} 缓存时间戳重复")
    frame = full.reindex(expected)
    missing = (
        frame[[f"{leg}_{k}" for leg in ("spot", "perp") for k in FIELDS]]
        .isna()
        .any(axis=1)
    )
    if missing.any():
        when = pd.to_datetime(frame.index[missing][0], unit="s", utc=True)
        raise ValueError(
            f"{symbol} 有 {missing.sum()} 根行情不完整，首处 {when}。请核查数据或缩短区间。"
        )
    return frame, sources
