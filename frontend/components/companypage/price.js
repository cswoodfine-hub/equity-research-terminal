// The Price tab: the chart and nothing else. It opens as daily candles with volume; every
// other layer is one click away and off until asked for. Scroll zooms about the pointer, a
// drag pans, a double-click puts the range back. Drawings are kept as a time and a price,
// so they hold their place at every time frame, and go to Python to be saved.
import * as C from "./core.js";
import {EVENTS, eventWords, lane} from "./events.js";
import {$, $$, closeDrawer, drawer, rem, say, seg} from "./frame.js";

const {esc, num, pct, price, dayWords} = C;
const UP = "#4FB58B", DOWN = "#DB5C43", OURS = "#F2C14E", STREET = "#B9C5C6";
const PENS = ["#7CC4F5", "#F1F6F3", "#62B08F", "#EC8A72", "#C79BE6"];
const LAYERS = [["vol", "Volume", "#7E9098"], ["events", "Events", "#62B08F"], ["fair", "Our fair value", OURS],
                ["ours", "Novatalis target", ""], ["street", "Analysts\u2019 target", STREET], ["sector", "Sector", "#7FA6C9"]];
const icon = (d) => `<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const TOOLS = [
  ["move", "Move around the chart", '<path d="M5 3l10 7-4.6 1L8 15.5z"/>'],
  ["line", "Trend line", '<path d="M5 15L15 5"/><circle cx="4" cy="16" r="1.6"/><circle cx="16" cy="4" r="1.6"/>'],
  ["level", "Price level", '<path d="M2.5 10h5M12.5 10h5"/><circle cx="10" cy="10" r="2"/>'],
  ["zone", "Zone", '<rect x="3.5" y="5" width="13" height="10" rx="1"/>'],
  ["pen", "Draw freehand", '<path d="M3 17l1-4L13.5 3.5l3 3L7 16z"/>'],
  ["note", "Note", '<path d="M4 5.5V4h12v1.5M10 4v12M7.5 16h5"/>'],
  ["measure", "Measure a move", '<path d="M4 16V4M2 6l2-2 2 2M4 16h12M14 14l2 2-2 2M8 12l3-4 2 2 3-5"/>'],
];
const UNDO = icon('<path d="M7 4L3.5 7.5 7 11M4 7.5h7.5a4.5 4.5 0 010 9H8"/>');
const BIN = icon('<path d="M3.5 5.5h13M8 5.5V3.5h4v2M5.5 5.5l.8 11h7.4l.8-11"/>');

let A = null;                       // what Python sent
const st = {kind: "candle", asked: "day", frame: "day", range: "1Y", on: {vol: true}, tool: "move", pen: PENS[0]};
const view = {n: 0, off: 0, moved: false};   // bars on screen, bars hidden at the right, moved by hand
let base = {day: [], hour: [], five: []}, made = {};
let drawings = null, undo = [], picked = -1, drag = null, waiting = null, saveTimer = 0;
let plot = null, G = null, key = null;       // the element, the drawn geometry, the bar the keys are on

const S = (k = st.frame) => made[k] || (made[k] = C.barsFor(k, base));
const record = () => A.fair || [];
const last = () => base.day[base.day.length - 1];

/* ---- data ---- */
export function render(args) {
  const first = !A || A.ticker !== args.ticker;
  A = args;
  base = {day: C.withSector(C.toBars(A.daily), A.sector || []), hour: C.toBars(A.hour), five: C.toBars(A.five)};
  const following = view.off < 0.5, held = first ? 0 : S().length;
  made = {};
  if (first) {
    drawings = C.readDrawings(A.drawings);
    page();
    if (base.day.length) head();
    if (base.day.length) setRange(C.rangesHeld(base.day).includes("1Y") ? "1Y" : "3M");
  } else if (!following && held) view.off += S().length - held;    // a new bar does not slide the view
  if (waiting && ready(waiting.frame)) { const go = waiting; waiting = null; go.then(); }
  if (A.saveProblem) flash(A.saveProblem);
}

const ready = (frame) => !C.isIntraday(frame) || S(frame).length > 0;
/* Minute and hour bars are three quarters of the page's weight and most visits never ask
   for them, so they are sent the first time a view needs them. */
function need(frame, then) {
  if (ready(frame)) return then();
  if (A.intraday) return flash(`No ${C.frameName(frame).toLowerCase()} bars on file for ${A.ticker}.`);
  waiting = {frame, then};
  say({want: "intraday"});
  controls();
}

/* ---- the window on the bars ---- */
const box = () => {
  const W = plot.clientWidth, r = rem(), small = W < 480, left = small ? 6 : 3.6 * r;
  const edge = (small ? 5.9 : 6.2) * r;
  const right = targets().length ? (small ? 8 : 15) * r : edge;
  return {W, r, small, left, edge, right, wide: Math.max(60, W - right - left)};
};
const targets = () => ["ours", "street"].filter((k) => st.on[k] && A.targets?.[k]);
function clamp() {
  const n = S().length, g = box();
  view.n = Math.max(Math.min(8, n), Math.min(n, view.n));
  const pb = g.wide / view.n;
  view.off = Math.max(0, Math.min(Math.max(0, n - (g.W - g.edge - g.left) / pb + (g.right - g.edge) / pb), view.off));
  return pb;
}
const between = () => { const s = S(), b = s.length - 1 - view.off; return [C.timeAt(s, b - view.n + 1), C.timeAt(s, b)]; };
function showBetween([from, to]) {
  const s = S(), n = s.length, b = Math.min(n - 1, C.indexAt(s, to));
  view.n = b - C.indexAt(s, from) + 1;
  view.off = n - 1 - b;
  clamp();
}
function setRange(range) {
  need(C.RANGES[range].frame, () => {
    st.range = range;
    st.asked = st.frame = C.RANGES[range].frame;
    view.n = C.barsInRange(S(), range);
    view.off = 0;
    view.moved = false;
    draw(true);
  });
}
function setFrame(frame) {
  need(frame, () => {
    const following = view.off < 0.5, [from, to] = between(), g = box(), s = S(frame);
    st.asked = st.frame = frame;
    let b = C.indexAt(s, to);
    if (to < s[0].t) b = s.length - 1;
    b = Math.min(b, s.length - 1);
    let n = b - C.indexAt(s, from) + 1;
    const most = g.wide / (g.small ? 4 : 6), least = frame === "month" ? 12 : 30;
    if (n > most || to < s[0].t) n = Math.min(most, s.length);
    if (n < least) n = frame === "month" ? 36 : 60;
    view.n = n;
    view.off = following ? 0 : s.length - 1 - b;
    view.moved = true;
    draw(true);
  });
}
/* Zoomed out past where its bars can be told apart, or past where they begin, a view goes
   on in the next longer time frame, and comes back to the one asked for on the way in. */
const THIN = 2.1;
function coarsen() {
  const span = between();
  let i = C.FRAME_KEYS.indexOf(st.asked);
  for (; i < C.FRAME_KEYS.length - 1; i += 1) {
    const s = S(C.FRAME_KEYS[i]);
    if (!s.length) continue;
    const n = C.indexAt(s, span[1]) - C.indexAt(s, span[0]) + 1;
    if (box().wide / n >= THIN && (i > 4 || span[0] >= s[0].t - 2880)) break;
  }
  if (C.FRAME_KEYS[i] === st.frame) return;
  const following = view.off < 0.5;
  st.frame = C.FRAME_KEYS[i];
  showBetween(span);
  if (following) view.off = 0;
}
function zoom(factor, x) {
  const g = box(), s = S(), pb = g.wide / view.n;
  const behind = (g.W - g.right + view.off * pb - x) / pb;          // bars from the pointer to the newest
  const n = Math.max(8, view.n * factor), p2 = g.wide / n;
  view.n = n;
  view.off = (x - (g.W - g.right) + behind * p2) / p2;
  view.moved = true;
  if (n >= s.length && factor > 1 && st.frame !== "month") {
    const span = between(), next = C.FRAME_KEYS[C.FRAME_KEYS.indexOf(st.frame) + 1], s2 = S(next);
    if (span[0] < s[0].t && s2.length && s2[0].t < s[0].t - 2880) { st.frame = next; showBetween(span); return; }
  }
  clamp();
  coarsen();
}

/* ---- the page around the chart ---- */
function page() {
  $("#page").className = "price";
  $("#page").innerHTML = `<section class="p chart"><header class="ptop"></header><div class="bar1"></div>
    <p class="flash" role="status" hidden></p>
    <div class="pw"><div class="rail" role="toolbar" aria-label="Drawing tools" aria-orientation="vertical"></div><div class="plot" tabindex="0"></div></div></section>`;
  plot = $(".plot");
  listen();
}
function head() {
  const d = base.day, now = last(), was = d[d.length - 2], year = d.slice(-C.barsInRange(d, "1Y"));
  const move = was ? now.c / was.c - 1 : null;
  const cells = [[price(now.o), "Open"], [price(Math.max(...year.map((b) => b.h))), "One-year high"], [price(Math.min(...year.map((b) => b.l))), "One-year low"]];
  for (const [k, n] of [["street", "Analysts\u2019 target"], ["ours", "Novatalis target"]]) {
    const t = A.targets?.[k];
    if (t) cells.push([price(t.value), n + (t.tier ? `, ${t.tier}` : ""), t.tip]);
  }
  $(".ptop").innerHTML = `<span class="px">${price(now.c)}</span><p class="say">${move == null ? "" : `<b class="${Math.abs(move) < 5e-4 ? "" : move < 0 ? "down" : "up"}">${Math.abs(move) < 5e-4 ? "Unchanged" : (move < 0 ? "Down " : "Up ") + num(Math.abs(move) * 100, 1) + "%"} on the day</b><br>`}<button class="lk ${A.warn ? "flag" : "m"}" data-set="about"${A.warn ? ` title="${esc(A.warn)}"` : ""}>${esc(A.status)}</button></p>
    <div class="six">${cells.map((c) => `<div${c[2] ? ` title="${esc(c[2])}"` : ""}><b>${c[0]}</b><span>${c[1]}</span></div>`).join("")}</div>
    <span class="ret n"></span><span class="rg"></span>`;
}
function controls() {
  const held = C.rangesHeld(base.day);
  $(".ptop .rg").innerHTML = seg("rng", held.map((k) => [k, k]), waiting || view.moved ? "" : st.range, "Range");
  $(".bar1").innerHTML = seg("kind", [["line", "Line"], ["candle", "Candles"]], st.kind, "Chart style")
    + seg("iv", C.FRAMES.map(([k, n, words]) => [k, n, A.intraday && !ready(k) ? `No ${words.toLowerCase()} bars on file` : ""]), waiting ? waiting.frame : st.frame, "Time frame")
    + `<div class="chips">${LAYERS.map(([k, n, own]) => { const why = missing(k), t = A.targets?.[k], c = own || (t ? C.aimInk(t.value, last().c) : "#7E9098"); return `<button data-set="on" data-v="${k}" aria-pressed="${!!st.on[k] && !why}"${why ? ` disabled title="${esc(why)}"` : ""} style="--c:${c}"><i></i>${n}</button>`; }).join("")}</div>`
    + (st.on.fair ? '<button class="lk m s n" data-set="record">All values</button>' : "");
  $(".rail").innerHTML = TOOLS.map(([k, n, d]) => `<button data-set="tool" data-v="${k}" aria-pressed="${st.tool === k}" aria-label="${n}" title="${n}">${icon(d)}</button>`).join("")
    + `<hr><button data-set="undo" ${undo.length ? "" : "disabled"} aria-label="Undo" title="Undo">${UNDO}</button><button data-set="clear" ${drawings.length ? "" : "disabled"} aria-label="Clear all drawings" title="Clear all drawings">${BIN}</button>`;
}
/* Why a layer cannot be drawn, or nothing where it can. */
function missing(k) {
  if (k === "events") return A.events?.length ? "" : "No dated events on file";
  if (k === "fair") return record().length ? "" : "No fair value has been recorded for this company";
  if (k === "sector") return !A.sector?.length ? "The sector\u2019s prices did not load" : C.isIntraday(st.frame) ? "The sector is a daily line" : "";
  if (k === "street" || k === "ours") return A.targets && !A.targets[k] ? A.targets.why?.[k] || "None on file" : "";
  return "";
}
let flashTimer = 0;
function flash(words) {
  const el = $(".flash");
  el.textContent = words;
  el.hidden = false;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { el.hidden = true; }, 6000);
}
function about() {
  drawer(`<h2>About these prices</h2>${(A.notes || []).map((t) => `<p>${esc(t)}</p>`).join("")}<p><button class="btn" data-set="refresh">Read the prices again</button></p>
    <h3>Using the chart</h3><p>Scroll to zoom, drag to move, double-click to go back to the range you chose. Hold Shift and scroll to move sideways. The arrow keys read one bar at a time, plus and minus zoom.</p>
    <p>A drawing takes hold of a bar\u2019s open, high, low or close when it is near one. Hold Alt to place it freely. Your drawings are saved for ${esc(A.ticker)} on this computer.</p>`);
}
function allValues() {
  const rows = [...record()].reverse();
  drawer(`<h2>Our fair value, as recorded</h2><p class="m">${esc(A.fairNote || "")}</p>${(A.moved || []).length ? `<h3>Why it last moved</h3>${A.moved.map((t) => `<p>${esc(t)}</p>`).join("")}` : ""}
    <h3>Every day on record</h3><div class="row hd vals"><span>Day</span><span class="r">Fair value</span><span class="r">Close</span></div>
    ${rows.map(([d, v]) => { const b = base.day.find((x) => x.d === d); return `<div class="row vals"><span class="m">${dayWords(d)}</span><span class="r">${price(v)}</span><span class="r m">${b ? price(b.c) : ""}</span></div>`; }).join("")}`);
}

/* ---- drawing the chart ---- */
let queued = 0;
const again = () => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; draw(); }); };
export function layout() {
  if (!plot?.clientWidth) return;
  if (!base.day.length) { $("#page").innerHTML = `<section class="p empty"><h2>No price history yet</h2><p class="m">${esc(A.empty || "")}</p></section>`; plot = null; return; }
  head();
  draw();
}

/* Dates along the foot: years first, then months, days and hours where there is room. */
function dateMarks(s, a, b, at, g, stop) {
  const found = [[], [], [], []], put = [], out = [];
  const gap = (g.small ? 3.6 : 4.8) * g.r, hours = C.isIntraday(st.frame);
  for (let j = Math.max(a, 1); j < b; j += 1) {
    const p = s[j], q = s[j - 1], x = at(j);
    if (x < g.left + 1.2 * g.r || x > stop - 1.2 * g.r) continue;
    const [y, m, d] = p.d.split("-").map(Number);
    if (q.d.slice(0, 4) !== p.d.slice(0, 4)) found[3].push([x, y, y]);
    else if (q.d.slice(0, 7) !== p.d.slice(0, 7)) found[2].push([x, C.MONTHS[m - 1], m - 1]);
    else if (q.d !== p.d) found[1].push([x, `${d} ${C.MONTHS[m - 1]}`, found[1].length + 1]);
    else if (hours && Math.floor(q.t / 60) !== Math.floor(p.t / 60)) found[0].push([x, C.clockOf(p.t - (p.t % 60)), Math.floor(p.t / 60) % 24]);
  }
  for (const level of [3, 2, 1, 0]) {
    const marks = found[level];
    if (!marks.length || (level < 2 && put.length > 5)) continue;
    const every = marks.length > 1 ? (marks[marks.length - 1][0] - marks[0][0]) / (marks.length - 1) : 1e4;
    let skip = Math.ceil(gap / every);
    if (level === 2) skip = [1, 2, 3, 6, 99].find((z) => z >= skip) ?? 99;
    for (const m of marks) {
      if ((level === 3 || m[2] % skip === 0 || skip === 1) && !put.some((z) => Math.abs(z - m[0]) < gap * 0.86)) {
        put.push(m[0]);
        out.push([m[0], m[1], level === 3]);
      }
    }
  }
  return out;
}

function draw(animate = false) {
  if (!plot || !base.day.length || !plot.clientWidth || plot.clientHeight < 120) return;
  const pb = clamp(), g = box(), {W, r, small, left, edge, right} = g, H = plot.clientHeight, s = S(), n = s.length;
  const on = st.on, candles = st.kind === "candle", hours = C.isIntraday(st.frame), foot = (st.on.events && !missing("events") ? 3.7 : 2) * r;
  const newest = W - right + view.off * pb - pb / 2, at = (j) => newest - (n - 1 - j) * pb, stop = W - edge;
  const x1 = Math.min(newest + pb / 2, stop), ahead = W - x1, aim = targets(), future = aim.length && ahead > (small ? 7 : 12.5) * r;
  const a = Math.max(0, Math.ceil(n - 1 - (newest - left) / pb)), b = Math.max(a + 1, Math.min(n, Math.floor(n - 1 - (newest - stop) / pb + 1e-6) + 1));
  const shown = s.slice(a, b), atEnd = b === n && newest < stop, bw = Math.max(1, Math.min(16, pb * 0.68));
  const now = last().c, bars = on.vol ? 4.6 * r : 0, top = 1.2 * r, floor = H - foot - bars;

  const rec = on.fair ? record() : [], fair = rec.length ? shown.map((p, i) => [a + i, C.valueOn(rec, p.d)]).filter((p) => p[1] != null) : [];
  const ours = rec.length ? rec[rec.length - 1][1] : null;
  const first = shown.find((p) => p.s), sector = on.sector && !hours && first ? shown.map((p, i) => [a + i, p.s == null ? null : (p.s * first.c) / first.s]).filter((p) => p[1] != null) : [];

  const seen = [...(candles ? shown.flatMap((p) => [p.h, p.l]) : shown.map((p) => p.c)), ...(future ? aim.map((k) => A.targets[k].value) : []),
                ...sector.map((p) => p[1]), ...fair.map((p) => p[1]), ...(fair.length && atEnd ? [ours] : [])];
  let hi = Math.max(...seen), lo = Math.min(...seen);
  const pad = (hi - lo) * 0.05 || hi * 0.01 || 1;
  hi += pad;
  lo = Math.max(0, lo - pad);
  const y = (v) => top + ((hi - v) / (hi - lo)) * (floor - top), priceAt = (q) => hi - ((q - top) / (floor - top)) * (hi - lo);
  const P = (x, v) => `${x.toFixed(1)} ${y(v).toFixed(1)}`;

  let o = `<defs><linearGradient id="gr" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#5FC79B" stop-opacity=".36"/><stop offset=".55" stop-color="#4C9A7A" stop-opacity=".1"/><stop offset="1" stop-color="#4C9A7A" stop-opacity="0"/></linearGradient><linearGradient id="gf" x1="0" x2="1"><stop stop-color="#A9C4C9" stop-opacity=".075"/><stop offset="1" stop-color="#A9C4C9" stop-opacity="0"/></linearGradient><filter id="gl" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="7"/></filter><clipPath id="cp"><rect x="${left}" y="0" width="${stop - left}" height="${H}"/></clipPath><clipPath id="cd"><rect x="${left}" y="0" width="${stop - left}" height="${H - foot}"/></clipPath></defs>`;
  if (future) o += `<rect x="${x1}" y="0" width="${ahead}" height="${H}" fill="url(#gf)"/>`;
  const step = C.niceStep(hi - lo), places = C.decimalsFor(step);
  for (let v = Math.ceil(lo / step) * step; v < hi; v += step) o += `<line x1="${left}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--rule2)" stroke-opacity=".5"/>${small ? "" : `<text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${num(v, places)}</text>`}`;
  for (const [x, words, strong] of dateMarks(s, a, b, at, g, Math.min(x1, stop))) o += `<text x="${x.toFixed(1)}" y="${H - 0.7 * r}" text-anchor="middle"${strong ? ' style="fill:var(--soft);font-weight:500"' : ""}>${words}</text>`;
  if (future) o += `<text x="${small ? x1 + ahead / 2 : x1 + 7 * r}" y="${H - 0.7 * r}" text-anchor="middle">in 12 months</text>`;

  o += '<g clip-path="url(#cp)">';
  if (on.vol) {
    const most = Math.max(1, ...shown.map((p) => p.v || 0));
    o += '<g class="fd">' + shown.map((p, i) => { const h = ((p.v || 0) / most) * 3.4 * r; return `<rect x="${(at(a + i) - bw / 2).toFixed(1)}" y="${(H - foot - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${candles ? (p.c >= p.o ? UP : DOWN) : "#7E9098"}" opacity="${candles ? 0.38 : 0.3}"/>`; }).join("") + "</g>";
  }
  if (sector.length) o += `<path class="ln" pathLength="1" d="M${sector.map((p) => P(at(p[0]), p[1])).join("L")}" fill="none" stroke="#7FA6C9" stroke-width="1.7" stroke-linejoin="round"/>`;
  if (candles) {
    o += '<g class="fd">' + shown.map((p, i) => {
      const c = p.c >= p.o ? UP : DOWN, x = at(a + i), h = Math.max(1.2, Math.abs(y(p.o) - y(p.c)));
      return `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${y(p.h).toFixed(1)}" y2="${y(p.l).toFixed(1)}" stroke="${c}" stroke-width="${bw > 4 ? 1.4 : 1}"/><rect x="${(x - bw / 2).toFixed(1)}" y="${y(Math.max(p.o, p.c)).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="${bw > 6 ? 1.5 : 0}" fill="${c}"/>`;
    }).join("") + "</g>";
  } else {
    const path = "M" + shown.map((p, i) => P(at(a + i), p.c)).join("L");
    o += `<path class="fd" d="${path}L${at(b - 1)} ${floor + bars}L${at(a)} ${floor + bars}Z" fill="url(#gr)"/><path class="fd" d="${path}" fill="none" stroke="#7BE0B4" stroke-width="5" opacity=".42" filter="url(#gl)"/><path class="ln" pathLength="1" d="${path}" fill="none" stroke="#F1F6F3" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
  }
  if (fair.length) {
    const q = fair.map((p) => [at(p[0]), p[1]]);
    if (atEnd) q.push([Math.min(stop, newest + Math.max(4, Math.min(1.2 * r, 2 * pb))), ours]);
    const path = "M" + P(...q[0]) + q.slice(1).map((p) => (hours ? `H${p[0].toFixed(1)}V${y(p[1]).toFixed(1)}` : "L" + P(...p))).join("");
    o += `<path d="${path}" fill="none" stroke="var(--panel)" stroke-width="5" opacity=".7"/><path class="ln" pathLength="1" d="${path}" fill="none" stroke="${OURS}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
    if (fair[0][0] > a && q[0][0] > left + 15 * r) o += `<text class="hl" x="${q[0][0] - 9}" y="${y(q[0][1]) + 4}" text-anchor="end" style="fill:${OURS}">recorded since ${dayWords(rec[0][0])}</text>`;
  }
  o += "</g>";

  const x12 = x1 + (small ? 2.6 : 7) * r, lx = x12 + 0.9 * r;
  if (future) {
    let taken = null;
    for (const k of aim) {
      const v = A.targets[k].value, c = k === "ours" ? C.aimInk(v, now) : STREET;
      let ty = y(v);
      if (taken != null && Math.abs(ty - taken) < 1.4 * r) ty = taken + (ty < taken ? -1.4 : 1.4) * r;
      taken = ty;
      o += `<path class="fd" d="M${P(x1, now)}L${P(x12, v)}" stroke="${c}" stroke-width="2.4" stroke-dasharray=".5 6" stroke-linecap="round"/><circle class="fd" cx="${x12}" cy="${y(v)}" r="5.2" fill="${k === "ours" ? c : "var(--panel)"}" stroke="${c}" stroke-width="2"/>`;
      const figure = num(v, v >= 1000 ? 0 : v >= 100 ? 1 : 2);
      o += small ? `<text x="${x12 - 0.5 * r}" y="${ty + (v < now ? 1.5 : -0.8) * r}" text-anchor="end" class="hl" style="font-weight:600;fill:${c}">${figure}</text>`
        : `<text x="${lx}" y="${ty + 4}" class="hl"><tspan style="font-weight:600;font-size:1.12rem;fill:${c}">${figure}</tspan><tspan dx=".4rem" style="fill:var(--soft)">${k === "ours" ? "Novatalis" : "analysts"}</tspan></text>`;
    }
    o += `<line x1="${x1}" x2="${x1}" y1="${top - 0.8 * r}" y2="${H - foot}" stroke="var(--muted)" stroke-opacity=".45" stroke-dasharray="2 4"/>`;
  }
  /* the tag of the last price, and of our own value under it */
  const words = price(now), tagW = Math.max(4.6, words.length * 0.56 + 0.7) * r, tagX = Math.min(W - tagW - 2, future ? (small ? W : lx - 0.45 * r) : stop + 0.6 * r);
  const tag = (ty, fill, ink, t) => `<rect x="${tagX}" y="${ty - 0.85 * r}" width="${tagW}" height="${1.7 * r}" rx="5" fill="${fill}"/><text x="${tagX + tagW / 2}" y="${ty + 4}" text-anchor="middle" style="fill:${ink};font-weight:600">${t}</text>`;
  const yNow = y(now);
  if (yNow > top - r && yNow < floor + r) o += `<line x1="${left}" x2="${tagX}" y1="${yNow}" y2="${yNow}" stroke="#E8EDEA" stroke-opacity=".32" stroke-dasharray="1 4"/>` + tag(yNow, "#E8EDEA", "#0C1417", words);
  if (fair.length && atEnd) {
    let ty = y(ours);
    if (Math.abs(ty - yNow) < 1.9 * r) ty = yNow + (ty < yNow ? -1.9 : 1.9) * r;
    if (future) for (const k of aim) if (Math.abs(ty - y(A.targets[k].value)) < 1.9 * r) ty = y(A.targets[k].value) + 1.9 * r;
    o += tag(ty, OURS, "#0C1417", price(ours));
  }
  if (sector.length && atEnd) {
    let ty = y(sector[sector.length - 1][1]);
    if (Math.abs(ty - yNow) < 1.5 * r) ty = yNow + (ty < yNow ? -1.6 : 1.8) * r;
    o += `<text class="hl" x="${future ? x1 + 0.9 * r : stop + 0.9 * r}" y="${ty + 4}" style="fill:#A5C2DC">sector</text>`;
  }

  /* what happened, in a row of its own under the bars: a letter for its kind, or how many */
  let marks = [];
  if (on.events) {
    for (const e of A.events || []) {
      if (e.date < shown[0].d || e.date > s[n - 1].d) continue;
      const j = s.findIndex((p) => p.d >= e.date), x = at(j);
      if (j >= a && j < b && x >= left + 4 && x <= stop) marks.push({e, j, x});
    }
    marks = lane(marks, 1.75 * r);
    const q = H - 2.75 * r;
    for (const m of marks) {
      const c = EVENTS[m.all[0].e.kind], many = m.all.length > 1;
      m.y = q;
      o += `<g class="fd"><rect x="${(m.x - 0.72 * r).toFixed(1)}" y="${(q - 0.72 * r).toFixed(1)}" width="${1.44 * r}" height="${1.44 * r}" rx="${0.36 * r}" fill="${c[0]}" fill-opacity=".2" stroke="${c[0]}" stroke-opacity=".7"/><text x="${m.x.toFixed(1)}" y="${(q + 0.32 * r).toFixed(1)}" text-anchor="middle" style="fill:${many ? "var(--text)" : c[0]};font-weight:600">${many ? m.all.length : c[2]}</text></g>`;
    }
  }
  o += `<g class="dw" clip-path="url(#cd)"></g><g class="dl"></g><g class="cu" visibility="hidden" pointer-events="none"><line class="v" y1="${top - 0.6 * r}" y2="${H - foot}" stroke="#E8EDEA" stroke-opacity=".45"/><line class="h" x1="${left}" x2="${stop}" stroke="#E8EDEA" stroke-opacity=".3" stroke-dasharray="3 4"/><circle r="4.5" fill="#F1F6F3" stroke="var(--panel)" stroke-width="2"/><g class="tg"><rect x="${tagX}" width="${tagW}" height="${1.7 * r}" rx="5" fill="#35494F"/><text x="${tagX + tagW / 2}" text-anchor="middle" style="fill:#F1F6F3"></text></g></g><g class="hr" visibility="hidden" pointer-events="none"><line stroke="#E8EDEA" stroke-opacity=".5" stroke-dasharray="3 4"/><rect width="${1.44 * r}" height="${1.44 * r}" rx="${0.36 * r}" fill="none" stroke="#fff" stroke-width="1.5"/></g>`;

  const typing = $(".typed", plot);
  plot.innerHTML = `<svg class="${animate ? "an" : ""}" width="${W}" height="${H}" role="img" aria-label="${esc(A.name)} share price, ${C.frameName(st.frame).toLowerCase()} bars from ${dayWords(shown[0].d)} to ${dayWords(shown[shown.length - 1].d)}.">${o}</svg><div class="tip" hidden></div><div class="sb" hidden></div>${view.off >= 0.5 ? '<button class="now" data-set="latest">Latest</button>' : ""}`;
  if (typing) plot.append(typing);
  G = {s, a, b, n, pb, g, at, x1, stop, y, priceAt, top, floor, H, foot, marks, newest, candles, hours, tagX, tagW};
  controls();
  readout(shown);
  paint();
}

