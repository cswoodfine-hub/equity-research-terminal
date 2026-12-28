// Key insights: the company on one screen. The call and the morning note, the price beside
// them, the assets, the readouts, the value, the peers, the expiries, the deals and the news.
// Every list shows the rows its panel has room for and the rest open in the side panel, so
// the page never scrolls.
import * as C from "./core.js";
import {EVENTS} from "./events.js";
import {$, drawer, rem, say, seg, stacked} from "./frame.js";
import {priceChart, salesChart} from "./smallcharts.js";

const {dayWords, esc, num, pct, returns} = C;
let A = null, rows = [], chart = null, asked = "";
const st = {view: "price", range: "1Y", last: 2045, next: "date", from: "", fresh: true};
const SPANS = {"3M": 92, "1Y": 366, "5Y": 1827, "10Y": 3653};

/* ---- data ---- */
export function render(args) {
  const first = !A || A.ticker !== args.ticker;
  A = args;
  const near = C.withSector(A.graph.daily.map(([d, c]) => ({d, c})), A.graph.sector);
  rows = near.map((b) => [b.d, b.c, b.s]);
  if (first) {
    st.range = spans().includes("1Y") ? "1Y" : spans()[0];
    st.fresh = true;
    page();
  }
  if (!$("#drawer").hidden && st.open === "note") openNote();        // a rewrite lands where it was asked for
  asked = "";
  if (A.late.length) say({want: "all"});
}
const spans = () => {
  const held = rows.length ? (Date.parse(rows[rows.length - 1][0]) - Date.parse(rows[0][0])) / 864e5 : 0;
  const fits = Object.keys(SPANS).filter((k) => SPANS[k] <= held + 45);
  return fits.length ? fits : ["3M"];
};
const shownRows = () => {
  if (!rows.length) return [];
  const from = C.addDays(rows[rows.length - 1][0], -SPANS[st.range]);
  return rows.slice(Math.max(0, rows.findIndex((p) => p[0] >= from)));
};
/* The share price's own move on an event's day, or on the first session after it. */
const movedOn = (day) => { const i = rows.findIndex((p) => p[0] >= day); return i > 0 ? rows[i][1] / rows[i - 1][1] - 1 : null; };

/* ---- the page ---- */
/* Three columns, as the page always had: the call with its figures and note over the
   readouts, the price over the assets, and the value over the peers, the expiries and the
   deals. The news runs along the foot. */
const panel = (cls, title, list) => `<section class="p ${cls}"><div class="h"><h2>${title}</h2><span class="m s el sub"></span><button class="all" data-open="${list}"></button></div><div class="fill t-${list}" data-list="${list}"></div></section>`;
function page() {
  $("#page").className = "insights";
  $("#page").innerHTML = `<div class="col"><section class="p lead"><div class="call"></div><div class="h"><h2>Morning note</h2><span class="m s src el sub"></span><button class="all" data-open="note">Rewrite or tearsheet</button></div><div class="fill note"></div></section>${panel("nx", "Readouts and decisions", "next")}${panel("ev", "Latest events", "events")}</div>
    <div class="col"><section class="p graph"><div class="bar0"></div><div class="plot"></div></section>${panel("as", "Key assets", "assets")}</div>
    <div class="col">${panel("vl", "Where the value comes from", "value")}${panel("pe", "Peers", "peers")}${panel("lo", "Loss of exclusivity", "loe")}${panel("de", "Acquisitions", "deals")}</div>
    <section class="p strip"><div class="h"><h2>News</h2><button class="all" data-open="news"></button></div><div class="fill t-news" data-list="news"></div></section>`;
  const el = $("#page");
  el.onclick = click;
  $("#drawer").onclick = click;
  el.onpointerover = (e) => { const b = e.target.closest("[data-event]"); if (b && st.view === "price") chart?.show(events()[+b.dataset.event]); };
  el.onpointerout = (e) => { if (e.target.closest("[data-event]")) chart?.clear(); };
}

/* Heights down a column, in pixels. Each panel is given its least, then what it wants in
   the order listed, and what nobody asked for goes by `more`. */
