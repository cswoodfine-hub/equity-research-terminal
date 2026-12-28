// Key insights: the company on one screen. The call and the morning note, the price beside
// them, the assets, what comes next, and one panel of tabs. Every list shows the rows its
// panel has room for and the rest open in the side panel, so the page never scrolls.
import * as C from "./core.js";
import {EVENTS} from "./events.js";
import {$, drawer, rem, say, seg, stacked} from "./frame.js";
import {priceChart, salesChart} from "./smallcharts.js";

const {dayWords, esc, num, pct, returns} = C;
let A = null, rows = [], chart = null, asked = "";
const st = {view: "price", range: "1Y", last: 2045, assets: "marketed", next: "size", tab: "events", fresh: true};
const TABS = [["events", "Events"], ["value", "Value"], ["peers", "Peers"], ["loe", "Exclusivity"], ["deals", "Deals"], ["news", "News"]];
const SPANS = {"3M": 92, "1Y": 366, "5Y": 1827, "10Y": 3653};

/* ---- data ---- */
export function render(args) {
  const first = !A || A.ticker !== args.ticker;
  A = args;
  const near = C.withSector(A.graph.daily.map(([d, c]) => ({d, c})), A.graph.sector);
  rows = near.map((b) => [b.d, b.c, b.s]);
  if (first) {
    st.assets = A.assets.marketed.length ? "marketed" : "pipeline";
    st.next = A.next.some((r) => r.up != null) ? "size" : "date";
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
const panel = (cls, title, list, more = "") => `<section class="p ${cls}"><div class="h"><h2>${title}</h2><span class="pick"></span><button class="all" data-open="${list}">${more}</button></div><div class="fill" data-list="${list}"></div></section>`;
function page() {
  $("#page").className = "insights";
  $("#page").innerHTML = `<section class="p lead"><div class="call"></div><div class="h"><h2>Morning note</h2><span class="m s src el"></span><button class="all" data-open="note">All figures</button></div><div class="fill note"></div></section>
    <section class="p graph"><div class="bar0"></div><div class="plot"></div></section>
    ${panel("as", "Key assets", "assets")}${panel("nx", "What comes next", "next")}
    <section class="p side"><div class="h tabs" role="tablist"></div><div class="fill" data-list="side"></div><button class="all foot"></button></section>`;
  const el = $("#page");
  el.onclick = click;
  $("#drawer").onclick = click;
  el.onpointerover = (e) => { const b = e.target.closest("[data-event]"); if (b && st.view === "price") chart?.show(events()[+b.dataset.event]); };
  el.onpointerout = (e) => { if (e.target.closest("[data-event]")) chart?.clear(); };
}

export function layout() {
  if (!A || !$(".lead")) return;
  lead();
  graph();
  assets();
  next();
  side();
}

function lead() {
  const c = A.call, l = c.line;
  $(".call").innerHTML = `<div class="top"><button class="w ${c.tone}" data-open="tier"${c.why ? ` title="${esc(c.why)}"` : ""}>${esc(c.word)}</button>${c.value ? `<button class="big" data-open="${c.ours ? "value" : "note"}" title="${esc(c.tip)}">${esc(c.value)}</button>` : ""}
    <p class="say"><b>${esc(l.lead)}${l.move ? `<span class="${c.moveTone}">${esc(l.move)}</span>` : ""}${esc(l.rest)}</b>${c.asks ? `<br>${esc(c.asks)}` : ""}</p></div>
    <div class="six">${A.six.map((x) => `<${x.go ? `button data-open="${x.go}"` : "div"} title="${esc(x.tip)}"><b class="${x.tone || ""}">${esc(x.v)}</b><span>${esc(x.k)}</span></${x.go ? "button" : "div"}>`).join("")}</div>`;
  $(".lead .src").textContent = A.note.lead ? "" : A.note.source;
  note();
}
const paras = () => A.note.paras.map((p, i) => [i === 0 && A.note.lead ? `<b>${esc(A.note.lead)}</b> ` : "", p]);
/* The note at the largest size that fits. Where the smallest does not, whole sentences go
   from the end and a link opens the rest. */
function note() {
  const el = $(".note"), all = paras();
  if (stacked()) { el.innerHTML = `<div class="tx">${all.map(([b, p]) => `<p>${b}${esc(p)}</p>`).join("")}</div>`; return; }
  const write = (size, lines, html) => { el.innerHTML = `<div class="tx" style="font-size:max(12px,${size}rem);line-height:${lines}">${html}</div>`; return el.firstChild.offsetHeight <= el.clientHeight; };
  const whole = all.map(([b, p]) => `<p>${b}${esc(p)}</p>`).join("");
  for (let size = 1.14; size > 0.85; size -= 0.03) if (write(size, 1.52, whole)) return;
  if (write(0.86, 1.42, whole)) return;
  const said = all.map(([b, p]) => [b, p.split(/(?<=[.;])(?<!\best\.) (?=[A-Z])/)]);
  let left = said.reduce((n, p) => n + p[1].length, 0);
  while (left > 1) {
    left -= 1;
    let room = left;
    const html = said.map(([b, p]) => { const kept = p.slice(0, Math.max(0, room)); room -= p.length; return kept.length ? `<p>${b}${esc(kept.join(" ").replace(/;$/, "."))}</p>` : ""; }).join("");
    if (write(0.86, 1.42, html + '<button class="lk m" data-open="note">Read the rest</button>')) return;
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
    + `<button class="all" data-go="${priced ? "Price" : "Forecast"}">Bigger graph</button>`;
  const el = $(".plot"), animate = st.fresh && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  st.fresh = false;
  chart = priced ? priceChart(el, {name: A.ticker, rows: seen, events: events(), ours: A.graph.ours, street: A.graph.street, animate})
    : salesChart(el, {name: A.ticker, sales: A.sales, last: st.last, animate});
}
const events = () => A.graph.events;

/* ---- lists ---- */
/* As many whole rows as the box holds, the slack shared among them. */
function fit(el, count, head = 1.6) {
  const r = rem(), least = Math.max(1.86 * r, 23);
  if (stacked()) { el.style.setProperty("--rh", `${2.1 * r}px`); return Math.min(count, 8); }
  const room = el.clientHeight - head * r - 2, n = Math.max(1, Math.min(count, Math.floor(room / least)));
  el.style.setProperty("--rh", `${Math.min(2.5 * r, room / n)}px`);
  return n;
}
/* Rows of uneven height: drop from the end until they fit. */
function trim(el) { if (!stacked()) while (el.scrollHeight > el.clientHeight + 1 && el.children.length > 1) el.lastChild.remove(); }
const none = (words) => `<p class="none">${esc(words)}</p>`;
const cell = (v, tip) => (v ? `<span class="r n" title="${esc(tip || "")}">${esc(v)}</span>` : '<span class="r n m">not held</span>');

/* A filer that reports in kroner or francs has its currency in the heading, not on every row. */
const CODE = /^(\u2212?)([A-Z]{3}) /;
const code = () => { const a = [...A.assets.marketed, ...A.assets.pipeline].find((r) => CODE.test(r.sales?.[0] || r.peak?.[0] || "")); return a ? (a.sales?.[0] || a.peak[0]).match(CODE)?.[2] || "" : ""; };
const bare = (f) => f && [f[0].replace(CODE, "$1"), f[1]];

function assetRow(a, i, kind) {
  const pipe = kind === "pipeline";
  a = {...a, sales: bare(a.sales), peak: bare(a.peak)};
  /* a drug in trials that carries no value of its own says its stage and nothing it cannot */
  if (pipe && A.assets.modelled && !a.peak && /^[A-Za-z]/.test(a.value)) return `<button class="row pipe" data-card="assets/${kind}/${i}"><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="m s">${esc(a.value)}</span><span></span><span></span><span class="r s m">not valued</span><span class="m s r el">${esc(a.when)}</span></button>`;
  const sales = a.sales && / ytd$/.test(a.sales[0]) ? `<span class="r n m" title="${esc(a.sales[1])}">${esc(a.sales[0])}</span>` : cell(a.sales?.[0], a.sales?.[1]);
  return `<button class="row ${pipe ? "pipe" : ""}" data-card="assets/${kind}/${i}"><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="b"><i style="width:${a.bar}%"></i></span><span class="r ${a.value.startsWith("\u2212") ? "down" : ""}">${esc(a.value)}</span>${
    pipe ? `<span class="r n" title="${esc(a.odds[1])}">${esc(a.odds[0])}</span>` : sales}${a.peak || A.assets.modelled ? cell(a.peak?.[0], a.peak?.[1]) : "<span></span>"}<span class="m s r el">${esc(a.when)}</span></button>`;
}
const assetHead = (kind, second) => `<div class="row hd ${kind === "pipeline" ? "pipe" : ""}${second ? " second" : ""}"><span>${second ? (kind === "pipeline" ? "Pipeline" : "Marketed") : ""}</span><span></span><span class="r">${kind === "pipeline" && !A.assets.modelled ? "Stage" : esc(A.assets.unit)}</span><span class="r">${kind === "pipeline" ? "Odds" : `${A.assets.year || "Last year"} ${code() || "sales"}`}</span><span class="r">${A.assets.modelled ? `Peak ${code() || "sales"}` : ""}</span><span class="r">${kind === "pipeline" ? "Next readout" : "Protected to"}</span></div>`;
function assets() {
  const el = $("[data-list=assets]"), list = A.assets[st.assets], n = A.assets.marketed.length + A.assets.pipeline.length;
  $(".as .pick").innerHTML = seg("assets", [["marketed", "Marketed"], ["pipeline", "Pipeline"]], st.assets, "Which assets");
  const all = $(".as .all");
  all.hidden = !n;
  all.textContent = `All ${n}`;
  if (!list.length) { el.innerHTML = none(A.assets.empty || (st.assets === "marketed" ? "No product on sale is on file." : "No drug in trials is on file.")); return; }
  /* a short list leaves room, and the other kind takes it under its own headings */
  const other = st.assets === "marketed" ? "pipeline" : "marketed", spare = A.assets[other];
  const r = rem(), room = stacked() ? 0 : Math.floor((el.clientHeight - 3.9 * r) / Math.max(1.86 * r, 23)) - list.length;
  const rest = room >= 2 ? spare.slice(0, room) : [];
  const n1 = rest.length ? list.length : fit(el, list.length);
  if (rest.length) fit(el, list.length + rest.length, 3.9);
  el.innerHTML = assetHead(st.assets) + list.slice(0, n1).map((a, i) => assetRow(a, i, st.assets)).join("")
    + (rest.length ? assetHead(other, true) + rest.map((a, i) => assetRow(a, i, other)).join("") : "");
  if (!rest.length) filled(el, n1, list[0].card);
}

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

let widest = 1;
const nextRow = (r, i) => {
  const lead = `<span class="m s n">${esc(r.when)}</span><span class="el" title="${esc(r.name)}"><span class="name">${esc(r.name)}</span> <span class="m s ph">${esc(r.stage)}</span></span>`;
  if (r.up == null) return `<button class="row two ${r.pipeline ? "pipe" : ""}" data-card="next/${i}">${lead}<span class="m s el">${esc(r.what)}</span></button>`;
  const w = (v) => (Math.abs(v) / widest).toFixed(3), words = (v) => Math.abs(v) < 0.005 ? "&lt;0.01" : (v > 0 ? "+" : "") + num(v, Math.abs(v) < 0.095 ? 2 : Math.abs(v) < 100 ? 1 : 0);
  return `<button class="row ${r.pipeline ? "pipe" : ""}" data-card="next/${i}">${lead}<span class="bar"><i class="l" style="--w:${w(r.down)}"></i><i class="g" style="--w:${w(r.up)}"></i><span class="a" style="--w:${w(r.down)}">${words(r.down)}</span><span class="z" style="--w:${w(r.up)}">${words(r.up)}</span></span><span class="r s od" title="${esc(r.oddsTip)}">${esc(r.odds)}</span></button>`;
};
const nextHead = '<div class="row hd"><span>Due</span><span>Readout</span><span class="bar"><span class="a" style="--w:0">fails</span><span class="z" style="--w:0">works</span></span><span class="r od">Odds</span></div>';
function next() {
  const el = $("[data-list=next]"), list = A.next.map((r, i) => [r, i]), priced = list.filter(([r]) => r.up != null);
  $(".nx .pick").innerHTML = priced.length ? seg("next", [["size", "Biggest"], ["date", "Soonest"]], st.next, "Order") : "";
  const all = $(".nx .all");
  all.hidden = !list.length;
  all.textContent = `All ${list.length}`;
  if (!list.length) { el.innerHTML = none(A.nextFailed || "No dated readout or decision is on file."); return; }
  const size = ([r]) => r.up - r.down;
  let show = list;
  if (st.next === "size" && priced.length) show = [...priced].sort((p, q) => size(q) - size(p)).concat(list.filter(([r]) => r.up == null));
  show = show.slice(0, fit(el, show.length));
  widest = Math.max(1e-9, ...show.filter(([r]) => r.up != null).flatMap(([r]) => [r.up, -r.down]));
  el.innerHTML = (show.some(([r]) => r.up != null) ? nextHead : '<div class="row hd two"><span>Due</span><span>Readout</span><span></span></div>') + show.map(([r, i]) => nextRow(r, i)).join("");
  filled(el, show.length, show[0][0].card);
}

/* ---- the panel of tabs ---- */
const peerDots = (p) => {
  const all = [...p.peers.map((q) => q[1]), p.value], spread = Math.max(...all) - Math.min(...all) || Math.abs(all[0]) || 1;
  const lo = Math.min(...all) - spread * 0.05, x = (v) => { const q = (v - lo) / (spread * 1.1); return (4 + (p.lower ? 1 - q : q) * 92).toFixed(1); };
  return `<svg class="dots" viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true"><line x1="2" x2="98" y1="8" y2="8" stroke="var(--rule2)" vector-effect="non-scaling-stroke"/>${p.peers.map((q) => `<path class="d" d="M${x(q[1])} 8h0"/>`).join("")}<path class="me ${p.tone === "neutral" ? "" : p.tone}" d="M${x(p.value)} 8h0"/></svg>`;
};
const peerRow = (p) => `<div class="row" title="${esc(p.full)}, ${esc(p.place)}. Right is better. Each dot is a company."><span class="el">${esc(p.label)}</span>${peerDots(p)}<span class="r n">${esc(p.text)}</span><span class="s el ${p.tone === "neutral" ? "m" : p.tone}">${esc(p.place.replace(/ of \d+$/, ""))}</span></div>`;
const loeRow = (r, i) => `<button class="row" data-card="loe/${i}"><span class="s n ${r.soon ? "down" : "m"}">${esc(r.when)}</span><span class="name el">${esc(r.name)}</span><span class="m s r n">${esc(r.share)}</span><span class="r">${esc(r.value)}</span></button>`;
const loeHead = () => `<div class="row hd"><span>Protected to</span><span>Product</span><span class="r">Of revenue</span><span class="r n">${A.assets.modelled ? "$ a share" : ""}</span></div>`;
const dealRow = (r, i) => `<button class="row" data-card="deals/${i}" title="${esc(r.tip)}"><span class="s n ${r.open ? "flag" : "m"}">${esc(r.when.replace(/^\d+ (?=[A-Z])/, ""))}</span><span class="name el">${esc(r.name.replace(/,? (Inc\.?|Ltd\.?|AG|plc|Limited|Corp\.?|Corporation)$/, ""))}</span><span class="b">${r.bar.map(([k, w]) => `<i class="${k}" style="width:${w}%"></i>`).join("")}</span><span class="r n">${esc(r.value)}</span></button>`;
const newsRow = (r) => (r.url ? `<a class="row" href="${esc(r.url)}" target="_blank" rel="noopener">` : '<div class="row">') + `<span class="m s n">${esc(r.when.replace(/ \d{4}$/, ""))}</span><span>${esc(r.title)}</span>` + (r.url ? "</a>" : "</div>");
const eventRow = (e, i, long) => { const m = movedOn(e.date), y = rows.length ? rows[rows.length - 1][0].slice(0, 4) : ""; return `<button class="row" data-event="${i}"${long ? ` data-link="${esc(e.url || "")}"` : ""}><span class="m s n">${long ? dayWords(e.date) : e.date.slice(0, 4) === y ? dayWords(e.date, false) : dayWords(e.date.slice(0, 7))}</span><i style="background:${EVENTS[e.kind][0]}"></i><span class="${long ? "" : "el"}">${esc(e.label)}</span><span class="r n ${long ? (m < 0 ? "down" : "up") : "m"}">${m == null ? "" : `<span class="sh">shares </span>${pct(m)}`}</span></button>`; };

const LISTS = {
  events(el) {
    const list = events().map((e, i) => [e, i]).reverse();
    if (!list.length) return none("No dated event is on file.");
    return list.slice(0, stacked() ? 10 : fit(el, list.length, 0)).map(([e, i]) => eventRow(e, i)).join("");
  },
  value: () => "",
  peers(el) { return A.peers.rows.length ? `<div class="row hd one">${esc(A.peers.title)}</div>` + A.peers.rows.slice(0, fit(el, A.peers.rows.length)).map(peerRow).join("") : none(A.peersFailed ? `The comparison did not load: ${A.peersFailed}.` : "No comparison on file."); },
  loe(el) { return A.loe.length ? loeHead() + A.loe.slice(0, fit(el, A.loe.length)).map(loeRow).join("") : none(A.failed.exclusivities ? "Exclusivity did not load. Reload in a minute." : "No loss of exclusivity ahead is on file."); },
  deals(el) { return A.deals.length ? '<div class="row hd one">Solid is paid, outline still to pay, <span class="flag">gold</span> not closed</div>' + A.deals.slice(0, fit(el, A.deals.length)).map(dealRow).join("") : none(A.failed.deals ? "The deals did not load. Reload in a minute." : "No acquisition is on the ledger."); },
  news: () => (A.news.length ? A.news.slice(0, 12).map(newsRow).join("") : none(A.failed.news ? "The news did not load. Reload in a minute." : "Nothing on file names this company in its own releases, filings or the daily pulse.")),
};
const MORE = {
  events: () => [events().length, "events", "All"], value: () => [A.value.steps.length, "value", "How it adds up"], peers: () => [0],
  loe: () => [A.loe.length, "loe", "All"], deals: () => [A.deals.length + A.china.length, "deals", "All"], news: () => [A.news.length, "news", "All"],
};
function side() {
  const el = $("[data-list=side]");
  $(".side .tabs").innerHTML = TABS.map(([k, n]) => `<button role="tab" data-tab="${k}" aria-selected="${k === st.tab}">${n}</button>`).join("");
  const [n, list, words] = MORE[st.tab](), foot = $(".side .foot");
  foot.hidden = !n;
  foot.dataset.open = list || "";
  foot.textContent = words === "All" ? `All ${n}` : words || "";
  el.className = `fill t-${st.tab}`;
  el.style.removeProperty("--rh");
  if (st.tab === "value") return bridge(el);
  el.innerHTML = LISTS[st.tab](el);
  if (st.tab === "news") trim(el);
}
const SHORT = {Marketed: "Mktd", Pipeline: "Pipe", Research: "Rsch", "To date": "Date", "Before debt": "EV", Today: "Now", "1 year": "1 yr", "12 mths": "12m"};
function bridge(el) {
  const v = A.value, r = rem();
  if (!v.bars.length) { el.innerHTML = none(`No bridge: ${v.why}.`) + A.expects.map((x) => `<p class="exp"><b>${esc(x[0])}</b> <span class="m">${esc(x[1])}</span></p>`).join(""); return; }
  const W = el.clientWidth, H = stacked() ? 260 : el.clientHeight, n = v.bars.length, bw = W / n, top = 1.9 * r, foot = 1.8 * r;
  let run = 0;
  const bars = v.bars.map((b) => { const from = b.end ? 0 : run, to = b.end ? b.value : run + b.value; run = to; return {...b, from, to}; });
  const ends = bars.flatMap((b) => [b.from, b.to]), tall = Math.max(...ends), far = v.price > 1.6 * tall && tall > 0;
  const hi = Math.max(tall, far || v.price == null ? 0 : v.price) * 1.04 || 1, lo = Math.min(0, ...ends) * 1.1;
  const y = (q) => top + ((hi - q) / (hi - lo)) * (H - top - foot), places = Math.max(Math.abs(hi), Math.abs(lo)) < 20 ? 1 : 0;
  let o = lo < 0 ? `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="var(--rule2)"/>` : "";
  if (v.price != null) o += far ? `<text class="fl" x="0" y="${0.9 * r}">price ${num(v.price, 0)}, above the chart</text>` : `<line x1="0" x2="${W}" y1="${y(v.price)}" y2="${y(v.price)}" stroke="var(--flag)" stroke-dasharray="3 4"/><text class="fl hl" x="0" y="${y(v.price) - 6}">price ${num(v.price, v.price < 20 ? 2 : 0)}</text>`;
  bars.forEach((b, i) => {
    const t = y(Math.max(b.from, b.to)), h = Math.max(2.5, Math.abs(y(b.from) - y(b.to))), mid = i * bw + bw / 2;
    const c = b.end ? "#62757D" : b.value < 0 ? "var(--down)" : b.kind === "pipeline" ? "var(--pipe)" : "var(--up)";
    o += `<rect x="${i * bw + bw * 0.12}" y="${t}" width="${bw * 0.76}" height="${h}" rx="3" fill="${c}"/><text class="hl ${b.end ? "tb" : b.value < 0 ? "dn" : b.kind === "pipeline" ? "pp" : "gn"}" x="${mid}" y="${t - 6}" text-anchor="middle">${num(b.value, places)}</text><text x="${mid}" y="${H - 5}" text-anchor="middle" class="${b.end ? "tb" : ""}">${bw < b.label.length * 0.5 * r + 3 ? SHORT[b.label] || b.label : b.label}</text>`;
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
    drawer(list("What comes next", "Soonest first. The bars are $ a share if it fails and if it works. Most dates are registry estimates.", A.next.map(nextRow).join(""), "nx"));
  },
  events() { drawer(list("Events", "Newest first, with the share price\u2019s move that day or at the next session.", events().map((e, i) => eventRow(e, i, true)).reverse().join(""), "t-events")); },
  loe() { drawer(list("Loss of exclusivity", "Soonest first.", loeHead() + A.loe.map(loeRow).join(""), "t-loe")); },
  deals() {
    drawer(list("Deals", "Newest first. Solid is paid, outline is still to pay at most, grey is not split on the ledger, gold has not closed.", A.deals.map(dealRow).join(""), "t-deals")
      + (A.china.length ? `<h3>With a Chinese party</h3><p class="m sub">In the company\u2019s own words. Which way the rights went is not claimed.</p>${A.china.map((d) => `<p><span class="m">${esc(d.when)}, ${esc(d.what)}</span><br>${esc(d.quote)}</p>`).join("")}` : ""));
  },
  news() { drawer(list("News", "The company\u2019s own releases and filings, FDA and the daily pulse where it names the company.", A.news.slice(0, 60).map(newsRow).join(""), "t-news")); },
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
    if (d.set === "assets") assets(); else if (d.set === "next") next(); else { st.fresh = true; graph(); }
  } else if (d.tab) { st.tab = d.tab; side(); }
  else if (d.open) { st.open = d.open; OPEN[d.open](); }
  else if (d.card) card(d.card);
  else if (d.go) goTo(d.go);
  else if (d.do && !asked) { asked = d.do; A.said = ""; openNote(); say({want: d.do}); }
  else if (d.link) window.open(d.link, "_blank", "noopener");
  else if (d.event && stacked()) { const u = events()[+d.event].url; if (u) window.open(u, "_blank", "noopener"); }
}