/* The change over what is on screen, beside the sector's where both are daily. */
function readout(shown) {
  const p = shown[0], q = shown[shown.length - 1], move = q.c / p.c - 1, started = G.a === 0 && G.hours && view.moved;
  const same = p.d.slice(0, 4) === q.d.slice(0, 4);
  $(".ptop .ret").innerHTML = `<b class="${move < 0 ? "down" : "up"}">${pct(move)}</b> <span class="m">${p.s && q.s && !G.hours ? "sector " + pct(q.s / p.s - 1) : C.frameName(st.frame).toLowerCase() + " bars"}</span><br><span class="m">${
    waiting ? "Loading the shorter bars" : started ? `these bars start ${dayWords(p.d)}` : p.d === q.d ? dayWords(p.d) : `${dayWords(p.d, !same)} to ${dayWords(q.d)}`}</span>`;
}

/* ---- the reader's own drawings ---- */
function paint() {
  const {s, y, at, g: {r, left}, stop, top, H, foot, tagX, tagW} = G, X = (t) => at(C.indexAt(s, t)), pair = (q) => q.map((v) => v.toFixed(1)).join(" ");
  let o = "", labels = "";
  drawings.forEach((d, i) => {
    const sel = i === picked, c = d.c, p = d.p.map((q) => [X(q[0]), y(q[1])]);
    const grip = (path, w = 13) => `<path class="dh" data-i="${i}" d="${path}" fill="none" stroke="transparent" stroke-width="${w}"/>`;
    if (d.k === "line") { const m = `M${pair(p[0])}L${pair(p[1])}`; o += `<path d="${m}" stroke="${c}" stroke-width="${sel ? 2.6 : 2}" stroke-linecap="round"/>` + grip(m); }
    if (d.k === "level") {
      const m = `M${left} ${p[0][1]}H${stop}`;
      o += `<path d="${m}" stroke="${c}" stroke-width="${sel ? 2.4 : 1.7}" stroke-dasharray="7 5"/>` + grip(m);
      if (p[0][1] > top - r && p[0][1] < H - foot) labels += `<rect x="${tagX}" y="${p[0][1] - 0.85 * r}" width="${tagW}" height="${1.7 * r}" rx="5" fill="var(--panel)" stroke="${c}"/><text x="${tagX + tagW / 2}" y="${p[0][1] + 4}" text-anchor="middle" style="fill:${c};font-weight:600">${price(d.p[0][1])}</text>`;
    }
    if (d.k === "zone") o += `<rect class="dh" data-i="${i}" x="${Math.min(p[0][0], p[1][0])}" y="${Math.min(p[0][1], p[1][1])}" width="${Math.abs(p[1][0] - p[0][0])}" height="${Math.abs(p[1][1] - p[0][1])}" rx="2" fill="${c}" fill-opacity=".13" stroke="${c}" stroke-opacity="${sel ? 1 : 0.65}" stroke-width="1.5"/>`;
    if (d.k === "pen") { const m = "M" + p.map(pair).join("L"); o += `<path d="${m}" fill="none" stroke="${c}" stroke-width="${sel ? 3 : 2.4}" stroke-linejoin="round" stroke-linecap="round"/>` + grip(m); }
    if (d.k === "note") {
      const w = d.s.length * 0.56 * r + 1.3 * r;
      o += `<rect class="dh" data-i="${i}" x="${p[0][0]}" y="${p[0][1] - r}" width="${w}" height="${2 * r}" rx="6" fill="var(--lift)" stroke="${c}" stroke-opacity="${sel ? 1 : 0.6}"/><text x="${p[0][0] + w / 2}" y="${p[0][1] + 4}" text-anchor="middle" pointer-events="none" style="fill:${c}">${esc(d.s)}</text>`;
    }
    if (d.k === "measure") o += measured(d, i, X, pair);
    if (sel && ["line", "zone", "measure"].includes(d.k)) p.forEach((q, z) => { o += `<circle class="dh" data-i="${i}" data-h="${z}" cx="${q[0]}" cy="${q[1]}" r="6" fill="var(--panel)" stroke="${d.k === "measure" ? "#F1F6F3" : c}" stroke-width="2"/>`; });
  });
  $(".dw", plot).innerHTML = o;
  $(".dl", plot).innerHTML = labels;
  const bar = $(".sb", plot);
  bar.hidden = !(picked >= 0 && !drag);
  if (!bar.hidden) bar.innerHTML = (drawings[picked].k === "measure" ? "" : PENS.map((c) => `<button class="dc" data-set="colour" data-v="${c}" aria-pressed="${drawings[picked].c === c}" aria-label="Change the colour" style="--c:${c}"></button>`).join("")) + '<button data-set="delete">Delete</button>';
}
function measured(d, i, X, pair) {
  const {y, g: {r, left}, stop, top, H, foot} = G, m = C.measure(d.p[0], d.p[1], base.day), xa = X(m.from.t), xb = X(m.to.t);
  if (xb < left || xa > stop) return "";
  const c = m.change < 0 ? DOWN : UP, when = (q) => (q.daily ? dayWords(q.d) : `${dayWords(q.d, false)} ${C.clockOf(q.t)}`);
  const lines = [`<tspan style="font-weight:600;font-size:1.15rem;fill:${m.change < 0 ? "#F08C76" : "#7BD3AD"}">${pct(m.change)}</tspan><tspan dx=".5rem" style="fill:var(--soft)">${price(m.from.c)} to ${price(m.to.c)}</tspan>`,
                 (when(m.from) === when(m.to) ? when(m.from) : `${when(m.from)} to ${when(m.to)}`) + (m.days > 1 ? `, ${m.days} days` : ""),
                 ...(m.sector == null ? [] : [`sector ${pct(m.sector)}`])];
  const w = 18.5 * r, tx = Math.max(left + 4, Math.min(stop - w - 4, (xa + xb) / 2 - w / 2));
  return `<rect class="dh" data-i="${i}" x="${xa}" y="${top - 0.5 * r}" width="${Math.max(1, xb - xa)}" height="${H - foot - top + 0.5 * r}" fill="${c}" fill-opacity=".1"/><path d="M${xa} ${top - 0.5 * r}V${H - foot}M${xb} ${top - 0.5 * r}V${H - foot}" stroke="${c}" stroke-opacity=".7"/><path d="M${pair([xa, y(m.from.c)])}L${pair([xb, y(m.to.c)])}" stroke="${c}" stroke-width="2"/>`
    + `<rect x="${tx}" y="${top}" width="${w}" height="${(lines.length * 1.45 + 0.8) * r}" rx="7" fill="var(--lift)" pointer-events="none"/>` + lines.map((t, z) => `<text x="${tx + 0.8 * r}" y="${top + (1.4 + z * 1.45) * r}" pointer-events="none" style="fill:var(--soft)">${t}</text>`).join("");
}
/* One step back, then the save: a few tenths of a second after the last change, so a drag
   is one write. */