function stack(col, parts) {
  const gap = parseFloat(getComputedStyle(col).rowGap) || 0;
  let left = col.clientHeight - gap * (parts.length - 1) - parts.reduce((n, p) => n + p.least, 0);
  for (const p of parts) { const got = Math.max(0, Math.min(left, (p.want ?? p.least) - p.least)); p.h = p.least + got; left -= got; }
  if (left > 0) for (const p of parts) p.h += left * (p.more || 0);
  parts.forEach((p) => { $(p.el).style.height = `${Math.floor(p.h)}px`; });
}
const HEAD = 3.1, ROW = 1.62, RAIL = 2.8;              // a panel's own heading with its padding, and a row, in rem
const forRows = (n, extra = 0) => (n ? HEAD + extra + n * ROW : HEAD) * rem();
function heights() {
  const cols = document.querySelectorAll(".col"), r = rem(), H = cols[0].clientHeight, big = Math.round(H * 0.385);
  const m = A.assets.marketed.length, p = A.assets.pipeline.length, n = {next: A.next.length, peers: A.peers.rows.length, loe: A.loe.length, deals: A.deals.length};
  $(".strip").hidden = !A.news.length && !A.failed.news;
  $(".ev").hidden = true;
  if (stacked()) { document.querySelectorAll(".col > .p").forEach((q) => { q.style.height = ""; }); return; }
  /* the note first, then the readouts; where both are short the latest events fill the column */
  const said = $(".call").offsetHeight + $(".lead .h").offsetHeight + 1.6 * r + noteHeight();
  const next = forRows(n.next || 1, 1.4 + (n.next ? RAIL : 0)), spare = H - said - next - r, more = spare > forRows(4) && events().length > 2;
  $(".ev").hidden = !more;
  const five = forRows(Math.min(n.next || 1, 5), 1.4 + (n.next ? RAIL : 0)), one = [{el: ".lead", least: Math.min(said, H - five - r), want: said, more: more ? 0.15 : 0.5}, {el: ".nx", least: five, want: next, more: more ? 0.1 : 0.5}];
  stack(cols[0], more ? [...one, {el: ".ev", least: forRows(4), more: 0.75}] : one);
  /* the value and the graph keep one height, and give a little for a third row in the lists */
  const groups = new Set(A.peers.rows.map((q) => q.group)).size, tight = (k) => (k ? 3.13 + k * 1.39 : HEAD) * r;
  const under = (k) => tight(n.peers) + tight(Math.min(n.loe, k)) + tight(Math.min(n.deals, k)) + 2.2 * r;
  let k = 6;
  while (k > 1 && H - under(k) < (k > 3 ? big : big * 0.92)) k -= 1;
  const top = Math.max(7 * r, Math.min(big, H - under(k)));
  const want = Math.min(H - top - r, forRows(m + p || 1, m && p ? 3.4 : 1.4));
  stack(cols[1], [{el: ".graph", least: Math.max(top, Math.min(H * 0.5, H - want - r))}, {el: ".as", least: 0, more: 1}]);
  stack(cols[2], [{el: ".vl", least: top, more: n.peers ? 0.45 : 1}, {el: ".pe", least: tight(n.peers), want: forRows(n.peers, groups * 1.25), more: n.peers ? 0.55 : 0},
    {el: ".lo", least: tight(Math.min(n.loe, k)), want: forRows(n.loe)}, {el: ".de", least: tight(Math.min(n.deals, k)), want: forRows(n.deals)}]);
  /* the last two share what is left rather than the first taking it all */
  if (n.loe && n.deals) {
    const lo = $(".lo"), de = $(".de"), room = lo.offsetHeight + de.offsetHeight, a = Math.min(forRows(n.loe), Math.max(room / 2, room - forRows(n.deals)));
    lo.style.height = `${Math.floor(a)}px`;
    de.style.height = `${Math.floor(room - a)}px`;
  }
}

export function layout() {
  if (!A || !$(".lead")) return;
  lead();
  heights();
  note();
  graph();
  assets();
  next();
  bridge($("[data-list=value]"));
  peers();
  listed("loe", A.loe, loeRow, A.failed.exclusivities ? "did not load, reload in a minute" : "none ahead on file");
  listed("deals", A.deals, dealRow, A.failed.deals ? "did not load, reload in a minute" : "none on the ledger");
  latest();
  news();
}

function lead() {
  const c = A.call, l = c.line;
  $(".call").innerHTML = `<div class="top"><button class="w ${c.tone}" data-open="tier"${c.why ? ` title="${esc(c.why)}"` : ""}>${esc(c.word)}</button>${c.value ? `<button class="big" data-open="${c.ours ? "value" : "note"}" title="${esc(c.tip)}">${esc(c.value)}</button>` : ""}
    <p class="say"><b>${esc(l.lead)}${l.move ? `<span class="${c.moveTone}">${esc(l.move)}</span>` : ""}${esc(l.rest)}</b>${c.asks ? ` ${esc(c.asks)}` : ""}</p></div>
    <div class="figs">${A.figures.map((x) => `<${x.go ? `button data-open="${x.go}"` : "div"} title="${esc(x.tip)}"><b class="${x.tone || ""}">${esc(x.v)}</b><span class="el">${esc(x.k)}</span></${x.go ? "button" : "div"}>`).join("")}</div>`;
  $(".lead .src").textContent = A.note.lead ? "" : A.note.source;
}
const paras = () => A.note.paras.map((p, i) => [i === 0 && A.note.lead ? `<b>${esc(A.note.lead)}</b> ` : "", p]);
const whole = () => paras().map(([b, p]) => `<p>${b}${esc(p)}</p>`).join("");
const writeNote = (size, lines, html) => { const el = $(".note"); el.innerHTML = `<div class="tx" style="font-size:max(10.5px,${size}rem);line-height:${lines}">${html}</div>`; return el.firstChild.offsetHeight; };
const noteHeight = () => { writeNote(1, 1.42, whole()); return $(".note").firstChild.offsetHeight; };
/* The note at the largest size that fills its box. Where the smallest does not fit, whole
   sentences go from the end and a link opens the rest. */
