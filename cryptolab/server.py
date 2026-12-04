"""Read-only loopback API for paged replay of a completed run."""

import json
import sqlite3
import webbrowser
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .data import STEP

WEB = Path(__file__).with_name("web")


def candles(db, s, start, end, leg):
    prefix = {"spot": "s", "perp": "p"}[leg]
    span = max(1, (end - start) // STEP)
    factor = next(
        (n for n in (1, 3, 6, 12, 24, 48, 96, 288, 576, 2016) if span / n <= 550), 2016
    )
    width = STEP * factor
    bars = []
    for t, o, h, l, c, v in db.execute(
        f"SELECT t,{prefix}o,{prefix}h,{prefix}l,{prefix}c,{prefix}v FROM bars WHERE symbol=? AND t>=? AND t<? ORDER BY t",
        (s, start, end),
    ):
        bucket = start + (t - start) // width * width
        if bars and bars[-1]["time"] == bucket:
            bar = bars[-1]
            bar.update(
                high=max(bar["high"], h),
                low=min(bar["low"], l),
                close=c,
                volume=bar["volume"] + v,
            )
        else:
            bars.append(dict(time=bucket, open=o, high=h, low=l, close=c, volume=v))
    grouped = {}
    for t, kind, side in db.execute(
        """SELECT e.bar,e.kind,tr.side FROM events e LEFT JOIN trades tr ON tr.id=e.trade_id
        WHERE e.symbol=? AND e.bar>=? AND e.bar<? AND e.kind IN ('start','signal','open','close') ORDER BY e.bar,e.id""",
        (s, start, end),
    ):
        bucket = start + (t - start) // width * width
        buy = (
            None
            if kind in ("signal", "start")
            else (
                side * (1 if kind == "open" else -1) * (1 if leg == "spot" else -1) > 0
            )
        )
        marker = grouped.setdefault(
            (bucket, kind, buy), dict(time=bucket, kind=kind, buy=buy, count=0, exact=t)
        )
        marker["count"] += 1
    return dict(bars=bars, markers=list(grouped.values()), step=width)


def decode_events(cursor):
    return [dict(dict(row), detail=json.loads(row["detail"])) for row in cursor]


def query(db, path, q, summary):
    if path == "/api/summary":
        return summary
    s = q.get("symbol", summary["config"]["symbols"][0])
    if s not in summary["assets"]:
        raise ValueError("未知币对")
    lo, hi = summary["start"], summary["end"]

    def clock(key):
        return int(q[key]) // STEP * STEP

    if path == "/api/window":
        a = max(lo, clock("from"))
        b = min(hi, clock("to"))
        if a >= b:
            raise ValueError("无效时间窗口")
        return candles(db, s, a, b, q.get("leg", "spot"))
    if path == "/api/bar":
        t = clock("t")
        row = db.execute("SELECT * FROM bars WHERE symbol=? AND t=?", (s, t)).fetchone()
        if row is None:
            raise ValueError("该时刻在样本范围外")
        bar = dict(row)
        bar["indicators"] = json.loads(bar["indicators"])
        events = decode_events(
            db.execute(
                "SELECT * FROM events WHERE symbol=? AND bar=? ORDER BY ms,id", (s, t)
            )
        )
        related = db.execute(
            "SELECT id FROM trades WHERE symbol=? AND (entry_signal=? OR exit_signal=?)",
            (s, t, t),
        ).fetchall()
        ids = list(
            dict.fromkeys(
                [e["trade_id"] for e in events if e["trade_id"]]
                + [r[0] for r in related]
                + ([bar["trade_id"]] if bar["trade_id"] else [])
            )
        )
        return dict(bar=bar, events=events, trades=ids)
    if path == "/api/trade":
        key = int(q["id"])
        row = db.execute(
            "SELECT * FROM trades WHERE symbol=? AND id=?", (s, key)
        ).fetchone()
        if row is None:
            raise ValueError("找不到交易")
        events = decode_events(
            db.execute(
                "SELECT * FROM events WHERE trade_id=? AND kind IN ('open','close','funding') ORDER BY ms,id",
                (key,),
            )
        )
        return dict(trade=dict(row), events=events)
    if path == "/api/trades":
        page = max(0, int(q.get("page", 0)))
        size = 12
        rows = db.execute(
            "SELECT * FROM trades WHERE symbol=? ORDER BY entry,id LIMIT ? OFFSET ?",
            (s, size, page * size),
        )
        return dict(
            trades=[dict(r) for r in rows],
            total=summary["assets"][s]["trades"],
            size=size,
            page=page,
        )
    raise ValueError("未知接口")


def server(directory, port):
    root = Path(directory).resolve()
    summary = json.loads((root / "summary.json").read_text())
    uri = (root / "audit.sqlite").as_uri() + "?mode=ro&immutable=1"

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=str(WEB), **kw)

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path.startswith("/api/"):
                status = 200
                try:
                    with closing(sqlite3.connect(uri, uri=True)) as db:
                        db.row_factory = sqlite3.Row
                        payload = query(
                            db,
                            url.path,
                            {k: v[0] for k, v in parse_qs(url.query).items()},
                            summary,
                        )
                except (ValueError, KeyError, OverflowError) as exc:
                    status, payload = 400, dict(error=str(exc))
                data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
            elif url.path.removeprefix("/export/") in {
                "report.html",
                "report.md",
                "summary.json",
                "trades.csv",
                "equity.csv",
                "manifest.json",
            } and url.path.startswith("/export/"):
                name = Path(url.path).name
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header(
                    "Content-Disposition", f'attachment; filename="{name}"'
                )
                self.send_header("Content-Length", str((root / name).stat().st_size))
                self.end_headers()
                with (root / name).open("rb") as stream:
                    self.copyfile(stream, self.wfile)
                return
            else:
                return super().do_GET()
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root, port, open_browser):
    with server(root, port) as http:
        url = f"http://127.0.0.1:{http.server_port}"
        print("回测回放 " + url + "  ·  Ctrl+C 退出", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
