"""Run from the repository root: python -m cryptolab --help."""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from .data import fetch
from .runner import run
from .server import serve


def main():
    p = argparse.ArgumentParser(description="币安期现回测与交易回放")
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="下载并校验币安月度归档")
    f.add_argument(
        "--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
    )
    f.add_argument("--start", required=True)
    f.add_argument("--end", required=True)
    f.add_argument("--data", default=".cache/binance")
    r = sub.add_parser("run", help="按 JSON 配置完成回测并导出报告")
    r.add_argument("config", type=Path)
    r.add_argument("--out", type=Path)
    r.add_argument("--fetch", action="store_true", help="按配置补齐币安月度缓存后回测")
    for name in ("demo", "view"):
        v = sub.add_parser(
            name, help="运行离线回放示例" if name == "demo" else "查看已有回测"
        )
        if name == "view":
            v.add_argument("directory", type=Path)
        v.add_argument("--port", type=int, default=8765)
        v.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    if args.command == "fetch":
        return fetch(args.data, args.symbols, args.start, args.end)
    if args.command == "view":
        return serve(args.directory, args.port, not args.no_browser)
    cfg = Path("configs/demo.json") if args.command == "demo" else args.config
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = getattr(args, "out", None) or Path("runs") / (cfg.stem + "-" + stamp)
    result = run(cfg, out, prepare=getattr(args, "fetch", False))
    print(
        f"{out}  ·  {result['bars']:,} 根配对行情  ·  {result['portfolio']['trades']} 笔交易",
        flush=True,
    )
    print(f"报告 {out / 'report.html'}", flush=True)
    if args.command == "demo":
        serve(out, args.port, not args.no_browser)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        sys.exit(str(error))