function note() {
  const el = $(".note"), all = paras();
  if (stacked()) { el.innerHTML = `<div class="tx">${whole()}</div>`; return; }
  const fits = (size, lines, html) => writeNote(size, lines, html) <= el.clientHeight;
  for (let size = 1.1; size > 0.96; size -= 0.02) if (fits(size, 1.46, whole())) return;
  if (fits(0.96, 1.36, whole())) return;
  const said = all.map(([b, p]) => [b, p.split(/(?<=[.;])(?<!\best\.) (?=[A-Z])/)]);
  let left = said.reduce((n, p) => n + p[1].length, 0);
  while (left > 1) {
    left -= 1;
    let room = left;
    const html = said.map(([b, p]) => { const kept = p.slice(0, Math.max(0, room)); room -= p.length; return kept.length ? `<p>${b}${esc(kept.join(" ").replace(/;$/, "."))}</p>` : ""; }).join("");
    if (fits(0.96, 1.36, html + '<button class="lk m" data-open="note">Read the rest</button>')) return;
  }
}

function graph() {
  const priced = st.view === "price", can = A.sales.years.length > 1;
  const lasts = [2035, 2045].filter((q) => can && q <= A.sales.years[A.sales.years.length - 1] && q > A.sales.years[0] + 3);
  if (can && !lasts.length) lasts.push(A.sales.years[A.sales.years.length - 1]);
  if (!lasts.includes(st.last)) st.last = lasts[lasts.length - 1];
  const seen = shownRows(), got = returns(seen);
  $(".bar0").innerHTML = seg("view", [["price", "Price"], ["sales", "Sales", can ? "" : A.sales.why]], st.view, "What the graph shows")
    + (priced && got ? `<span class="ret n" title="Price only, dividends left out"><b class="${got.own < 0 ? "down" : "up"}">${pct(got.own)}</b>${got.sector == null ? "" : ` <span class="m">sector ${pct(got.sector)}</span>`}</span>` : '<span class="ret"></span>')
    + (priced ? seg("range", spans().map((k) => [k, k]), st.range, "Range") : lasts.length > 1 ? seg("last", lasts.map((q) => [q, `to ${q}`]), st.last, "Years shown") : "")
    + (priced && events().length ? `<button class="all" data-open="events">All ${events().length} events</button>` : "") + `<button class="all" data-go="${priced ? "Price" : "Forecast"}">Bigger graph</button>`;
  const el = $(".plot"), animate = st.fresh && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  st.fresh = false;
  chart = priced ? priceChart(el, {name: A.ticker, rows: seen, events: events(), ours: A.graph.ours, street: A.graph.street, animate})
    : salesChart(el, {name: A.ticker, sales: A.sales, last: st.last, animate});
}
const events = () => A.graph.events;

/* ---- lists ---- */
/* As many whole rows as the box holds under `head` rem of headings, the slack shared. */
function fit(el, count, head = 1.4) {
  const r = rem(), least = 1.38 * r;
  if (stacked()) { el.style.setProperty("--rh", `${1.9 * r}px`); return Math.min(count, 8); }
  const room = el.clientHeight - head * r - 1, n = Math.max(1, Math.min(count, Math.floor(room / least)));
  el.style.setProperty("--rh", `${Math.min(2.2 * r, room / n).toFixed(2)}px`);
  return n;
}
const none = (words) => `<p class="none">${esc(words)}</p>`;
const cell = (v, tip) => (v ? `<span class="r n" title="${esc(tip || "")}">${esc(v)}</span>` : '<span class="r n m">not held</span>');
/** Say how many there are where the panel shows fewer, or what is missing beside the heading. */
function count(cls, all, empty) {
  const b = $(`.${cls} .all`), s = $(`.${cls} .sub`);
  b.hidden = !all;
  b.textContent = `All ${all}`;
  if (s && empty != null) s.textContent = all ? "" : empty;
}
function listed(key, rows, row, empty) {
  const el = $(`[data-list=${key}]`);
  count(key === "loe" ? "lo" : "de", rows.length, empty);
  el.innerHTML = rows.slice(0, rows.length ? fit(el, rows.length, 0) : 0).map(row).join("");
}

/* A filer that reports in kroner or francs has its currency in the heading, not on every row. */
const CODE = /^(\u2212?)([A-Z]{3}) /;
const code = () => { const a = [...A.assets.marketed, ...A.assets.pipeline].find((r) => CODE.test(r.sales?.[0] || r.peak?.[0] || "")); return a ? (a.sales?.[0] || a.peak[0]).match(CODE)?.[2] || "" : ""; };
const bare = (f) => f && [f[0].replace(CODE, "$1"), f[1]];

