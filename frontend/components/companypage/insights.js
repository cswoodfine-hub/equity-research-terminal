// Key insights: the company on one screen. The call and the morning note, the price beside
// them, the assets, the readouts, the value, the peers, the expiries, the deals and the news.
// Every list shows the rows its panel has room for and drops down over its column for the
// rest, so the page never scrolls.
import * as C from "./core.js";
import {closeDrug, drawDrug, drugOpen, openDrug, refreshDrug} from "./drug.js";
import {EVENTS} from "./events.js";
import {$, closeDrawer, drawer, rem, say, seg, stacked} from "./frame.js";
import {priceChart, salesChart} from "./smallcharts.js";

const {dayWords, esc, num, pct, returns} = C;
let A = null, rows = [], chart = null, asked = "";
const st = {view: "price", range: "1Y", last: 2045, next: "date", from: "", fresh: true};
const SPANS = {"3M": 92, "1Y": 366, "5Y": 1827, "10Y": 3653};

/* ---- data ---- */
export function render(args) {
  const first = !A || A.ticker !== args.ticker;
  A = {watch: [], ...args};
  const near = C.withSector(A.graph.daily.map(([d, c]) => ({d, c})), A.graph.sector);
  rows = near.map((b) => [b.d, b.c, b.s]);
  if (first) {
    st.range = spans().includes("1Y") ? "1Y" : spans()[0];
    st.fresh = true;
    st.rise = true;
    closeDrug();
    page();
  } else if (drugOpen()) refreshDrug(A.drugs?.[st.drug], aheadOf(st.drug));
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
   readouts, the price over the news and the assets, and the value over the peers, the
   expiries and the deals. */
const panel = (cls, title, list) => `<section class="p ${cls}"><div class="h"><h2>${title}</h2><span class="m s el sub"></span><button class="all dd" data-drop="${list}" aria-expanded="false"></button></div><div class="fill t-${list}" data-list="${list}"></div></section>`;
function page() {
  $("#page").className = "insights";
  $("#page").innerHTML = `<div class="col"><section class="p lead"><div class="call"></div><div class="h"><h2>Morning note</h2><span class="m s src el sub"></span><button class="all" data-open="note">Rewrite or tearsheet</button></div><div class="fill note"></div></section>${panel("nx", "Readouts and decisions", "next")}${panel("wa", "What else to watch", "watch")}${panel("ev", "Latest events", "events")}</div>
    <div class="col"><section class="p graph"><div class="bar0"></div><div class="plot"></div></section>${panel("ne", "News", "news")}${panel("as", "Key assets", "assets")}</div>
    <div class="col">${panel("vl", "Where the value comes from", "value")}${panel("pe", "Peers", "peers")}${panel("lo", "Loss of exclusivity", "loe")}${panel("de", "Acquisitions", "deals")}</div>`;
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
const HEAD = 3.1, ROW = 1.62, RAIL = 2.8, TWO = 2.95;  // a panel's own heading with its padding, a row, the months and a readout's row, in rem
const STORY = 4.72;                                    // a story: its line of facts and two of headline
const WATCHED = 6;                                     // the dated events that keep their lines however long the note runs
const forRows = (n, extra = 0) => (n ? HEAD + extra + n * ROW : HEAD) * rem();
function heights() {
  const cols = document.querySelectorAll(".col"), r = rem(), H = cols[0].clientHeight, big = Math.round(H * 0.385);
  const m = A.assets.marketed.length, p = A.assets.pipeline.length, n = {next: A.next.length, peers: A.peers.rows.length, loe: A.loe.length, deals: A.deals.length};
  $(".ev").hidden = true;
  $(".wa").hidden = !A.watch.length;
  if (stacked()) { document.querySelectorAll(".col > .p").forEach((q) => { q.style.height = ""; }); return; }
  /* the note first, then the readouts; where both are short the latest events fill the column */
  const said = $(".call").offsetHeight + $(".lead .h").offsetHeight + 1.6 * r + noteHeight();
  const watch = A.watch.length ? forRows(Math.min(A.watch.length, WATCHED)) + r : 0;
  const ahead = (k) => (HEAD + 1.4 + (n.next ? RAIL + 1.5 + k * TWO : 1.4)) * r, next = ahead(n.next), spare = H - said - next - watch - r, more = spare > forRows(4) && events().length > 2;
  $(".ev").hidden = !more;
  const some = ahead(Math.min(n.next, 4)), one = [{el: ".lead", least: Math.min(said, H - some - watch - r), want: said, more: more ? 0.15 : 0.5}, {el: ".nx", least: some, want: next, more: more ? 0.1 : 0.5}];
  if (watch) one.push({el: ".wa", least: watch - r});
  stack(cols[0], more ? [...one, {el: ".ev", least: forRows(4), more: 0.75}] : one);
  /* the value and the graph keep one height, and give a little for a third row in the lists */
  const groups = new Set(A.peers.rows.map((q) => q.group)).size, tight = (k) => (k ? 3.13 + k * 1.39 : HEAD) * r;
  const under = (k) => tight(n.peers) + tight(Math.min(n.loe, k)) + tight(Math.min(n.deals, k)) + 2.2 * r;
  let k = 6;
  while (k > 1 && H - under(k) < (k > 3 ? big : big * 0.92)) k -= 1;
  const top = Math.max(7 * r, Math.min(big, H - under(k)));
  const want = Math.min(H - top - r, forRows(m + p || 1, m && p ? 3.4 : 1.4));
  const told = Math.min(stories().length, many()), press = (told ? 2.7 + Math.ceil(told / 2) * STORY : HEAD + 1) * r;
  stack(cols[1], [{el: ".graph", least: Math.max(top, Math.min(H * 0.46, H - want - press - 2 * r))}, {el: ".ne", least: press}, {el: ".as", least: 0, more: 1}]);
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
  shut();
  lead();
  heights();
  note();
  graph();
  assets();
  next();
  watch();
  bridge($("[data-list=value]"));
  peers();
  listed("loe", A.loe, loeRow, without("exclusivities", "did not load, reload in a minute", "none ahead on file"));
  listed("deals", A.deals, dealRow, without("deals", "did not load, reload in a minute", "none on the ledger"));
  latest();
  news();
  drawDrug();
}

/* ---- one drug ---- */
/* What a press opens: the drug's card where the drugs have been read, else the row's own. */
const drugOf = (id) => (id != null && A.drugs?.[id] ? ` data-drug="${id}"` : "");
const aheadOf = (id) => ({open(i) { closeDrug(); card(`next/${i}`); }, next: A.next.map((r, i) => ({r, i})).filter(({r}) => r.drug === id).map(({r, i}) => {
  const m = shareRange(r);
  return {i, when: r.when, stage: r.stage === "readout" ? "Data" : r.stage || "Data", what: r.what, size: sizeCell(r),
    shares: m && r.size?.by === "shares" ? `<span>Shares usually <i class="down">${mv(m.fails[1])}</i> or <i class="up">${mv(m.works[1])}</i></span>` : r.swing ? `<span>Our value <i class="down">${mv(r.swing[0])}</i> or <i class="up">${mv(r.swing[1])}</i></span>` : r.odds ? `<span>${esc(r.odds)} odds</span>` : "<span>No past record to size it by</span>"};
})});
function showDrug(id) { shut(); closeDrawer(); st.drug = id; openDrug(A.drugs[id], aheadOf(id)); }
/* Every drug the page knows, named in a passage: each first mention opens its card. */
let named = {for: null, re: null, id: {}};
function linkDrugs(html) {
  if (named.for !== A.drugs) {
    const id = {}, add = (r) => { if (r.drug && A.drugs?.[r.drug] && r.name?.length > 3) id[r.name.toLowerCase()] ??= r.drug; };
    [...A.assets.marketed, ...A.assets.pipeline, ...A.next, ...A.loe].forEach(add);
    const words = Object.keys(id).sort((a, b) => b.length - a.length).map((w) => esc(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    named = {for: A.drugs, id, re: words.length ? new RegExp(`(?<![\\w-])(${words.join("|")})(?![\\w-])`, "gi") : null};
  }
  if (!named.re) return html;
  const seen = new Set();
  return html.replace(named.re, (w) => { const id = named.id[w.toLowerCase()]; if (id == null || seen.has(id)) return w; seen.add(id); return `<span class="dg" role="button" tabindex="0" data-drug="${id}">${w}</span>`; });
}

function lead() {
  const c = A.call, l = c.line;
  $(".call").innerHTML = `<div class="top"><button class="w ${c.tone}" data-open="tier"${c.why ? ` title="${esc(c.why)}"` : ""}>${esc(c.word)}</button>${c.value ? `<button class="big" ${c.ours ? 'data-drop="value"' : 'data-open="note"'} title="${esc(c.tip)}">${esc(c.value)}</button>` : ""}
    <p class="say"><b>${esc(l.lead)}${l.move ? `<span class="${c.moveTone}">${esc(l.move)}</span>` : ""}${esc(l.rest)}</b>${c.asks ? ` ${esc(c.asks)}` : ""}</p></div>
    <div class="figs">${A.figures.map((x) => `<${x.go ? `button data-${ALL[x.go] ? "drop" : "open"}="${x.go}"` : "div"} title="${esc(x.tip)}"><b class="${x.tone || ""}">${esc(x.v).replace(" to ", "<em> to </em>")}</b><span class="el">${esc(x.k)}</span></${x.go ? "button" : "div"}>`).join("")}</div>`;
  $(".lead .src").textContent = A.note.lead ? "" : A.note.source;
}
const paras = () => A.note.paras.map((p, i) => [i === 0 && A.note.lead ? `<b>${esc(A.note.lead)}</b> ` : "", p]);
const whole = () => linkDrugs(paras().map(([b, p]) => `<p>${b}${esc(p)}</p>`).join(""));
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
    if (fits(0.96, 1.36, linkDrugs(html) + '<button class="lk m" data-open="note">Read the rest</button>')) return;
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
    + (priced && events().length ? `<button class="all dd" data-drop="events" aria-expanded="false">${events().length} events</button>` : "") + `<button class="all" data-go="${priced ? "Price" : "Forecast"}">Bigger graph</button>`;
  const el = $(".plot"), animate = st.fresh && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  st.fresh = false;
  chart = priced ? priceChart(el, {name: A.ticker, rows: seen, events: events(), ours: A.graph.ours, street: A.graph.street, animate})
    : salesChart(el, {name: A.ticker, sales: A.sales, last: st.last, animate});
}
const events = () => A.graph.events;

/* ---- lists ---- */
/* As many whole rows as the box holds under `head` rem of headings, the slack shared. */
function fit(el, count, head = 1.4, low = 1.38, high = 2.2) {
  const r = rem(), least = low * r;
  if (stacked()) { el.style.setProperty("--rh", `${Math.max(1.9, low) * r}px`); return Math.min(count, 8); }
  const room = el.clientHeight - head * r - 1, n = Math.max(1, Math.min(count, Math.floor(room / least)));
  el.style.setProperty("--rh", `${Math.min(high * r, room / n).toFixed(2)}px`);
  return n;
}
/* A read still going is neither missing nor failed: the page asks again until it lands. */
const waits = (read) => A.late.includes(read);
const without = (read, failed, empty) => (waits(read) ? "Still being worked out" : A.failed[read] ? failed : empty);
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
  if (pipe && A.assets.modelled && !a.peak && /^[A-Za-z]/.test(a.value)) return `<button class="row pipe" data-card="assets/${kind}/${i}"${drugOf(a.drug)}><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="m s">${esc(a.value)}</span><span class="r s m no">not valued</span><span class="m s r el">${esc(a.when)}</span></button>`;
  const sales = a.sales && / ytd$/.test(a.sales[0]) ? `<span class="r n m" title="${esc(a.sales[1])}">${esc(a.sales[0])}</span>` : cell(a.sales?.[0], a.sales?.[1]);
  return `<button class="row ${pipe ? "pipe" : ""}" data-card="assets/${kind}/${i}"${drugOf(a.drug)}><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="b"><i style="width:${a.bar}%"></i></span><span class="r ${a.value.startsWith("\u2212") ? "down" : ""}">${esc(a.value)}</span>${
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
const emptied = (box) => { const d = box.querySelector(".dq"); if (!d || d.children.length < 2) box.remove(); };
function filled(el, shown, html) {
  if (shown > 2 || stacked() || el.clientHeight < 12 * rem()) return;
  el.insertAdjacentHTML("beforeend", `<div class="inl">${html}</div>`);
  const box = el.lastChild;
  while (el.scrollHeight > el.clientHeight + 1) {
    const deep = box.querySelector(".dq-dl > :last-child"), last = deep || box.querySelector(".dq")?.lastElementChild;
    if (!last) { box.remove(); return; }
    if (last.matches(".dq-lede")) { box.remove(); return; }
    const up = last.parentElement;
    last.remove();
    if (up.matches(".dq-dl") && !up.children.length) { up.previousElementSibling?.matches(".dq-h") && up.previousElementSibling.remove(); up.remove(); }
  }
  emptied(box);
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
  const cell = (key, words, list, tip) => `<button data-set="from" data-v="${key}" aria-pressed="${st.from === key}" ${list.length ? "" : "disabled"} title="${tip}"><span class="dots2">${list.slice(0, 8).map((r) => `<i class="${kindOf(r)}${r.size && r.size.step < 3 ? " low" : ""}"></i>`).join("")}</span><span class="mth">${words}</span></button>`;
  const cells = all.map(([k, words, y]) => { const list = A.next.filter((r) => monthOf(r) === k); return cell(k, words, list, `${list.length || "Nothing"} due in ${dayWords(k)}`); });
  return `<div class="rail2">${cells.join("")}<span class="later m s">${later ? `${later} later` : ""}</span></div>`;
}
const keys = () => `<span class="keys m s">${[["mk", "marketed"], ["pipe", "pipeline"], ["fda", "FDA"]].filter(([k]) => A.next.some((r) => kindOf(r) === k)).map(([k, w]) => `<span><i class="${k}"></i>${w}</span>`).join("")}</span>`;

/* A readout: what it is, how big an event it is, the chance it works, then what the shares
   have usually done on results like it, left of the line if it failed and right if it worked. */
let widest = 1;
const change = (v) => (Math.abs(v) < 0.005 ? "&lt;0.01" : (v > 0 ? "+" : "") + num(v, Math.abs(v) < 0.095 ? 2 : Math.abs(v) < 100 ? 1 : 0));
const shareRange = (r) => A.moves.phases[r.phase];
const band = (a, cls) => { const x = (v) => (50 + (v / widest) * 50).toFixed(1); return `<span class="band"><i class="${cls}" style="left:${x(a[0])}%;right:${(100 - x(a[2])).toFixed(1)}%"></i><u style="left:${x(a[1])}%"></u></span>`; };
/* One scale for every company, so a wide bar is a big event wherever it is read. */
const FULL = 0.75;
const mv = (v) => (Math.abs(v) < 0.0005 ? "0%" : pct(v, Math.abs(v) < 0.0995 ? 1 : 0)), about = (v) => `${num(v * 100, v < 0.0995 ? 1 : 0)}%`;
const meter = (n) => `<span class="meter z${n}" aria-hidden="true">${"<i></i>".repeat(5)}</span>`;
const both = (m) => {
  const w = (v) => (Math.min(Math.abs(v), FULL) / FULL * 100).toFixed(1), side = (cls, mid, far) => `<span class="${cls}"><i style="width:${w(far)}%"></i><b style="width:${w(mid)}%"></b></span>`;
  return `<span class="both">${side("l", Math.min(m.fails[1], 0), Math.min(m.fails[0], 0))}${side("g", Math.max(m.works[1], 0), Math.max(m.works[2], 0))}</span>`;
};
const sizeTip = (r) => {
  if (!r.size) return "Neither a past record nor a value of ours to size it by";
  const m = shareRange(r);
  return r.size.by === "shares" ? `On results like it the shares have usually moved about ${about(r.size.move)}, up or down` : `Our own value would move by about ${about(r.size.move)} of the share price${m ? `, more than the ${about(m.typical)} the shares usually move on a result like it` : ""}`;
};
const sizeCell = (r) => (r.size ? `<span class="size z${r.size.step}" title="${esc(sizeTip(r))}"><span class="w">${meter(r.size.step)}<b>${r.size.word}</b></span><span class="m s">±${about(r.size.move)} ${r.size.by === "shares" ? "usually" : "our value"}</span></span>` : `<span class="size m s" title="${esc(sizeTip(r))}">not sized</span>`);
const nextRow = (r, i) => {
  const m = shareRange(r), lead = `<span class="due"><span class="n mo">${esc(r.when)}</span><span class="chip ${kindOf(r)}">${esc(r.stage === "readout" ? "Data" : r.stage === "decision" ? "FDA" : r.stage || "Data")}</span></span><span class="study" title="${esc([r.name, r.what].filter(Boolean).join(", "))}"><b class="el${drugOf(r.drug) ? " dg" : ""}"${drugOf(r.drug)}>${esc(r.name)}</b><span class="m s el">${esc(r.what)}</span></span>`;
  const later = r.up == null && r.pipeline && A.assets.pipeline.find((a) => a.name === r.name && /^\d/.test(a.odds?.[0] || ""));
  const odds = later ? `<span class="chance far" title="${esc(later.odds[1])}"><b>${esc(later.odds[0])}</b><span class="m s">to approval</span></span>` : r.up == null ? '<span class="chance m s">not valued</span>' : `<span class="chance" title="${esc(r.oddsTip)} that it works"><b>${esc(r.odds)}</b><span class="split"><i style="width:${(r.p * 100).toFixed(1)}%"></i></span></span>`;
  const ours = r.swing ? `<em>Our value </em><i class="down">${mv(r.swing[0])}</i><em> or </em><i class="up">${mv(r.swing[1])}</i>` : "";
  const shares = m && r.size.by === "shares" ? `<span class="sm"><span class="end down"><b>${mv(m.fails[1])}</b><span><em>to </em>${mv(m.fails[0])}</span></span>${both(m)}<span class="end up"><b>${mv(m.works[1])}</b><span><em>to </em>${mv(m.works[2])}</span></span></span>` : `<span class="sm none1 m s"><span>${m ? `Shares usually ${mv(m.fails[1])} or ${mv(m.works[1])}` : r.phase ? "No share price range" : /^Ph 1/.test(r.stage) ? "Early trial, no record" : "No past record of share moves"}</span>${ours ? `<span>${ours}</span>` : ""}</span>`;
  return `<button class="row" data-card="next/${i}">${lead}${sizeCell(r)}${odds}${shares}</button>`;
};
/* One readout in full: how big, in words, then each outcome as a move and as a price. */
const WORDS = ["", "A minor event", "A small event", "A medium event", "A big event", "A huge event"];
function eventCard(r) {
  if (!r.size) return "";
  const m = shareRange(r), at = (v) => (A.close > 0 ? num(A.close * (1 + v), A.close * (1 + v) < 1000 ? 2 : 0) : ""), times = m && A.moves.quiet ? m.typical / A.moves.quiet : 0;
  const says = !m ? "" : `On results like it, at companies like this one, the shares have usually moved about <b>${about(m.typical)}</b>${times ? `, ${times < 1.25 ? "no more than over any two ordinary days" : `${num(times, times < 9.5 ? 1 : 0)} times an ordinary two days`}` : ""}.`;
  const own = r.size.by === "ours" && m ? ` This one counts for more than most: our own value would move by about <b>${about(r.size.move)}</b> of the share price.` : "";
  const drug = r.holds ? ` We hold <b>$${num(r.holds[0], 2)}</b> a share on this drug, ${about(r.holds[1])} of the price.` : "";
  const side = (cls, words, mid, far, lo, hi) => `<div class="out ${cls}"><span class="m">${words}</span><b class="mid">${mv(mid)}</b>${A.close > 0 ? `<span class="px">${at(0)} to <b>${at(mid)}</b></span>` : ""}<span class="m s">One in ten goes past ${mv(far)}${A.close > 0 ? ` (${at(far)})` : ""}. Eight in ten land between ${mv(lo)} and ${mv(hi)}.</span></div>`;
  const mine = (cls, words, v) => `<div class="out ${cls}"><span class="m">${words}</span><b class="mid">${mv(v)}</b>${A.close > 0 ? `<span class="px">${v < 0 ? "\u2212" : "+"}$${num(Math.abs(v * A.close), 2)} a share</span>` : ""}</div>`;
  return `<div class="evt"><p class="how z${r.size.step}">${meter(r.size.step)}<b>${WORDS[r.size.step]}</b></p><p>${says}${own}${drug}</p>${m ? `${both(m)}<div class="outs">${side("down", "If it fails, usually", m.fails[1], m.fails[0], m.fails[0], m.fails[2])}${side("up", "If it works, usually", m.works[1], m.works[2], m.works[0], m.works[2])}</div><p class="m s">Share price over the two sessions after the result, before what the sector does. The record knows the company and the phase, not the drug.</p>` : `<div class="outs">${mine("down", r.whole ? "If never approved, our value" : "If it fails, our value", r.swing[0])}${mine("up", r.whole ? "If approved, our value" : "If it works, our value", r.swing[1])}</div><p class="m s">There is no past record of share moves for this kind of event, so these are changes in our own value, as a share of the price.</p>`}</div>`;
}
const nextRows = (show) => show.map(([r, i]) => nextRow(r, i)).join("");
const nextHead = () => `<div class="row hd"><span>Due</span><span></span><span>How big</span><span>Odds</span><span class="sm1"><span class="down">Shares if it fails</span><span class="up">If it works</span></span></div>`;
/* How to read the bars, beside the share's own ordinary move. */
function volatility() {
  const p = A.moves.phases;
  if (!A.next.some((r) => p[r.phase])) return A.moves.why && A.next.some((r) => r.phase) ? `<p class="vol m s el" title="${esc(A.moves.why)}">${esc(A.moves.why)}</p>` : "";
  return `<button class="vol s m" data-open="moves" title="From past results at similar companies"><b>Large:</b> usual share move. <b>Small:</b> one in ten goes further.${A.moves.quiet ? ` Ordinary two days: <b>${about(A.moves.quiet)}</b>` : ""}</button>`;
}
function next() {
  const el = $("[data-list=next]"), list = A.next.map((r, i) => [r, i]), sized = list.filter(([r]) => r.size);
  count("nx", list.length);
  $(".nx .sub").innerHTML = (sized.length > 1 ? seg("next", [["date", "Soonest"], ["size", "Biggest"]], st.next, "Order") : "") + (list.length && !stacked() ? keys() : "");
  if ($(".nx .sub").scrollWidth > $(".nx .sub").clientWidth) $(".nx .keys")?.remove();
  if (!list.length) { el.innerHTML = none(A.nextFailed || without("events", "", "No dated readout or decision is on file.")); return; }
  const size = ([r]) => (r.size ? r.size.move : -1), stake = ([r]) => (r.up == null ? 0 : r.up - r.down);
  let show = list;
  if (st.from) show = list.filter(([r]) => r.date.slice(0, 7) >= st.from);
  else if (st.next === "size") show = [...list].sort((p, q) => size(q) - size(p) || stake(q) - stake(p));
  const strip = stacked() ? "" : rail(), said = volatility();
  show = show.slice(0, fit(el, show.length, (strip ? RAIL : 0) + (said ? 1.5 : 0) + 1.4, 2.7, 3.3));
  el.innerHTML = strip + said + nextHead() + nextRows(show);
  filled(el, show.length, show[0][0].card);
}

/* ---- what else to watch: the dated events that are not this company's own readouts ---- */
const watchRow = (r) => { const at = /^https?:/.test(r.u), tag = at ? "a" : "div"; return `<${tag} class="row" title="${esc(r.tip)}"${at ? ` href="${esc(r.u)}" target="_blank" rel="noopener"` : ""}><span class="s n mo ${r.st === "ahead" ? "" : "m"}">${esc(r.w)}</span><span class="el">${r.word ? `<b class="${r.tone}">${esc(r.word)}</b> ` : ""}${esc(r.x)}${r.n ? ` <span class="m">${esc(r.n)}</span>` : ""}${r.flag ? ` <span class="flag s">${esc(r.flag)}</span>` : ""}</span><span class="sg ${r.sig.toLowerCase()}">${esc(r.sig)}</span></${tag}>`; };
function watch() {
  const el = $("[data-list=watch]"), own = A.watch.filter((r) => !r.all), n = fit(el, A.watch.length, 0);
  if (!A.watch.length) return;
  count("wa", A.watch.length);
  $(".wa .sub").textContent = "beyond this company\u2019s own readouts";
  /* the company's own first; where there is room, what is dated for every company, in date order */
  const some = new Set([...own, ...A.watch.filter((r) => r.all)].slice(0, n));
  el.innerHTML = A.watch.filter((r) => some.has(r)).map(watchRow).join("");
}

/* ---- peers, expiries, deals and news ---- */
const peerDots = (p) => {
  const all = [...p.peers.map((q) => q[1]), p.value], spread = Math.max(...all) - Math.min(...all) || Math.abs(all[0]) || 1;
  const lo = Math.min(...all) - spread * 0.05, x = (v) => { const q = (v - lo) / (spread * 1.1); return (4 + (p.lower ? 1 - q : q) * 92).toFixed(1); };
  return `<svg class="dots" viewBox="0 0 100 16" preserveAspectRatio="none" aria-hidden="true"><line x1="2" x2="98" y1="8" y2="8" stroke="var(--rule2)" vector-effect="non-scaling-stroke"/>${p.peers.map((q) => `<path class="d" d="M${x(q[1])} 8h0"/>`).join("")}<path class="me ${p.tone === "neutral" ? "" : p.tone}" d="M${x(p.value)} 8h0"/></svg>`;
};
const peerRow = (p) => `<div class="row" title="${esc(p.full)}, ${esc(p.place)}. Right is better. Each dot is a company."><span class="el">${esc(p.label)}</span>${peerDots(p)}<span class="r n">${esc(p.text)}</span><span class="s el ${p.tone === "neutral" ? "m" : p.tone}">${esc(p.place.replace(/ of \d+$/, ""))}</span></div>`;
const loeRow = (r, i) => `<button class="row" data-card="loe/${i}"${drugOf(r.drug)}><span class="s n mo ${r.soon ? "down" : "m"}">${esc(r.when)}</span><span class="name el">${esc(r.name)}</span><span class="m s r n">${esc(r.share)}</span><span class="r">${esc(r.value)}</span></button>`;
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
const many = () => { const n = A.assets.marketed.length + A.assets.pipeline.length; return n > 2 || stacked() ? 4 : n ? 6 : 10; };
const stories = () => { const told = A.news.filter((r) => !r.diary); return told.length ? told : A.news; };
function news() {
  const el = $("[data-list=news]"), show = stories().slice(0, many());
  count("ne", A.news.length);
  el.innerHTML = show.length ? show.map(newsCard).join("") : none(without("news", "The news did not load. Reload in a minute.", "Nothing in the news on file."));
}
const SHORT = {Marketed: "Mktd", Pipeline: "Pipe", Research: "Rsch", "To date": "Date", "Before debt": "EV", Today: "Now", "1 year": "1 yr", "12 mths": "12m"};
const MEANS = {Marketed: "What today\u2019s products are worth", Pipeline: "The drugs in trials, each at its odds", Other: "Income no product model holds", Research: "What research not yet started should return", Costs: "General costs, tax and the cost of growth", "To date": "Carried forward to the last close", Cash: "Cash less debt, and deals since", Debt: "Debt less cash, and deals since", Today: "What a share is worth now", "Before debt": "The business before its cash and debt", "1 year": "A year\u2019s growth at the cost of equity", "12 mths": "What a share should be worth in 12 months"};
/* The sum as a skyline: each step hangs from where the last one ended, on a shaded run of the
   total so far, and the totals stand on the ground. The price is a line across all of it. */
function bridge(el) {
  const v = A.value, r = rem();
  $(".vl h2").textContent = v.end ? `Where ${v.end} comes from` : "Where the value comes from";
  $(".vl .sub").textContent = v.bars.length ? "$ a share" : "";
  count("vl", v.steps.length);
  $(".vl .all").textContent = "Every step";
  if (!v.bars.length) { el.innerHTML = none(waits("forecast") || waits("value") ? "The bridge is still being worked out. It fills in here by itself." : `No bridge: ${v.why}.`) + A.expects.map((x) => `<p class="exp"><b>${esc(x[0])}</b> <span class="m">${esc(x[1])}</span></p>`).join(""); return; }
  const W = el.clientWidth, H = stacked() ? 260 : el.clientHeight, n = v.bars.length, bw = W / n, top = 1.75 * r, foot = 1.75 * r, wide = Math.min(bw * 0.72, 4.6 * r);
  let run = 0;
  const bars = v.bars.map((b) => { const from = b.end ? 0 : run, to = b.end ? b.value : run + b.value; run = to; return {...b, from, to}; });
  const ends = bars.flatMap((b) => [b.from, b.to]), tall = Math.max(...ends), far = v.price > 1.6 * tall && tall > 0;
  const hi = Math.max(tall, far || v.price == null ? 0 : v.price) * 1.04 || 1, lo = Math.min(0, ...ends) * 1.1;
  const y = (q) => top + ((hi - q) / (hi - lo)) * (H - top - foot), places = Math.max(Math.abs(hi), Math.abs(lo)) < 20 ? 1 : 0, f = (q) => q.toFixed(1), ground = y(0), mid = (i) => i * bw + bw / 2;
  const kind = (b) => (b.end ? "tot" : b.value < 0 ? "neg" : b.kind === "pipeline" ? "pip" : "pos");
  const fade = (id, c, a, z) => `<linearGradient id="g-${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity="${a}"/><stop offset="1" stop-color="${c}" stop-opacity="${z}"/></linearGradient>`;
  let o = `<defs>${fade("pos", "#6CC79F", 1, 0.5)}${fade("pip", "#AFA3F0", 1, 0.5)}${fade("neg", "#D9654A", 0.5, 1)}${fade("tot", "#E8EDEA", 0.95, 0.22)}${fade("run", "#8FB8B0", 0.2, 0)}</defs>`;
  /* the running total, eased from one step to the next */
  let d = `M${f(mid(0) - wide / 2)} ${f(y(bars[0].to))}L${f(mid(0))} ${f(y(bars[0].to))}`;
  for (let i = 1; i < n; i += 1) { const a = mid(i - 1), b = mid(i), m = (a + b) / 2; d += `C${f(m)} ${f(y(bars[i - 1].to))} ${f(m)} ${f(y(bars[i].to))} ${f(b)} ${f(y(bars[i].to))}`; }
  o += `<path class="run" d="${d}H${f(mid(n - 1) + wide / 2)}V${f(ground)}H${f(mid(0) - wide / 2)}Z" fill="url(#g-run)"/><line x1="0" x2="${W}" y1="${f(ground)}" y2="${f(ground)}" stroke="var(--rule2)"/>`;
  for (let i = 1; i < n; i += 1) o += `<line x1="${f(mid(i - 1) + wide / 2)}" x2="${f(mid(i) - wide / 2)}" y1="${f(y(bars[i - 1].to))}" y2="${f(y(bars[i - 1].to))}" stroke="#7E9098" stroke-opacity=".55" stroke-dasharray="2 3"/>`;
  bars.forEach((b, i) => {
    const t = y(Math.max(b.from, b.to)), h = Math.max(3, Math.abs(y(b.from) - y(b.to))), k = kind(b), round = Math.min(4, h / 2);
    /* a figure stands over its bar, or under it where the price line would run through it */
    const at = t - 0.45 * r, clash = v.price != null && !far && !b.end && Math.abs(y(v.price) - (at - 0.35 * r)) < 0.75 * r && t + h + 1.25 * r < ground;
    o += `<g class="bg ${k}" data-bar="${i}" style="--i:${i}"><rect class="hit" x="${f(i * bw)}" y="0" width="${f(bw)}" height="${H}" fill="transparent"/><rect class="bb" x="${f(mid(i) - wide / 2)}" y="${f(t)}" width="${f(wide)}" height="${f(h)}" rx="${f(round)}" fill="url(#g-${k})"/><rect x="${f(mid(i) - wide / 2 + round)}" y="${f(k === "neg" ? t + h - 1.5 : t)}" width="${f(Math.max(0, wide - 2 * round))}" height="1.5" class="cap"/><text class="hl ${b.end ? "tb big1" : {neg: "dn", pip: "pp", pos: "gn"}[k]}" x="${f(mid(i))}" y="${f(clash ? t + h + 1.05 * r : at)}" text-anchor="middle">${b.end || b.value < 0 ? "" : "+"}${num(b.value, places)}</text><text x="${f(mid(i))}" y="${H - 5}" text-anchor="middle" class="lb ${b.end ? "tb" : ""}">${bw < b.label.length * 0.4 * r ? SHORT[b.label] || b.label : b.label}</text></g>`;
  });
  if (v.price != null) {
    const words = `Price ${num(v.price, v.price < 100 ? 2 : 0)}`, w = (words.length * 0.5 + 0.9) * r, py = far ? 0.65 * r : y(v.price);
    /* the name of the line goes where no bar and no figure is, or at the left */
    const clear = (i) => { const b = bars[i], t = y(Math.max(b.from, b.to)) - 1.6 * r, z = y(Math.min(b.from, b.to)) + 1.4 * r; return py + 0.7 * r < t || py - 0.7 * r > z; };
    const spot = far ? -1 : bars.findIndex((b, i) => i > 0 && i < n - 1 && clear(i) && clear(i - 1) && (w < bw * 1.6 || clear(i + 1)));
    if (spot < 0 && !far) $(".vl .sub").innerHTML = `<span class="m">- - price ${words.slice(6)}</span>`;
    const px = spot < 0 ? 0 : Math.max(0, Math.min(W - w, (w < bw * 1.6 ? spot * bw : mid(spot)) - w / 2));
    o += (far ? "" : `<line class="pl" x1="0" x2="${W}" y1="${f(py)}" y2="${f(py)}" stroke="var(--soft)" stroke-dasharray="4 4"/>`) + (spot < 0 && !far ? "" : `<g class="pill"><rect x="${f(px)}" y="${f(py - 0.65 * r)}" width="${f(w)}" height="${f(1.3 * r)}" rx="${f(0.65 * r)}" fill="#1B262A" stroke="var(--soft)" stroke-opacity=".6"/><text class="lb" style="fill:var(--soft)" x="${f(px + w / 2)}" y="${f(py + 0.3 * r)}" text-anchor="middle">${words}${far ? " \u2191" : ""}</text></g>`);
  }
  const grow = st.rise && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  st.rise = false;
  el.innerHTML = `<button class="chartb${grow ? " rise" : ""}" data-drop="value" aria-label="How the value adds up"><svg width="${W}" height="${H}" role="img" aria-label="${esc(bars.map((b) => `${b.label} ${num(b.value, 2)}`).join(", "))}">${o}</svg></button><div class="tip" hidden></div>`;
  const tip = el.lastChild;
  el.onpointerover = (e) => {
    const g = e.target.closest("[data-bar]");
    if (!g) { tip.hidden = true; return; }
    const i = +g.dataset.bar, b = bars[i];
    tip.innerHTML = `<b>${b.end ? "" : b.value < 0 ? "" : "+"}${num(b.value, 2)}</b> <span class="m">${esc(MEANS[b.label] || b.label)}</span>${b.end && v.price ? `<br><span class="${b.value < v.price ? "down" : "up"}">${pct(b.value / v.price - 1)}</span> <span class="m">against the price</span>` : i ? `<br><span class="m">running total ${num(b.to, 2)}</span>` : ""}`;
    tip.hidden = false;
    tip.style.left = `${Math.max(0, Math.min(W - tip.offsetWidth, mid(i) - tip.offsetWidth / 2))}px`;
    tip.style.top = `${y(Math.max(b.from, b.to)) > H * 0.55 ? 0 : H - foot - tip.offsetHeight}px`;
  };
  el.onpointerleave = () => { tip.hidden = true; };
}

/* ---- the side panel ---- */
const sentence = (t) => `${t[0].toUpperCase()}${t.slice(1)}${/[.!?]$/.test(t) ? "" : "."}`;
const list = (title, sub, body, cls = "") => `<h2>${title}</h2>${sub ? `<p class="m sub">${sub}</p>` : ""}<div class="full ${cls}">${body}</div>`;
const pair = (k, v, tip) => `<div class="row pair"${tip ? ` title="${esc(tip)}"` : ""}><span class="m">${esc(k)}</span><span class="r">${esc(v)}</span></div>`;
function openNote() {
  drawer(`<h2>Morning note</h2><p class="m sub">${esc(A.note.source)}</p><div class="read">${whole()}</div>
    <p class="acts"><button class="btn" data-do="note">${asked === "note" ? "Writing the note" : "Rewrite note"}</button><button class="btn" data-do="sheet">${asked === "sheet" ? "Writing the tearsheet" : "Tearsheet"}</button></p><p class="m" role="status">${esc(A.said)}</p>
    <h3>All figures</h3>${A.note.figures.map(([k, v, tip]) => pair(k[0].toUpperCase() + k.slice(1), v, tip)).join("")}`);
  st.open = "note";
}
/* Every list in full: [heading, the line under it, the rows, the rows' own class]. It drops
   down over its column, and on a phone it opens in the side panel. */
const ends = (p) => { const all = [[A.ticker, p.value], ...p.peers].sort((a, b) => (p.lower ? a[1] - b[1] : b[1] - a[1])); return `${p.full === p.label ? "" : `${p.full}. `}${p.place[0].toUpperCase()}${p.place.slice(1)}. Best ${all[0][0]}, weakest ${all[all.length - 1][0]}`; };
const deep = (row, why) => `${row}${why ? `<p class="why m s" title="${esc(why)}">${esc(why)}</p>` : ""}`;
const ALL = {
  value: () => (A.value.steps.length ? [`Where ${A.value.end} comes from`, "$ a share, from what is sold today to the value in twelve months", A.value.steps.map((s) => `<div class="step ${s.end ? "eq" : ""}"><div class="row pair"><span>${esc(s.label)}</span><span class="r">${esc(s.value)}</span></div>${s.tip ? `<p class="m s">${esc(s.tip)}.</p>` : ""}</div>`).join("") + (A.value.price == null ? "" : pair("The price", num(A.value.price))), "t-steps"] : ["Where the value comes from", "", none(`${A.value.why}.`), ""]),
  assets: () => ["Key assets", A.assets.modelled ? "$ a share. A pipeline drug is counted at the odds shown." : "Each product\u2019s share of revenue.", ["marketed", "pipeline"].filter((k) => A.assets[k].length).map((k, j) => assetHead(k, j > 0) + A.assets[k].map((a, i) => assetRow(a, i, k)).join("")).join(""), "as"],
  next() { const rs = A.next.map((r, i) => [r, i]); return ["Readouts and decisions", "Soonest first. Most dates are registry estimates.", nextHead() + nextRows(rs), "nx"]; },
  events: () => ["Events", "Newest first, with the share price\u2019s move that day or at the next session.", events().map((e, i) => eventRow(e, i, true)).reverse().join(""), "t-events"],
  watch: () => ["What else to watch", "By date, the next twelve months. A quarter is the company\u2019s own; point at a row for how firm its date is.", A.watch.map(watchRow).join(""), "t-watch"],
  loe: () => ["Loss of exclusivity", "Soonest first, with what protects each product until then.", loeHead() + A.loe.map((r, i) => deep(loeRow(r, i), r.why)).join(""), "t-loe"],
  deals: () => ["Acquisitions", "Solid is paid, outline still to pay at most, grey not split.", A.deals.map((r, i) => deep(dealRow(r, i), r.tip)).join("") + (A.china.length ? `<h3>With a Chinese party</h3><p class="m s">In the company\u2019s own words. Which way the rights went is not claimed.</p>${A.china.map((d) => `<p class="why"><span class="m">${esc(d.when)}, ${esc(d.what)}</span><br>${esc(d.quote)}</p>`).join("")}` : ""), "t-deals"],
  news: () => ["News", "Newest first. The company\u2019s own releases and filings, FDA, and the daily pulse, an AI summary of the trade press.", A.news.slice(0, 60).map(newsRow).join(""), "t-news"],
  peers: () => [esc(A.peers.title), "Each dot is a company and right is better.", [...new Set(A.peers.rows.map((p) => p.group))].map((g) => `<div class="row hd one">${esc(g)}</div>` + A.peers.rows.filter((p) => p.group === g).map((p) => deep(peerRow(p), ends(p))).join("")).join(""), "t-peers"],
};
/* The drop: a panel's whole list over its own column, from the panel's top and up from there
   where it needs the room. The rows keep the panel's own grid. */
function shut() {
  document.querySelector(".drop")?.remove();
  document.querySelectorAll('[data-drop][aria-expanded="true"]').forEach((b) => b.setAttribute("aria-expanded", "false"));
}
function drop(key) {
  const was = document.querySelector(".drop")?.dataset.of === key;
  shut();
  if (was) return;
  const [title, sub, body, cls] = ALL[key]();
  if (stacked()) { st.open = key; drawer(list(title, sub, body, cls)); return; }
  const own = $(`[data-list=${key}]`).closest(".p"), host = own.hidden ? $(".graph") : own, col = host.closest(".col"), el = document.createElement("section");
  el.className = `p drop ${[...host.classList].filter((c) => c !== "p").join(" ")}`;
  el.dataset.of = key;
  el.setAttribute("aria-label", title);
  el.innerHTML = `<div class="h"><h2>${title}</h2><button class="all dd" data-drop="${key}" aria-expanded="true">Close</button></div><p class="m s about">${sub}</p><div class="fill ${cls === "as" || cls === "nx" ? "" : cls}">${body}</div>`;
  col.append(el);
  const most = col.clientHeight, fill = el.lastChild, need = Math.min(most, Math.max(host.offsetHeight, el.offsetHeight - fill.offsetHeight + fill.scrollHeight + 6));
  el.style.height = `${need}px`;
  el.style.top = `${Math.max(0, Math.min(host.offsetTop, most - need))}px`;
  host.querySelector(".dd")?.setAttribute("aria-expanded", "true");
  $(".dd", el).focus({preventScroll: true});
}
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".drop, [data-drop], #drawer")) shut(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") shut(); if ((e.key === "Enter" || e.key === " ") && e.target.matches?.('.dg[role="button"]')) { e.preventDefault(); showDrug(e.target.dataset.drug); } });

const OPEN = {
  note: openNote,
  tier() {
    const t = A.tier, c = {A: "var(--text)", B: "#A9C4C9", D: "#7E9098", C: "var(--flag)", E: "#7A6236"};
    drawer(`<h2>${esc(t.label || "How far to trust this value")}</h2><p class="read">${esc(t.label ? `Graded ${t.label} in the model audit${t.audit ? ` of ${dayWords(t.audit)}` : ""}: ${t.grade}.` : A.call.why || "No value of ours is on file, so there is nothing to grade.")}</p>${A.call.why && t.label ? `<h3>${A.call.word === "Not rated" ? "Why it is not rated" : "What the call rests on"}</h3><p>${esc(sentence(A.call.why))}</p>` : ""}${t.setBy.length ? `<h3>What sets each dollar of value</h3><div class="mix">${t.setBy.map((s) => `<i style="flex:${s.share};background:${c[s.k]}"></i>`).join("")}</div>${t.setBy.map((s) => `<div class="row pair"><span><i class="key" style="background:${c[s.k]}"></i>${esc(s.name)}</span><span class="r">${num(s.share * 100, 0)}%</span></div>`).join("")}` : ""}`);
  },
  moves() {
    const p = A.moves.phases, ks = ["3", "2"].filter((k, i) => p[k] && !(i && p[3] && p[3].worksText === p[2].worksText && p[3].failsText === p[2].failsText)), named = (k) => (ks.length === 1 && p[2] && p[3] ? "Phase 2 or 3" : `Phase ${k}`);
    widest = Math.max(0.01, ...ks.flatMap((k) => [...p[k].works, ...p[k].fails].map(Math.abs)));
    const line = (k, words, a, text, cls) => `<div class="row mv1"><span>${named(k)}, ${words}</span>${band(a, cls)}<span class="r">${esc(text)}</span></div>`;
    drawer(`<h2>How far a result moves the shares</h2><p class="m sub">The share price over the two sessions after a result, beyond its sector, from past results at similar companies. The tick is the middle one. This is the share price, not our value.</p><div class="full">${ks.map((k) => line(k, "if it works", p[k].works, p[k].worksText, "g") + line(k, "if it fails", p[k].fails, p[k].failsText, "l")).join("")}${A.moves.quiet ? pair("The middle move over any two ordinary days", `${num(A.moves.quiet * 100, 1)}%`, "From the spread of the last 21 sessions") : ""}</div>
      <p class="m">${esc(A.moves.past)}</p>${A.moves.options ? `<h3>What the options price</h3><p>${esc(A.moves.options)}</p>` : ""}${A.moves.like.length ? `<h3>The past results most like this</h3><div class="full lk1">${A.moves.like.map((q) => linked({url: q.url, title: `${q.name}, ${q.when}`}, "row", `<span class="m s n">${esc(q.when)}</span><span>${esc(q.name)} <span class="m s">${q.phase}, ${q.won ? "worked" : "failed"}</span></span><span class="r ${q.move < 0 ? "down" : "up"}">${pct(q.move)}</span>`)).join("")}</div>` : ""}`);
  },
};

/* ---- clicks ---- */
/* The app's own tabs are the host's; one is opened as a reader would open it. */
function goTo(name) {
  try { [...window.parent.document.querySelectorAll('[role="tab"]')].find((t) => t.textContent.trim() === name)?.click(); } catch (e) { /* another origin */ }
}
function card(path) {
  const parts = path.split("/"), row = parts[0] === "assets" ? A.assets[parts[1]][+parts[2]] : A[parts[0]][+parts[1]];
  st.open = "card";
  drawer(`<h2>${esc(row.name)}</h2>${drugOf(row.drug) ? `<p class="acts top1"><button class="btn"${drugOf(row.drug)}>Open the drug card</button></p>` : ""}${parts[0] === "next" ? eventCard(row) : ""}${row.card}`);
}
function click(e) {
  const drug = e.target.closest("[data-drug]");
  if (drug && !e.target.closest("a")) { showDrug(drug.dataset.drug); return; }
  const b = e.target.closest("button, a");
  if (!b) return;
  const d = b.dataset;
  if (d.set) {
    st[d.set] = d.set === "last" ? +d.v : d.v;
    if (d.set === "from" && b.getAttribute("aria-pressed") === "true") st.from = "";
    if (d.set === "next") st.from = "";
    if (d.set === "next" || d.set === "from") next(); else { st.fresh = true; graph(); }
  }
  else if (d.drop) drop(d.drop);
  else if (d.open) { st.open = d.open; OPEN[d.open](); }
  else if (d.card) card(d.card);
  else if (d.go) goTo(d.go);
  else if (d.do && !asked) { asked = d.do; A.said = ""; openNote(); say({want: d.do}); }
  else if (d.link) window.open(d.link, "_blank", "noopener");
  else if (d.event && stacked()) { const u = events()[+d.event].url; if (u) window.open(u, "_blank", "noopener"); }
}
