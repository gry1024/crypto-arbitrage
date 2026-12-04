import hashlib
import json
import math
import platform
import runpy
import shutil
import sqlite3
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import pyarrow

from .data import fetch, load, period, symbols
from .engine import SCHEMA, Costs, replay
from .events import EventEngine, journal
from .report import export


def run(config, destination, *, on_event=None, prepare=False):
    config = Path(config).resolve()
    cfg = json.loads(config.read_text())
    required = {
        "symbols",
        "start",
        "end",
        "data",
        "strategy",
        "parameters",
        "capital",
        "gross_fraction",
        "costs",
    }
    if set(cfg) != required:
        raise ValueError(f"配置字段不符，需 {sorted(required)}")
    assets = symbols(cfg["symbols"])
    period(cfg["start"], cfg["end"])
    if (
        not math.isfinite(cfg["capital"])
        or cfg["capital"] <= 0
        or not 0 < cfg["gross_fraction"] <= 1
    ):
        raise ValueError("capital 必须为正，gross_fraction 在 (0,1] 内")
    costs = Costs(**cfg["costs"])
    plugin = config.parent / cfg["strategy"]
    strategy_class = runpy.run_path(str(plugin))["Strategy"]
    out = Path(destination)
    if out.exists():
        raise FileExistsError(f"结果目录已存在，请选新目录：{out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if prepare:
        fetch(config.parent / cfg["data"], assets, cfg["start"], cfg["end"])
    with TemporaryDirectory(dir=out.parent, prefix=".backtest-") as stage:
        tmp = Path(stage) / "result"
        tmp.mkdir()
        manifest = dict(
            config=cfg,
            input_sha256={},
            engine_sha256={
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(Path(__file__).parent.glob("*.py"))
            },
            strategy_sha256=hashlib.sha256(plugin.read_bytes()).hexdigest(),
            python=platform.python_version(),
            numpy=np.__version__,
            pandas=pd.__version__,
            pyarrow=pyarrow.__version__,
        )
        shutil.copyfile(plugin, tmp / "strategy.py")
        db = sqlite3.connect(tmp / "audit.sqlite")
        try:
            db.executescript(SCHEMA)
            events = EventEngine()
            events.subscribe("*", partial(journal, db))
            if on_event is not None:
                events.subscribe("*", on_event)
            frames = {}
            strategies = {}
            for s in assets:
                frame, hashes = load(
                    config.parent / cfg["data"], s, cfg["start"], cfg["end"]
                )
                manifest["input_sha256"].update(hashes)
                frames[s] = frame
                strategies[s] = strategy_class(**cfg["parameters"])
            replay(
                db,
                frames,
                strategies,
                cfg["capital"],
                cfg["gross_fraction"],
                costs,
                events,
            )
            db.commit()
            summary = export(db, tmp, cfg, manifest, out)
        finally:
            db.close()
        tmp.rename(out)
    return summary