function assetRow(a, i, kind) {
  const pipe = kind === "pipeline";
  a = {...a, sales: bare(a.sales), peak: bare(a.peak)};
  /* a drug in trials that carries no value of its own says its stage and nothing it cannot */
  if (pipe && A.assets.modelled && !a.peak && /^[A-Za-z]/.test(a.value)) return `<button class="row pipe" data-card="assets/${kind}/${i}"><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="m s">${esc(a.value)}</span><span class="r s m no">not valued</span><span class="m s r el">${esc(a.when)}</span></button>`;
  const sales = a.sales && / ytd$/.test(a.sales[0]) ? `<span class="r n m" title="${esc(a.sales[1])}">${esc(a.sales[0])}</span>` : cell(a.sales?.[0], a.sales?.[1]);
  return `<button class="row ${pipe ? "pipe" : ""}" data-card="assets/${kind}/${i}"><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="b"><i style="width:${a.bar}%"></i></span><span class="r ${a.value.startsWith("\u2212") ? "down" : ""}">${esc(a.value)}</span>${
    pipe ? `<span class="r n" title="${esc(a.odds[1])}">${esc(a.odds[0])}</span>` : sales}${a.peak || A.assets.modelled ? cell(a.peak?.[0], a.peak?.[1]) : "<span></span>"}<span class="m s r el">${esc(a.when)}</span></button>`;
}
const assetHead = (kind, second) => `<div class="row hd ${kind === "pipeline" ? "pipe" : ""}${second ? " second" : ""}"><span class="kd">${kind === "pipeline" ? "Pipeline" : "Marketed"}</span><span></span><span class="r">${kind === "pipeline" && !A.assets.modelled ? "Stage" : esc(A.assets.unit)}</span><span class="r">${kind === "pipeline" ? "Odds" : `${A.assets.year || "Last year"} ${code() || "sales"}`}</span><span class="r">${A.assets.modelled ? `Peak ${code() || "sales"}` : ""}</span><span class="r">${kind === "pipeline" ? "Next readout" : "Protected to"}</span></div>`;
function assets() {
  const el = $("[data-list=assets]"), m = A.assets.marketed, p = A.assets.pipeline, n = m.length + p.length, r = rem();
  count("as", n);
  $(".as .sub").textContent = n && A.assets.modelled ? "$ a share, the pipeline at its odds" : "";
  if (!n) { el.innerHTML = none(A.assets.empty || "No product on sale and no drug in trials is on file."); return; }
  const kinds = [["marketed", m], ["pipeline", p]].filter(([, l]) => l.length), room = fit(el, n, kinds.length > 1 ? 3.4 : 1.4);
  /* half each, and what one kind does not need goes to the other */
  const half = Math.ceil(room / 2), first = kinds.length < 2 ? room : Math.min(m.length, Math.max(half, room - p.length));
  el.innerHTML = kinds.map(([k, l], j) => assetHead(k, j > 0) + l.slice(0, j ? room - first : first).map((a, i) => assetRow(a, i, k)).join("")).join("");
  if (kinds.length < 2) filled(el, l1(kinds), kinds[0][1][0].card);
}
const l1 = (kinds) => kinds[0][1].length;

/* One drug or one readout would leave its panel empty, so the first one's own card fills it. */
function filled(el, shown, html) {
  if (shown > 2 || stacked() || el.clientHeight < 12 * rem()) return;
  el.insertAdjacentHTML("beforeend", `<div class="inl">${html}</div>`);
  const box = el.lastChild;
  while (el.scrollHeight > el.clientHeight + 1) {
    const deep = box.querySelector(".dq-dl > :last-child"), last = deep || box.querySelector(".dq")?.lastElementChild;
    if (!last) { box.remove(); return; }
    const up = last.parentElement;
    last.remove();
    if (up.matches(".dq-dl") && !up.children.length) { up.previousElementSibling?.matches(".dq-h") && up.previousElementSibling.remove(); up.remove(); }
  }
}

/* The next thirteen months as a strip: a block a readout, coloured by what it is about. A
   month pressed starts the list there. */
const AHEAD = 13;
const kindOf = (r) => (r.stage === "FDA" || r.stage === "decision" ? "fda" : r.pipeline ? "pipe" : "mk");
const monthOf = (r) => (r.date.length >= 7 ? r.date.slice(0, 7) : "");
function months() {
  const [y, m] = (rows.length ? rows[rows.length - 1][0] : A.next[0].date).split("-").map(Number);
  return Array.from({length: AHEAD}, (_, i) => { const q = m - 1 + i; return [`${y + Math.floor(q / 12)}-${String((q % 12) + 1).padStart(2, "0")}`, C.MONTHS[q % 12], q % 12 === 0 || !i ? y + Math.floor(q / 12) : ""]; });
}
function rail() {
  const all = months(), last = all[AHEAD - 1][0], later = A.next.filter((r) => (monthOf(r) || r.date) > last).length;
  const cell = (key, words, list, tip) => `<button data-set="from" data-v="${key}" aria-pressed="${st.from === key}" ${list.length ? "" : "disabled"} title="${tip}"><span class="dots2">${list.slice(0, 8).map((r) => `<i class="${kindOf(r)}"></i>`).join("")}</span><span class="mth">${words}</span></button>`;
  const cells = all.map(([k, words, y]) => { const list = A.next.filter((r) => monthOf(r) === k); return cell(k, words, list, `${list.length || "Nothing"} due in ${dayWords(k)}`); });
  return `<div class="rail2">${cells.join("")}<span class="later m s">${later ? `${later} later` : ""}</span></div>`;
}
const keys = () => `<span class="keys m s">${[["mk", "marketed"], ["pipe", "pipeline"], ["fda", "FDA"]].filter(([k]) => A.next.some((r) => kindOf(r) === k)).map(([k, w]) => `<span><i class="${k}"></i>${w}</span>`).join("")}</span>`;

