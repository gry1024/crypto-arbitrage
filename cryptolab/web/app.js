"use strict";
const $ = (id) => document.getElementById(id);
const STEP = 300;
const state = { symbol: "", leg: "spot", page: 0, from: 0, to: 0, selected: 0 };
let summary,
  chart,
  prices,
  volumes,
  markers,
  lastWindow,
  fetchId = 0,
  detailId = 0,
  tradeId = 0,
  pageId = 0,
  timer;
const number = (n, digits = 2) =>
  Number(n).toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const iso = (sec) => new Date(sec * 1000).toISOString().slice(0, 16);
const time = (sec) => iso(sec).replace("T", " ");
const esc = (x) =>
  String(x).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const side = (x) =>
  x === 1 ? "多现货 / 空永续" : x === -1 ? "空现货 / 多永续" : "空仓";
const names = {
  start: "启动",
  signal: "信号",
  open: "开仓",
  close: "平仓",
  funding: "资金费结算",
  expired: "样本结束，指令到期",
};
const color = (x) => (x >= 0 ? "pos" : "neg");
function fail(e) {
  $("error").textContent = e.message;
}
async function api(name, params = {}) {
  const res = await fetch(
    "/api/" +
      name +
      "?" +
      new URLSearchParams({ symbol: state.symbol, ...params }),
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
function initChart() {
  const lib = window.LightweightCharts;
  chart = lib.createChart($("chart"), {
    autoSize: true,
    layout: {
      textColor: "#52686a",
      fontSize: 11,
      background: { color: "#ffffff" },
    },
    grid: { vertLines: { color: "#f1f4f2" }, horzLines: { color: "#e9efeb" } },
    timeScale: {
      timeVisible: true,
      secondsVisible: false,
      borderColor: "#d8e4dd",
    },
    rightPriceScale: {
      borderColor: "#d8e4dd",
      scaleMargins: { top: 0.13, bottom: 0.23 },
    },
    localization: { locale: "en-GB", timeFormatter: (t) => time(t) + " UTC" },
    crosshair: { mode: 0 },
  });
  prices = chart.addSeries(lib.CandlestickSeries, {
    upColor: "#108679",
    downColor: "#bd6444",
    borderVisible: false,
    wickUpColor: "#108679",
    wickDownColor: "#bd6444",
    priceLineVisible: false,
  });
  volumes = chart.addSeries(lib.HistogramSeries, {
    priceScaleId: "volume",
    priceFormat: { type: "volume" },
    priceLineVisible: false,
    lastValueVisible: false,
  });
  chart
    .priceScale("volume")
    .applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
  markers = lib.createSeriesMarkers(prices, []);
  chart.subscribeClick((p) => {
    if (!p.time) return;
    const m = lastWindow?.markers.find(
      (x) =>
        x.time === p.time &&
        p.hoveredObjectId === x.time + "-" + x.kind + "-" + x.buy,
    );
    const t = m ? m.exact : Number(p.time);
    if (lastWindow.step > STEP)
      windowAround(t, Math.max(6 * 3600, (state.to - state.from) / 10));
    selectBar(t).catch(fail);
  });
  // Native chart gestures operate on the loaded slice. Fetch adjacent history
  // or finer candles only once the user finishes the gesture.
  function refreshViewport() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const range = chart.timeScale().getVisibleLogicalRange();
      if (!lastWindow || !range) return;
      const { bars, step } = lastWindow,
        origin = bars[0].time;
      const from = origin + Math.floor(range.from) * step,
        to = origin + (Math.ceil(range.to) + 1) * step;
      const width = state.to - state.from,
        margin = width * 0.09;
      const outside =
        (from < state.from - margin && state.from > summary.start) ||
        (to > state.to + margin && state.to < summary.end);
      if (outside || (step > STEP && to - from < width * 0.7))
        showRange(from, to).catch(fail);
    }, 220);
  }
  $("chart").addEventListener("wheel", refreshViewport, { passive: true });
  $("chart").addEventListener("pointerup", refreshViewport);
}
function windowAround(t, width) {
  return showRange(t - width / 2, t + width / 2).catch(fail);
}
async function showRange(from, to) {
  const lo = summary.start,
    hi = summary.end;
  const width = Math.min(
    hi - lo,
    Math.max(STEP * 4, Math.ceil((to - from) / STEP) * STEP),
  );
  from = Math.max(lo, Math.min(hi - width, Math.floor(from / STEP) * STEP));
  to = from + width;
  state.from = from;
  state.to = to;
  const id = ++fetchId;
  const data = await api("window", { from, to, leg: state.leg });
  if (id !== fetchId) return;
  lastWindow = data;
  const precision =
    data.bars[0].close < 10 ? 5 : data.bars[0].close < 100 ? 3 : 2;
  prices.applyOptions({
    priceFormat: { type: "price", precision, minMove: 10 ** -precision },
  });
  prices.setData(data.bars);
  volumes.setData(
    data.bars.map((b) => ({
      time: b.time,
      value: b.volume,
      color: b.close >= b.open ? "#c4e2d9" : "#ecd5ca",
    })),
  );
  markers.setMarkers(
    data.markers.map((m) => ({
      time: m.time,
      id: m.time + "-" + m.kind + "-" + m.buy,
      position: m.buy ? "belowBar" : "aboveBar",
      color:
        m.kind === "start"
          ? "#486581"
          : m.kind === "signal"
            ? "#795aa3"
            : m.buy
              ? "#147461"
              : "#a24f30",
      shape:
        m.kind === "start"
          ? "square"
          : m.kind === "signal"
            ? "circle"
            : m.buy
              ? "arrowUp"
              : "arrowDown",
      text:
        data.markers.length > 55
          ? ""
          : (m.buy === null
              ? names[m.kind]
              : (m.buy ? "买" : "卖") + (m.kind === "open" ? "开" : "平")) +
            (m.count > 1 ? " ×" + m.count : ""),
    })),
  );
  chart.timeScale().fitContent();
  $("chart-title").textContent =
    state.symbol + " · " + (state.leg === "spot" ? "现货" : "永续");
  $("interval").textContent =
    data.step / 60 + " 分钟" + (data.step > STEP ? " · 点选下钻" : "");
  document.querySelectorAll("#ranges button").forEach((b) => {
    const days = Number(b.dataset.days);
    b.classList.toggle(
      "active",
      days === 0
        ? width === hi - lo
        : width === days * 86400 && width !== hi - lo,
    );
  });
  $("back").disabled = from <= lo;
  $("forward").disabled = to >= hi;
}
function pairs(obj) {
  return (
    "<dl>" +
    Object.entries(obj)
      .map(([k, v]) => "<dt>" + esc(k) + "</dt><dd>" + esc(v) + "</dd>")
      .join("") +
    "</dl>"
  );
}
function legs(event) {
  return event.detail.legs
    .map(
      (x) =>
        (x.leg === "spot" ? "现货" : "永续") +
        (x.side === "buy" ? "买" : "卖") +
        " " +
        number(x.quantity, 5) +
        " @ " +
        number(x.price, 4) +
        " · 佣金 " +
        number(x.fee, 4),
    )
    .join("<br>");
}
async function selectBar(t) {
  const id = ++detailId;
  t = Math.max(
    summary.start,
    Math.min(summary.end - STEP, Math.floor(t / STEP) * STEP),
  );
  state.selected = t;
  $("jump").value = iso(t);
  const result = await api("bar", { t });
  if (id !== detailId) return;
  const b = result.bar;
  const events = result.events
    .map(
      (e) =>
        "<p><b>" +
        names[e.kind] +
        "</b> · " +
        new Date(e.ms).toISOString().slice(11, 23) +
        "<br>" +
        (e.detail.legs
          ? legs(e)
          : e.kind === "funding"
            ? "费率 " +
              number(e.detail.rate * 100, 5) +
              "% · " +
              number(e.detail.amount, 4) +
              " USDT"
            : esc(e.detail.reason)) +
        "</p>",
    )
    .join("");
  $("inspect").innerHTML =
    '<div class="time">' +
    time(t) +
    " → " +
    iso(t + STEP).slice(11) +
    " UTC</div>" +
    '<span class="tag">持仓 ' +
    side(b.position) +
    '</span><span class="tag">目标 ' +
    side(b.target) +
    '</span><p class="reason">' +
    esc(b.reason) +
    "</p>" +
    pairs({
      现货收盘: number(b.sc, 4),
      永续收盘: number(b.pc, 4),
      子账户收盘权益: number(b.equity),
      ...b.indicators,
    }) +
    '<div class="events">' +
    (events || '<p class="muted">本根 K 线无成交或资金费结算</p>') +
    "</div>" +
    result.trades
      .map(
        (i) => '<button data-trade="' + i + '">查看交易 #' + i + " ↘</button>",
      )
      .join("");
}
async function selectTrade(id, scroll = true) {
  const rev = ++tradeId;
  const result = await api("trade", { id });
  if (rev !== tradeId) return;
  const tr = result.trade;
  $("trade-panel").hidden = false;
  $("trade-title").textContent =
    "交易 #" + tr.id + " · " + tr.symbol + " · " + side(tr.side);
  const rows = result.events
    .map(
      (e) =>
        "<tr><td>" +
        time(e.ms / 1000) +
        "</td><td>" +
        names[e.kind] +
        "</td><td>" +
        (e.detail.legs
          ? legs(e)
          : number(e.detail.amount, 4) +
            " USDT · " +
            number(e.detail.rate * 100, 5) +
            "%") +
        "</td></tr>",
    )
    .join("");
  const trace = (bar, label) =>
    bar == null
      ? ""
      : '<button data-bar="' + bar + '">' + label + " ↗</button>";
  $("trade-detail").innerHTML =
    "<p><b>开仓</b>　" +
    esc(tr.entry_reason) +
    " " +
    trace(tr.entry_signal, "定位信号") +
    "</p><p><b>平仓</b>　" +
    esc(tr.exit_reason) +
    " " +
    trace(tr.exit_signal, "定位信号") +
    "</p>" +
    pairs({
      价差损益: number(tr.price, 4),
      资金费: number(tr.funding, 4),
      佣金支出: number(tr.fees, 4),
      价差与滑点支出: number(tr.slippage, 4),
      借币支出: number(tr.borrow, 4),
      "净损益 USDT": number(tr.net, 4),
      占开仓前子账户权益: number(tr.return_pct, 4) + "%",
    }) +
    '<div class="scroll"><table><thead><tr><th>UTC</th><th>事件</th><th>执行明细</th></tr></thead><tbody>' +
    rows +
    "</tbody></table></div>";
  if (scroll)
    $("trade-panel").scrollIntoView({ behavior: "smooth", block: "start" });
}
async function listTrades() {
  const id = ++pageId;
  const data = await api("trades", { page: state.page });
  if (id !== pageId) return;
  $("count").textContent = state.symbol + " · " + data.total + " 笔";
  $("trades").innerHTML =
    data.trades
      .map(
        (t) =>
          "<tr><td>#" +
          t.id +
          "</td><td>" +
          (t.side === 1 ? "买入" : "卖空") +
          "</td><td>" +
          time(t.entry / 1000) +
          "</td><td>" +
          number(t.hold_minutes, 0) +
          " 分钟</td><td>" +
          number(t.funding) +
          "</td><td>" +
          number(t.fees) +
          '</td><td class="' +
          color(t.net) +
          '">' +
          number(t.net) +
          '</td><td><button data-trade="' +
          t.id +
          '">复盘 ↗</button></td></tr>',
      )
      .join("") ||
    '<tr><td colspan="8" class="empty">这段样本没有已平仓交易，可点选 K 线查看每次决策。</td></tr>';
  $("prev").disabled = !state.page;
  $("next").disabled = (state.page + 1) * data.size >= data.total;
  $("page").textContent = data.total
    ? state.page + 1 + " / " + Math.ceil(data.total / data.size)
    : "0 / 0";
  return data.trades[0];
}
async function changeSymbol() {
  state.symbol = $("symbol").value;
  state.page = 0;
  tradeId++;
  $("trade-panel").hidden = true;
  await Promise.all([
    listTrades(),
    showRange(state.from, state.to),
    selectBar(state.selected),
  ]);
}
async function start() {
  summary = await api("summary");
  const config = summary.config,
    stats = summary.portfolio;
  $("period").textContent =
    config.symbols.length +
    " 个币对　·　" +
    time(summary.start) +
    " — " +
    time(summary.end) +
    " UTC";
  $("plugin").textContent = config.strategy.split("/").pop();
  const values = [
    ["组合期末权益 · USDT", number(stats.final), ""],
    ["累计净收益率", number(stats.total_pct, 3) + "%", color(stats.net)],
    ["最大回撤", number(stats.drawdown_pct, 3) + "%", ""],
    ["夏普比率", stats.sharpe == null ? "—" : number(stats.sharpe), ""],
    ["已完成交易", number(stats.trades, 0), ""],
  ];
  $("metrics").innerHTML = values
    .map(
      ([l, v, c]) =>
        '<div class="metric"><small>' +
        l +
        '</small><strong class="' +
        c +
        '">' +
        v +
        "</strong></div>",
    )
    .join("");
  $("symbol").innerHTML = config.symbols
    .map((s) => "<option>" + esc(s) + "</option>")
    .join("");
  state.symbol = config.symbols[0];
  $("jump").min = iso(summary.start);
  $("jump").max = iso(summary.end - STEP);
  initChart();
  const first = await listTrades();
  state.selected = first?.entry_signal ?? summary.start;
  await Promise.all([
    showRange(summary.start, Math.min(summary.end, summary.start + 86400)),
    selectBar(state.selected),
  ]);
  $("symbol").onchange = () => changeSymbol().catch(fail);
  $("leg").onchange = () => {
    state.leg = $("leg").value;
    showRange(state.from, state.to).catch(fail);
  };
  $("ranges").onclick = (e) => {
    if (!e.target.dataset.days) return;
    const days = Number(e.target.dataset.days);
    if (days) windowAround(state.selected, days * 86400);
    else showRange(summary.start, summary.end).catch(fail);
  };
  for (const [id, sign] of [
    ["back", -1],
    ["forward", 1],
  ])
    $(id).onclick = () => {
      const delta = sign * (state.to - state.from);
      showRange(state.from + delta, state.to + delta)
        .then(() => selectBar(state.from))
        .catch(fail);
    };
  $("go").onclick = () => {
    if (!$("jump").reportValidity() || !$("jump").value) return;
    const t = Date.parse($("jump").value + "Z") / 1000;
    windowAround(t, 6 * 3600);
    selectBar(t).catch(fail);
  };
  for (const [id, sign] of [
    ["prev", -1],
    ["next", 1],
  ])
    $(id).onclick = () => {
      state.page += sign;
      listTrades().catch(fail);
    };
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.dataset.trade) selectTrade(Number(btn.dataset.trade)).catch(fail);
    if (btn.dataset.bar) {
      const t = Number(btn.dataset.bar);
      windowAround(t, 6 * 3600);
      selectBar(t).catch(fail);
      $("chart").scrollIntoView({ behavior: "smooth", block: "center" });
    }
  });
  $("hide-trade").onclick = () => {
    $("trade-panel").hidden = true;
  };
}
start().catch(fail);