function keep() { undo.push(JSON.stringify(drawings)); if (undo.length > 60) undo.shift(); }
function changed() { clearTimeout(saveTimer); saveTimer = setTimeout(() => say({drawings}), 350); }
function dropUnfinished() { if (drag?.m === "two") { drawings.splice(drag.i, 1); undo.pop(); } drag = null; }

/* ---- reading, moving and drawing with the pointer ---- */
function listen() {
  const el = plot;
  const where = (e) => { const q = el.getBoundingClientRect(); return [e.clientX - q.left, e.clientY - q.top]; };
  const near = (j) => Math.max(0, Math.min(G.n - 1, Math.round(j)));
  const barAt = (x) => near(G.n - 1 - (G.newest - x) / G.pb);
  const inPlot = (x, yy) => x >= G.g.left && x <= G.stop && yy <= G.H - G.foot;
  const clear = () => { const t = $(".tip", el); if (!t) return; t.hidden = true; $(".cu", el).setAttribute("visibility", "hidden"); $(".hr", el).setAttribute("visibility", "hidden"); };
  const place = (x, yy, html) => {
    const t = $(".tip", el);
    t.innerHTML = html;
    t.hidden = false;
    const w = t.offsetWidth, h = t.offsetHeight;
    t.style.left = Math.max(6, x + 16 + w > G.stop ? x - w - 16 : x + 16) + "px";
    t.style.top = Math.max(4, Math.min(G.H - h - 6, yy)) + "px";
  };
  const cross = (x, yy, j, dot) => {
    const cu = $(".cu", el), r = G.g.r, X = G.at(j), v = $(".v", cu), h = $(".h", cu), t = $(".tg", cu), c = $("circle", cu);
    const priced = yy > G.top - 0.8 * r && yy < G.floor;
    cu.setAttribute("visibility", "visible");
    v.setAttribute("x1", X); v.setAttribute("x2", X);
    h.style.display = t.style.display = priced ? "" : "none";
    h.setAttribute("y1", yy); h.setAttribute("y2", yy);
    $("rect", t).setAttribute("y", yy - 0.85 * r);
    $("text", t).setAttribute("y", yy + 4);
    $("text", t).textContent = price(G.priceAt(yy));
    c.style.display = dot ? "" : "none";
    c.setAttribute("cx", X); c.setAttribute("cy", G.y(G.s[j].c));
  };
  const read = (x, yy) => {
    const j = barAt(x), p = G.s[j], q = G.s[j - 1], v = st.on.fair ? C.valueOn(record(), p.d) : null;
    key = j;
    cross(x, yy, j, !G.candles);
    const when = G.hours ? `${dayWords(p.d)}, ${C.clockOf(p.t)}` : st.frame === "week" ? `Week to ${dayWords(p.d)}` : dayWords(st.frame === "month" ? p.d.slice(0, 7) : p.d);
    const cell = (n, t, c = "") => `<span class="${c}">${n}</span><span class="${c}">${t}</span>`;
    place(G.at(j), G.y(p.h) - 3 * G.g.r, `<b>${when}</b>${G.hours ? ` <span class="m">${esc(A.zone)}</span>` : ""}<div class="g2">${cell("Open", price(p.o))}${cell("High", price(p.h))}${cell("Low", price(p.l))}${cell("Close", price(p.c))}${
      q ? `<span>Change</span><span class="${p.c < q.c ? "down" : "up"}">${pct(p.c / q.c - 1)}</span>` : ""}${cell("Volume", C.volume(p.v))}${v == null ? "" : cell("Our fair value", price(v), "down")}</div>`);
  };
  const moveOf = (e) => { const d = base.day, i = d.findIndex((p) => p.d >= e.date); return [i > 0 ? d[i].c / d[i - 1].c - 1 : null, d[i]?.d === e.date]; };
  const tell = (m) => {
    clear();
    const r = G.g.r, hr = $(".hr", el), j = m.all[0].j, x = m.all[0].x, line = $("line", hr);
    for (const k of ["x1", "x2"]) line.setAttribute(k, x);
    line.setAttribute("y1", m.y - 0.8 * r); line.setAttribute("y2", G.y(G.s[j].l) + 4);
    $("rect", hr).setAttribute("x", m.x - 0.72 * r); $("rect", hr).setAttribute("y", m.y - 0.72 * r);
    hr.setAttribute("visibility", "visible");
    place(m.x, m.y - 9 * r, eventWords(m.all, moveOf, '<br><span class="m">Click to open the source</span>'));
  };
  const eventAt = (x, yy) => G.marks.map((m) => [Math.max(Math.abs(m.x - x), Math.abs(m.y - yy)), m]).filter((q) => q[0] < 0.95 * G.g.r).sort((p, q) => p[0] - q[0])[0]?.[1];
  /* A point takes hold of a bar's open, high, low or close when close to it. Alt lets go. */
  const grab = (x, yy, e, kind) => {
    const j = G.n - 1 - (G.newest - x) / G.pb, J = near(j);
    let t = C.timeAt(G.s, j), v = Math.max(0, G.priceAt(yy));
    if (kind === "measure") return [G.s[J].t, G.s[J].c];
    if (e.altKey || kind === "pen") return [t, v];
    let best = 9;
    for (const z of [J - 1, J, J + 1]) {
      const p = G.s[z];
      if (!p || Math.abs(G.at(z) - x) > Math.max(8, G.pb / 2)) continue;
      for (const q of G.candles ? [p.o, p.h, p.l, p.c] : [p.c]) { const m = Math.abs(G.y(q) - yy); if (m < best) { best = m; v = q; t = p.t; } }
    }
    return [t, v];
  };
  const cursor = (e) => {
    const h = e.target.closest?.(".dh"), svg = $("svg", el);
    svg.style.cursor = drag?.m === "pan" ? "grabbing" : st.tool !== "move" ? "crosshair" : h ? (h.dataset.h ? "pointer" : "move") : "crosshair";
  };
  const finish = () => {
    const d = drawings[drag.i], X = (t) => G.at(C.indexAt(G.s, t));
    if (d.k !== "pen" && d.k !== "level" && Math.hypot(X(d.p[0][0]) - X(d.p[1][0]), G.y(d.p[0][1]) - G.y(d.p[1][1])) < 4) { drawings.splice(drag.i, 1); undo.pop(); picked = -1; }
    else if (d.k === "pen" && d.p.length < 2) { drawings.splice(drag.i, 1); undo.pop(); }
    else { picked = d.k === "pen" ? -1 : drag.i; if (d.k !== "pen") st.tool = "move"; changed(); }
    drag = null;
    controls();
    paint();
  };
  const write = (x, yy, e) => {
    const at = grab(x, yy, {altKey: true}), box = document.createElement("input");
    Object.assign(box, {className: "typed", placeholder: "Type a note, then Enter", maxLength: 60});
    box.setAttribute("aria-label", "Note");
    box.style.left = Math.min(x, G.stop - 15 * G.g.r) + "px";
    box.style.top = yy - 1.1 * G.g.r + "px";
    el.append(box);
    let open = true;
    const end = (save) => {
      if (!open) return;
      open = false;
      const words = box.value.trim();
      box.remove();
      if (save && words) { keep(); drawings.push({k: "note", c: st.pen, p: [at], s: words}); picked = drawings.length - 1; changed(); }
      st.tool = "move";
      again();
    };
    box.onkeydown = (k) => { k.stopPropagation(); if (k.key === "Enter") end(true); if (k.key === "Escape") end(false); };
    box.onblur = () => end(true);
    setTimeout(() => box.focus(), 0);
  };

  el.addEventListener("pointerdown", (e) => {
    if (!G || e.button || e.target.closest("button,input")) return;
    const [x, yy] = where(e);
    e.preventDefault();
    el.focus({preventScroll: true});
    clear();
    if (drag?.m === "two") { drawings[drag.i].p[1] = grab(x, yy, e, drawings[drag.i].k); return finish(); }
    if (st.tool === "note") { if (inPlot(x, yy)) write(x, yy, e); return; }
    try { el.setPointerCapture(e.pointerId); } catch (err) { /* the pointer has gone */ }
    if (st.tool !== "move") {
      if (!inPlot(x, yy)) return;
      keep();
      const p = grab(x, yy, e, st.tool);
      drawings.push({k: st.tool, c: st.pen, p: ["pen", "level"].includes(st.tool) ? [p] : [p, [...p]]});
      picked = -1;
      drag = {m: "draw", i: drawings.length - 1, x, y: yy};
      return paint();
    }
    const h = e.target.closest(".dh");
    if (h) {
      picked = +h.dataset.i;
      drag = {m: "move", i: picked, end: h.dataset.h, x, y: yy, was: drawings[picked].p.map((q) => [G.at(C.indexAt(G.s, q[0])), G.y(q[1])]), kept: false};
      return paint();
    }
    drag = {m: "pan", x, y: yy, off: view.off, pb: G.pb, event: eventAt(x, yy)};
  });
  el.addEventListener("pointermove", (e) => {
    if (!G) return;
    const [x, yy] = where(e);
    cursor(e);
    if (!drag) {
      if (e.target.closest("button,input")) return clear();
      if (st.tool !== "move") {
        $(".tip", el).hidden = true;
        if (!inPlot(x, yy)) return clear();
        const p = grab(x, yy, e, st.tool);
        return cross(x, G.y(p[1]), near(C.indexAt(G.s, p[0])), false);
      }
      const m = eventAt(x, yy);
      if (m) { tell(m); if (m.all.length === 1 && m.all[0].e.url) $("svg", el).style.cursor = "pointer"; return; }
      $(".hr", el).setAttribute("visibility", "hidden");
      if (x < G.g.left || x > G.x1 + 4 || e.target.closest(".dh")) return clear();
      return read(x, yy);
    }
    if (drag.m === "pan") {
      if (Math.abs(x - drag.x) > 3) drag.moved = true;
      if (drag.moved) { view.off = drag.off + (x - drag.x) / drag.pb; view.moved = true; clamp(); again(); }
      return;
    }
    const d = drawings[drag.i];
    if (drag.m === "move") {
      if (!drag.kept && Math.hypot(x - drag.x, yy - drag.y) < 3) return;
      if (!drag.kept) { keep(); drag.kept = true; }
      if (drag.end != null) d.p[+drag.end] = grab(x, yy, e, d.k);
      else {
        d.p = drag.was.map(([px, py]) => {
          const X = px + x - drag.x, Y = py + yy - drag.y, t = C.timeAt(G.s, G.n - 1 - (G.newest - X) / G.pb);
          return d.k === "measure" ? grab(X, Y, e, "measure") : [t, Math.max(0, G.priceAt(Y))];
        });
      }
      return paint();
    }
    const p = grab(x, yy, e, d.k);
    if (d.k === "pen") { if (d.p.length < 600) d.p.push(p); } else d.p[d.k === "level" ? 0 : 1] = p;
    cross(x, G.y(p[1]), near(C.indexAt(G.s, p[0])), false);
    paint();
  });
  el.addEventListener("pointerup", (e) => {
    if (!drag) return;
    const [x, yy] = where(e);
    if (drag.m === "pan") {
      if (!drag.moved && drag.event?.all.length === 1 && drag.event.all[0].e.url) window.open(drag.event.all[0].e.url, "_blank", "noopener");
      else if (!drag.moved && picked >= 0) { picked = -1; paint(); }
      drag = null;
      return cursor(e);
    }
    if (drag.m === "move") { if (drag.kept) changed(); drag = null; controls(); return paint(); }
    if (drag.m === "draw") {
      const k = drawings[drag.i].k;
      /* A click rather than a drag starts a line whose other end follows the pointer. */
      if (k !== "pen" && k !== "level" && Math.hypot(x - drag.x, yy - drag.y) < 5) { drag.m = "two"; return; }
      finish();
    }
  });
  el.addEventListener("pointercancel", () => { if (drag?.m === "draw") finish(); drag = null; });
  el.addEventListener("pointerleave", () => { if (!drag) clear(); });
  el.addEventListener("blur", clear);
  el.addEventListener("dblclick", (e) => { if (st.tool === "move" && !e.target.closest(".dh,button")) setRange(st.range); });
  el.addEventListener("wheel", (e) => {
    if (!G || drag || $(".typed", el)) return;
    e.preventDefault();
    const m = e.deltaMode ? 16 : 1, [x] = where(e);
    if (Math.abs(e.deltaX) > Math.abs(e.deltaY) || e.shiftKey) {
      view.off -= ((e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX) * m) / (box().wide / view.n);
      view.moved = true;
      clamp();
    } else zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY * m)) * (e.ctrlKey ? 0.012 : 0.0032)), Math.max(G.g.left, Math.min(x, G.x1)));
    again();
  }, {passive: false});
  el.addEventListener("keydown", (e) => {
    if (e.target !== el || !G) return;
    const way = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (way) {
      e.preventDefault();
      if (e.shiftKey) { view.off -= (way * view.n) / 8; view.moved = true; clamp(); return again(); }
      const j = Math.max(G.a, Math.min(G.b - 1, (key == null || key < G.a || key >= G.b ? G.b - 1 : key) + way));
      read(G.at(j), G.y(G.s[j].c));
    }
    if ("+=-_".includes(e.key)) { e.preventDefault(); zoom("+=".includes(e.key) ? 0.8 : 1.25, G.x1); again(); }
  });
}