let widest = 1;
const nextRow = (r, i, same) => {
  const lead = `<span class="s n mo ${same ? "same" : "m"}">${esc(r.when)}</span><span class="chip ${kindOf(r)}">${esc(r.stage === "readout" ? "Data" : r.stage === "decision" ? "FDA" : r.stage || "Data")}</span><span class="el study" title="${esc([r.name, r.what].filter(Boolean).join(", "))}"><b>${esc(r.name)}</b>${r.what ? ` <span class="m">${esc(r.what)}</span>` : ""}</span>`;
  if (r.up == null) return `<button class="row plain" data-card="next/${i}">${lead}</button>`;
  const w = (v) => (Math.abs(v) / widest).toFixed(3), words = (v) => Math.abs(v) < 0.005 ? "&lt;0.01" : (v > 0 ? "+" : "") + num(v, Math.abs(v) < 0.095 ? 2 : Math.abs(v) < 100 ? 1 : 0);
  return `<button class="row" data-card="next/${i}">${lead}<span class="bar"><i class="l" style="--w:${w(r.down)}"></i><i class="g" style="--w:${w(r.up)}"></i><span class="a" style="--w:${w(r.down)}">${words(r.down)}</span><span class="z" style="--w:${w(r.up)}">${words(r.up)}</span></span><span class="r s od" title="${esc(r.oddsTip)}">${esc(r.odds)}</span></button>`;
};
/* A month is written once and stands for the rows under it. */
const nextRows = (show) => show.map(([r, i], k) => nextRow(r, i, k > 0 && show[k - 1][0].when === r.when)).join("");
const nextHead = '<div class="row hd"><span>Due</span><span>Stage</span><span>Drug and disease</span><span class="bar"><span class="a" style="--w:0">fails</span><span class="z" style="--w:0">works</span></span><span class="r od">Odds</span></div>';
function next() {
  const el = $("[data-list=next]"), list = A.next.map((r, i) => [r, i]), priced = list.filter(([r]) => r.up != null);
  count("nx", list.length);
  $(".nx .sub").innerHTML = (priced.length > 1 ? seg("next", [["date", "Soonest"], ["size", "Biggest"]], st.next, "Order") : "") + (list.length && !stacked() ? keys() : "");
  if ($(".nx .sub").scrollWidth > $(".nx .sub").clientWidth) $(".nx .keys")?.remove();
  if (!list.length) { el.innerHTML = none(A.nextFailed || "No dated readout or decision is on file."); return; }
  const size = ([r]) => r.up - r.down;
  let show = list;
  if (st.from) show = list.filter(([r]) => r.date.slice(0, 7) >= st.from);
  else if (st.next === "size" && priced.length) show = [...priced].sort((p, q) => size(q) - size(p)).concat(list.filter(([r]) => r.up == null));
  const strip = stacked() ? "" : rail(), has = (rs) => rs.some(([r]) => r.up != null);
  show = show.slice(0, fit(el, show.length, (strip ? RAIL : 0) + (has(show) ? 1.4 : 0)));
  widest = Math.max(1e-9, ...show.filter(([r]) => r.up != null).flatMap(([r]) => [r.up, -r.down]));
  el.innerHTML = strip + (has(show) ? nextHead : "") + nextRows(show);
  filled(el, show.length, show[0][0].card);
}

