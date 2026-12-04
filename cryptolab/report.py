"""Summarize portfolio equity on a common clock and export inspectable artifacts."""

import base64
import json

import mistune
import numpy as np
import pandas as pd

from .data import STEP


def metrics(nav, initial, trades):
    nav = pd.concat(
        [pd.Series([initial]), nav.reset_index(drop=True)], ignore_index=True
    )
    ret = nav.pct_change().iloc[1:]
    annual = 365 * 86400 / STEP
    vol = float(ret.std(ddof=0) * np.sqrt(annual))
    peak = nav.cummax()
    return dict(
        initial=float(initial),
        final=float(nav.iloc[-1]),
        net=float(nav.iloc[-1] - initial),
        total_pct=100 * float(nav.iloc[-1] / initial - 1),
        annual_pct=100 * float(ret.mean() * annual),
        vol_pct=100 * vol,
        sharpe=float(ret.mean() * annual / vol) if vol else None,
        drawdown_pct=100 * float((nav / peak - 1).min()),
        trades=len(trades),
        win_pct=100 * float((trades.net > 0).mean()) if len(trades) else None,
        **{
            k: float(trades[k].sum())
            for k in ["price", "funding", "fees", "slippage", "borrow"]
        },
    )


def draw_equity(nav, initial, path):
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
    from matplotlib.figure import Figure

    fig = Figure(figsize=(9, 3.9), layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    first = nav.index[0] - pd.Timedelta(seconds=STEP)
    curve = pd.concat([pd.Series([initial], index=[first]), nav])
    # Preserve intraday troughs when downsampling long runs for print.
    drawdown = 100 * (curve / curve.cummax() - 1)
    if len(curve) > 5000:
        drawdown = drawdown.resample("D").min()
        curve = curve.resample("D").last()
    top.plot(curve.index, curve / initial, color="#087966", linewidth=1.6)
    bottom.fill_between(drawdown.index, drawdown, 0, color="#c67550", alpha=0.7)
    top.set_ylabel("Portfolio NAV")
    bottom.set_ylabel("Drawdown (%)")
    for ax in (top, bottom):
        ax.grid(axis="y", alpha=0.2)
        ax.spines[["top", "right"]].set_visible(False)
    locator = AutoDateLocator(minticks=3, maxticks=8)
    bottom.xaxis.set_major_locator(locator)
    bottom.xaxis.set_major_formatter(ConciseDateFormatter(locator))
    fig.savefig(path, dpi=140)


def export(db, out, cfg, manifest, destination):
    trades = pd.read_sql_query("SELECT * FROM trades ORDER BY entry,id", db)
    trades.to_csv(out / "trades.csv", index=False)
    nav = pd.read_sql_query(
        "SELECT t,symbol,equity FROM bars ORDER BY t,symbol", db
    ).pivot(index="t", columns="symbol", values="equity")
    nav.index = pd.to_datetime(nav.index + STEP, unit="s", utc=True)
    nav.index.name = "close_utc"
    if nav.isna().any().any():
        raise ValueError("组合存在未估值币对")
    total = nav.sum(axis=1)
    cap = cfg["capital"]
    result = metrics(total, cap, trades)
    assets = {
        s: metrics(nav[s], cap / len(nav.columns), trades[trades.symbol == s])
        for s in cfg["symbols"]
    }
    nav["portfolio"] = total
    nav["drawdown_pct"] = 100 * (total / total.cummax().clip(lower=cap) - 1)
    nav.to_csv(out / "equity.csv")
    draw_equity(total, cap, out / "equity.png")
    monthly = []
    previous = cap
    for month, group in total.groupby(
        (total.index - pd.Timedelta(seconds=1)).strftime("%Y-%m")
    ):
        final = float(group.iloc[-1])
        monthly.append(
            dict(
                month=month,
                net=final - previous,
                return_pct=100 * (final / previous - 1),
            )
        )
        previous = final
    if not np.isclose(
        trades.net.sum(), result["net"], rtol=1e-9, atol=max(cap * 1e-10, 1e-8)
    ):
        raise ValueError("逐笔盈亏与组合期末权益不一致")
    summary = dict(
        portfolio=result,
        assets=assets,
        monthly=monthly,
        config=cfg,
        bars=len(nav) * len(assets),
        start=int(nav.index[0].timestamp()) - STEP,
        end=int(nav.index[-1].timestamp()),
    )
    for name, data in [("summary.json", summary), ("manifest.json", manifest)]:
        (out / name).write_text(
            json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
        )

    def fmt(x):
        return "—" if x is None else f"{x:,.2f}"

    lines = [
        "# 期现套利回测报告",
        "",
        f"{cfg['start']} 至 {cfg['end']}（UTC，结束时刻不含在内）。策略文件 `{cfg['strategy']}`，共 {summary['bars']:,} 根配对行情。",
        "",
        "| 账户 | 初始权益 | 期末权益 | 净收益率 % | 年化收益 % | 年化波动 % | 夏普 | 最大回撤 % | 笔数 | 胜率 % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, stats in [("组合", result), *assets.items()]:
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join(
                fmt(stats[k]) if k != "trades" else str(stats[k])
                for k in (
                    "initial",
                    "final",
                    "total_pct",
                    "annual_pct",
                    "vol_pct",
                    "sharpe",
                    "drawdown_pct",
                    "trades",
                    "win_pct",
                )
            )
            + " |"
        )
    lines += [
        "",
        "![组合净值和回撤](equity.png)",
        "",
        "## 收益来源（USDT）",
        "",
        "| 账户 | 价差损益 | 资金费 | 佣金支出 | 价差与滑点支出 | 借币支出 | 净损益 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, stats in [("组合", result), *assets.items()]:
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join(
                fmt(stats[k])
                for k in ("price", "funding", "fees", "slippage", "borrow", "net")
            )
            + " |"
        )
    lines += [
        "",
        "## 逐笔表现",
        "",
        "| 账户 | 平均持有（分钟） | 最佳单笔 USDT | 最差单笔 USDT | 盈利笔数 | 亏损笔数 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, group in [
        ("组合", trades),
        *((s, trades[trades.symbol == s]) for s in assets),
    ]:
        values = [group.hold_minutes.mean(), group.net.max(), group.net.min()]
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join("—" if pd.isna(x) else fmt(x) for x in values)
            + f" | {(group.net > 0).sum()} | {(group.net < 0).sum()} |"
        )
    lines += [
        "",
        "## 分月表现",
        "",
        "| 月份（UTC） | 净损益 USDT | 月内收益 % |",
        "|---|---:|---:|",
    ]
    lines += [
        f"| {m['month']} | {fmt(m['net'])} | {fmt(m['return_pct'])} |" for m in monthly
    ]
    lines += [
        "",
        "## 成交假设",
        "",
        f"初始资金按币等分。每笔两腿合计名义金额为子账户权益的 {cfg['gross_fraction']:.1%}。收盘产生信号，下一根开盘两腿同时成交。期末以最后收盘价平仓。",
        f"单边现货 / 永续佣金分别为 {cfg['costs']['spot_fee_bp']} / {cfg['costs']['perp_fee_bp']} bp。每腿半点差 {cfg['costs']['half_spread_bp']} bp，额外滑点 {cfg['costs']['slippage_bp']} bp。做空现货按年率 {cfg['costs']['short_borrow_apr']:.2%} 计息。资金费按实际结算记录与结算所在 5 分钟标记开盘价核算。",
        "年化收益取全时段 5 分钟收益均值乘 105,120，年化波动取总体标准差乘其平方根。夏普按零无风险利率计算，零波动留空。回撤取 5 分钟收盘权益相对历史前高的跌幅。",
        "",
        f'逐笔开平仓理由、时间及收益见 [trades.csv](trades.csv)，权益见 [equity.csv](equity.csv)。运行 `python -m cryptolab view "{destination}" ` 可检查任一根 K 线。',
    ]
    markdown = "\n".join(lines) + "\n"
    (out / "report.md").write_text(markdown)
    content = mistune.create_markdown(escape=True, plugins=["table"])(markdown)
    image = base64.b64encode((out / "equity.png").read_bytes()).decode()
    content = content.replace(
        'src="equity.png"', f'src="data:image/png;base64,{image}"'
    )
    # Supply the linked ledgers inside the shareable HTML file, including when offline.
    for name in ("trades.csv", "equity.csv"):
        encoded = base64.b64encode((out / name).read_bytes()).decode()
        content = content.replace(
            f'href="{name}"', f'download="{name}" href="data:text/csv;base64,{encoded}"'
        )
    css = "body{max-width:1060px;margin:32px auto;padding:0 20px;color:#213c37;font:15px/1.7 system-ui,sans-serif}h1,h2{color:#155e50}table{display:block;overflow:auto;border-collapse:collapse}th,td{padding:5px 10px;text-align:right;border-bottom:1px solid #cdded8}th{background:#eaf3ed}img{max-width:100%}a{color:#096f61}"
    (out / "report.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>期现套利回测报告</title><style>'
        + css
        + "</style><main>"
        + content
        + "</main></html>"
    )
    return summary