/* ---- buttons and keys ---- */
const ACTIONS = {
  rng: setRange,
  iv: setFrame,
  kind(v) { st.kind = v; draw(true); },
  on(v) {
    st.on[v] = !st.on[v];
    if (st.on[v] && (v === "ours" || v === "street") && !A.targets) { say({want: "targets"}); flash("Loading the 12-month targets."); }
    draw();
  },
  tool(v) { dropUnfinished(); st.tool = v; picked = -1; controls(); paint(); },
  undo() { if (undo.length) { drawings = JSON.parse(undo.pop()); picked = -1; changed(); draw(); } },
  clear() { if (drawings.length) { keep(); drawings = []; picked = -1; changed(); draw(); } },
  colour(v) { keep(); drawings[picked].c = v; st.pen = v; changed(); controls(); paint(); },
  delete() { if (picked >= 0) { keep(); drawings.splice(picked, 1); picked = -1; changed(); controls(); paint(); } },
  latest() { view.off = 0; again(); },
  about,
  record() { say({want: "moved"}); allValues(); },
  refresh() { say({want: "refresh"}); closeDrawer(); flash("Reading the prices again."); },
};
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-set]");
  if (!A || A.page !== "price" || !b || b.disabled) return;
  const {set, v} = b.dataset;
  ACTIONS[set](v);
  $$(`[data-set="${set}"]`).find((q) => q.dataset.v === v)?.focus({preventScroll: true});
});
document.addEventListener("keydown", (e) => {
  if (!A || A.page !== "price" || e.target.tagName === "INPUT") return;
  if ((e.key === "Delete" || e.key === "Backspace") && picked >= 0) { e.preventDefault(); ACTIONS.delete(); }
  if (e.key === "Escape" && (drag || picked >= 0 || st.tool !== "move")) { const was = drag?.m === "two"; dropUnfinished(); picked = -1; st.tool = "move"; if (was) changed(); controls(); paint(); }
  if (e.key === "z" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); ACTIONS.undo(); }
});