/* ---- peers, expiries, deals and news ---- */
const peerDots = (p) => {
  const all = [...p.peers.map((q) => q[1]), p.value], spread = Math.max(...all) - Math.min(...all) || Math.abs(all[0]) || 1;
  const lo = Math.min(...all) - spread * 0.05, x = (v) => { const q = (v - lo) / (spread * 1.1); return (4 + (p.lower ? 1 - q : q) * 92).toFixed(1); };
  return `<svg class="dots" viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true"><line x1="2" x2="98" y1="8" y2="8" stroke="var(--rule2)" vector-effect="non-scaling-stroke"/>${p.peers.map((q) => `<path class="d" d="M${x(q[1])} 8h0"/>`).join("")}<path class="me ${p.tone === "neutral" ? "" : p.tone}" d="M${x(p.value)} 8h0"/></svg>`;
};
const peerRow = (p) => `<div class="row" title="${esc(p.full)}, ${esc(p.place)}. Right is better. Each dot is a company."><span class="el">${esc(p.label)}</span>${peerDots(p)}<span class="r n">${esc(p.text)}</span><span class="s el ${p.tone === "neutral" ? "m" : p.tone}">${esc(p.place.replace(/ of \d+$/, ""))}</span></div>`;
const loeRow = (r, i) => `<button class="row" data-card="loe/${i}"><span class="s n mo ${r.soon ? "down" : "m"}">${esc(r.when)}</span><span class="name el">${esc(r.name)}</span><span class="m s r n">${esc(r.share)}</span><span class="r">${esc(r.value)}</span></button>`;
const loeHead = () => `<div class="row hd"><span>Protected to</span><span>Product</span><span class="r">Of revenue</span><span class="r n">${A.assets.modelled ? "$ a share" : ""}</span></div>`;
const dealRow = (r, i) => `<button class="row" data-card="deals/${i}" title="${esc(r.tip)}"><span class="s n mo ${r.open ? "flag" : "m"}">${esc(r.when.replace(/^\d+ (?=[A-Z])/, ""))}</span><span class="name el">${esc(r.name.replace(/,? (Inc\.?|Ltd\.?|AG|plc|Limited|Corp\.?|Corporation)$/, ""))}</span><span class="b">${r.bar.map(([k, w]) => `<i class="${k}" style="width:${w}%"></i>`).join("")}</span><span class="r n">${esc(r.value)}</span></button>`;
/* A story: what kind it is, its day, who says so and what the shares did that day. */
const newsMeta = (r) => { const m = r.date && !r.diary ? movedOn(r.date) : null; return `<span class="k ${r.tone}">${esc(r.kind)}</span><span class="m">${esc(r.when.replace(/ \d{4}$/, ""))}</span><span class="m el">${esc(r.from === "Pulse" ? "Pulse (AI summary)" : r.from)}${r.also.length ? `, and ${r.also.length} more` : ""}</span>${m == null ? "" : `<span class="mv ${m < 0 ? "down" : "up"}" title="The shares that day, or at the next session">${pct(m)}</span>`}`; };
const linked = (r, cls, inner) => (r.url ? `<a class="${cls}" href="${esc(r.url)}" target="_blank" rel="noopener" title="${esc(r.title)}">${inner}</a>` : `<div class="${cls}" title="${esc(r.title)}">${inner}</div>`);
const newsCard = (r) => linked(r, "story", `<span class="meta s">${newsMeta(r)}</span><span class="hl2">${esc(r.title)}</span>`);
const newsRow = (r) => newsCard(r) + r.also.map((q) => linked(q, "again s", `<span class="m">${esc(q.from)}</span> <span>${esc(q.title)}</span>`)).join("");
const eventRow = (e, i, long = true) => { const m = movedOn(e.date), y = rows.length ? rows[rows.length - 1][0].slice(0, 4) : ""; return `<button class="row" data-event="${i}"${long ? ` data-link="${esc(e.url || "")}"` : ""}><span class="m s n mo">${long ? dayWords(e.date) : e.date.slice(0, 4) === y ? dayWords(e.date, false) : dayWords(e.date.slice(0, 7))}</span><i style="background:${EVENTS[e.kind][0]}"></i><span class="${long ? "" : "el"}">${esc(e.label)}</span><span class="r n ${long ? (m < 0 ? "down" : "up") : "m"}">${m == null ? "" : `${pct(m)}`}</span></button>`; };

function peers() {
  const el = $("[data-list=peers]"), all = A.peers.rows, r = rem();
  $(".pe h2").textContent = A.peers.title.split(", ")[0];
  count("pe", all.length, A.peersFailed ? `did not load: ${A.peersFailed}` : "no comparison on file");
  if (all.length) $(".pe .sub").textContent = A.peers.title.split(", ").slice(1).join(", ").replace(" overall", "");
  if (!all.length) { el.innerHTML = ""; return; }
  const names = [...new Set(all.map((p) => p.group))], grouped = stacked() || el.clientHeight >= (names.length * 1.25 + all.length * 1.38) * r;
  const n = grouped ? all.length : fit(el, all.length, 0);
  if (grouped && !stacked()) el.style.setProperty("--rh", `${Math.min(2.3 * r, (el.clientHeight - names.length * 1.25 * r - 1) / all.length).toFixed(2)}px`);
  el.innerHTML = grouped ? names.map((g) => `<div class="row hd one">${esc(g)}</div>` + all.filter((p) => p.group === g).map(peerRow).join("")).join("") : all.slice(0, n).map(peerRow).join("");
}
function latest() {
  if ($(".ev").hidden) return;
  const el = $("[data-list=events]"), all = events().map((e, i) => [e, i]).reverse();
  count("ev", all.length);
  $(".ev .sub").textContent = "with the shares\u2019 move";
  el.innerHTML = all.slice(0, fit(el, all.length, 0)).map(([e, i]) => eventRow(e, i, false)).join("");
}
function news() {
  const el = $("[data-list=news]"), across = innerWidth >= 1650 ? 5 : 4, told = A.news.filter((r) => !r.diary), show = (told.length ? told : A.news).slice(0, stacked() ? 4 : across);
  $(".strip .all").textContent = A.news.length ? `All ${A.news.length}` : "";
  el.style.setProperty("--n", Math.max(show.length, 1));
  el.innerHTML = show.length ? show.map(newsCard).join("") : none("The news did not load. Reload in a minute.");
}
const SHORT = {Marketed: "Mktd", Pipeline: "Pipe", Research: "Rsch", "To date": "Date", "Before debt": "EV", Today: "Now", "1 year": "1 yr", "12 mths": "12m"};
function bridge(el) {
  const v = A.value, r = rem();
  $(".vl h2").textContent = v.end ? `Where ${v.end} comes from` : "Where the value comes from";
  $(".vl .sub").innerHTML = v.bars.length ? `$ a share${v.price == null ? "" : `, <span class="flag">price ${num(v.price, v.price < 100 ? 2 : 0)} dashed</span>`}` : "";
  count("vl", v.steps.length);
  $(".vl .all").textContent = "Every step";
  if (!v.bars.length) { el.innerHTML = none(`No bridge: ${v.why}.`) + A.expects.map((x) => `<p class="exp"><b>${esc(x[0])}</b> <span class="m">${esc(x[1])}</span></p>`).join(""); return; }
  const W = el.clientWidth, H = stacked() ? 260 : el.clientHeight, n = v.bars.length, bw = W / n, top = 1.5 * r, foot = 1.7 * r;
  let run = 0;
  const bars = v.bars.map((b) => { const from = b.end ? 0 : run, to = b.end ? b.value : run + b.value; run = to; return {...b, from, to}; });
  const ends = bars.flatMap((b) => [b.from, b.to]), tall = Math.max(...ends), far = v.price > 1.6 * tall && tall > 0;
  const hi = Math.max(tall, far || v.price == null ? 0 : v.price) * 1.04 || 1, lo = Math.min(0, ...ends) * 1.1;
  const y = (q) => top + ((hi - q) / (hi - lo)) * (H - top - foot), places = Math.max(Math.abs(hi), Math.abs(lo)) < 20 ? 1 : 0;
  let o = lo < 0 ? `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="var(--rule2)"/>` : "";
  if (v.price != null) o += far ? `<text class="fl" x="0" y="${0.9 * r}">price above the chart</text>` : `<line x1="0" x2="${W}" y1="${y(v.price)}" y2="${y(v.price)}" stroke="var(--flag)" stroke-dasharray="3 4"/>`;
  bars.forEach((b, i) => {
    const t = y(Math.max(b.from, b.to)), h = Math.max(2.5, Math.abs(y(b.from) - y(b.to))), mid = i * bw + bw / 2;
    const c = b.end ? "#62757D" : b.value < 0 ? "var(--down)" : b.kind === "pipeline" ? "var(--pipe)" : "var(--up)";
    o += `<rect x="${i * bw + bw * 0.12}" y="${t}" width="${bw * 0.76}" height="${h}" rx="3" fill="${c}"/><text class="hl ${b.end ? "tb" : b.value < 0 ? "dn" : b.kind === "pipeline" ? "pp" : "gn"}" x="${mid}" y="${t - 6}" text-anchor="middle">${num(b.value, places)}</text><text x="${mid}" y="${H - 5}" text-anchor="middle" class="lb ${b.end ? "tb" : ""}">${bw < b.label.length * 0.4 * r ? SHORT[b.label] || b.label : b.label}</text>`;
  });
  el.innerHTML = `<button class="chartb" data-open="value" aria-label="How the value adds up"><svg width="${W}" height="${H}" role="img" aria-label="${esc(bars.map((b) => `${b.label} ${num(b.value, 2)}`).join(", "))}">${o}</svg></button>`;
}

/* ---- the side panel ---- */
const sentence = (t) => `${t[0].toUpperCase()}${t.slice(1)}${/[.!?]$/.test(t) ? "" : "."}`;
const list = (title, sub, body, cls = "") => `<h2>${title}</h2>${sub ? `<p class="m sub">${sub}</p>` : ""}<div class="full ${cls}">${body}</div>`;
const pair = (k, v, tip) => `<div class="row pair"${tip ? ` title="${esc(tip)}"` : ""}><span class="m">${esc(k)}</span><span class="r">${esc(v)}</span></div>`;
function openNote() {
  drawer(`<h2>Morning note</h2><p class="m sub">${esc(A.note.source)}</p><div class="read">${paras().map(([b, p]) => `<p>${b}${esc(p)}</p>`).join("")}</div>
    <p class="acts"><button class="btn" data-do="note">${asked === "note" ? "Writing the note" : "Rewrite note"}</button><button class="btn" data-do="sheet">${asked === "sheet" ? "Writing the tearsheet" : "Tearsheet"}</button></p><p class="m" role="status">${esc(A.said)}</p>
    <h3>All figures</h3>${A.note.figures.map(([k, v, tip]) => pair(k[0].toUpperCase() + k.slice(1), v, tip)).join("")}`);
  st.open = "note";
}
const OPEN = {
  note: openNote,
  tier() {
    const t = A.tier, c = {A: "var(--text)", B: "#A9C4C9", D: "#7E9098", C: "var(--flag)", E: "#7A6236"};
    drawer(`<h2>${esc(t.label || "How far to trust this value")}</h2><p class="read">${esc(t.label ? `Graded ${t.label} in the model audit${t.audit ? ` of ${dayWords(t.audit)}` : ""}: ${t.grade}.` : A.call.why || "No value of ours is on file, so there is nothing to grade.")}</p>${A.call.why && t.label ? `<h3>${A.call.word === "Not rated" ? "Why it is not rated" : "What the call rests on"}</h3><p>${esc(sentence(A.call.why))}</p>` : ""}${t.setBy.length ? `<h3>What sets each dollar of value</h3><div class="mix">${t.setBy.map((s) => `<i style="flex:${s.share};background:${c[s.k]}"></i>`).join("")}</div>${t.setBy.map((s) => `<div class="row pair"><span><i class="key" style="background:${c[s.k]}"></i>${esc(s.name)}</span><span class="r">${num(s.share * 100, 0)}%</span></div>`).join("")}` : ""}`);
  },
  value() {
    if (!A.value.steps.length) return drawer(list("Where the value comes from", "", none(`${A.value.why}.`)));
    drawer(list(`Where ${A.value.end} comes from`, "$ a share, from what is sold today to the value in twelve months.", A.value.steps.map((s) => `<div class="step ${s.end ? "eq" : ""}"><div class="row pair"><span>${esc(s.label)}</span><span class="r">${esc(s.value)}</span></div>${s.tip ? `<p class="m s">${esc(s.tip)}.</p>` : ""}</div>`).join("")) + (A.value.price == null ? "" : pair("The price", num(A.value.price))));
  },
  assets() {
    drawer(list("Key assets", A.assets.modelled ? "$ a share. A pipeline drug is counted at the odds shown." : "Each product\u2019s share of revenue.", ["marketed", "pipeline"].filter((k) => A.assets[k].length).map((k) => `<h3>${k === "marketed" ? "Marketed" : "Pipeline"}</h3>${assetHead(k)}${A.assets[k].map((a, i) => assetRow(a, i, k)).join("")}`).join(""), "as"));
  },
  next() {
    widest = Math.max(1e-9, ...A.next.filter((r) => r.up != null).flatMap((r) => [r.up, -r.down]));
    drawer(list("Readouts and decisions", "Soonest first. The bars are $ a share if it fails and if it works. Most dates are registry estimates.", nextRows(A.next.map((r, i) => [r, i])), "nx"));
  },
  events() { drawer(list("Events", "Newest first, with the share price\u2019s move that day or at the next session.", events().map((e, i) => eventRow(e, i, true)).reverse().join(""), "t-events")); },
  loe() { drawer(list("Loss of exclusivity", "Soonest first.", loeHead() + A.loe.map(loeRow).join(""), "t-loe")); },
  deals() {
    drawer(list("Deals", "Newest first. Solid is paid, outline is still to pay at most, grey is not split on the ledger, gold has not closed.", A.deals.map(dealRow).join(""), "t-deals")
      + (A.china.length ? `<h3>With a Chinese party</h3><p class="m sub">In the company\u2019s own words. Which way the rights went is not claimed.</p>${A.china.map((d) => `<p><span class="m">${esc(d.when)}, ${esc(d.what)}</span><br>${esc(d.quote)}</p>`).join("")}` : ""));
  },
  news() { drawer(list("News", "Newest first. The company\u2019s own releases and filings, FDA, and the daily pulse, an AI summary of the trade press, where it names the company.", A.news.slice(0, 60).map(newsRow).join(""), "news")); },
  peers() { drawer(list(esc(A.peers.title), "Each dot is a company and right is better.", A.peers.rows.map(peerRow).join(""), "t-peers")); },
};

/* ---- clicks ---- */
/* The app's own tabs are the host's; one is opened as a reader would open it. */
function goTo(name) {
  try { [...window.parent.document.querySelectorAll('[role="tab"]')].find((t) => t.textContent.trim() === name)?.click(); } catch (e) { /* another origin */ }
}
function card(path) {
  const parts = path.split("/"), row = parts[0] === "assets" ? A.assets[parts[1]][+parts[2]] : A[parts[0]][+parts[1]];
  st.open = "card";
  drawer(`<h2>${esc(row.name)}</h2>${row.card}`);
}
function click(e) {
  const b = e.target.closest("button, a");
  if (!b) return;
  const d = b.dataset;
  if (d.set) {
    st[d.set] = d.set === "last" ? +d.v : d.v;
    if (d.set === "from" && b.getAttribute("aria-pressed") === "true") st.from = "";
    if (d.set === "next") st.from = "";
    if (d.set === "next" || d.set === "from") next(); else { st.fresh = true; graph(); }
  }
  else if (d.open) { st.open = d.open; OPEN[d.open](); }
  else if (d.card) card(d.card);
  else if (d.go) goTo(d.go);
  else if (d.do && !asked) { asked = d.do; A.said = ""; openNote(); say({want: d.do}); }
  else if (d.link) window.open(d.link, "_blank", "noopener");
  else if (d.event && stacked()) { const u = events()[+d.event].url; if (u) window.open(u, "_blank", "noopener"); }
}
