// The Comps board: what a click does, what is asked of Python and when, and how the rows
// share the height. Python sends the companies at once and the other pages' figures when
// they are opened; what has arrived is kept here, so going back to a page asks for nothing.
import * as core from "../components.compsval.compsval/core.js";
import {start, say, $, $$, rem, stacked} from "./frame.js";
import {clamp} from "./kit.js";
import {S, K, P, A, D, bind, co, setCompanies, recall, keep, keepMetric, editPeer, resetPeers, derive, cohort, engineOf, indId} from "./state.js";
import {CHARTS} from "./charts.js";
import {bar, draw, pagesFor} from "./pages.js";

bind(core);

/* ---- where the reader was, kept while the browser tab is open */
const WHERE = "er.compsboard.v1";
function remember() {
  try { sessionStorage.setItem(WHERE, JSON.stringify({tab: S.tab, ind: S.ind, area: S.area, map: S.map})); } catch (e) { /* a convenience */ }
}
function where() {
  try { Object.assign(S, JSON.parse(sessionStorage.getItem(WHERE)) || {}); } catch (e) { /* a convenience */ }
}

/* ---- asking for what a page needs and the board does not hold */
let place = "", timer = 0, failed = new Set(), book = null;
const stamps = {}, held = new Set();       // each part's stamp, and the parts read from this book
/** The parts this page is drawn from that have not come, the open disease before the row of tiles. */
function wants() {
  const id = indId(), l = [];
  if (S.tab === "Indications") {
    l.push("index");
    if (D.index) l.push(`ind:${id}`, ...(S.end && S.end !== firstEnd(id) ? [`end:${id}:${S.end}`] : []), ...D.leading.map((i) => `score:${i}`));
  }
  if (S.tab === "Disease areas") l.push("areas");
  if (S.tab === "Pipelines") l.push("pipe", ...(engineOf(S.t) === "pharma" ? ["areas"] : []));
  return l.filter((w) => !held.has(w));
}
const firstEnd = (id) => ((D.inds.get(id) || {ends: []}).ends[0] || {}).key;
/** Ask once for each place the reader is in, and again on the timer while parts are out. */
function ask(again) {
  const need = wants().filter((w) => !failed.has(w)), here = JSON.stringify([S.tab, indId(), S.end, book, !!D.index]);
  if (!need.length || (here === place && !again)) return;
  place = here;
  clearTimeout(timer);
  say({action: "open", need});
}

/** What came: each part is kept, and the page is drawn again only where something is new. */
function take(d) {
  let fresh = false;
  const newer = (k, stamp) => { if (stamps[k] === stamp) return false; stamps[k] = stamp; fresh = true; return true; };
  if (d.book !== book) { book = d.book; held.clear(); }     // what is drawn stands until it is read again
  if (newer("companies", d.stamp)) setCompanies(d.companies);
  for (const [k, part] of Object.entries(d.parts || {})) {
    held.add(k);
    if (!newer(k, part.stamp)) continue;
    const [kind, id] = k.split(":"), x = part.data;
    if (kind === "index" || kind === "pipe") Object.assign(D, x);
    else if (kind === "score") D.scored.set(+id, x);
    else if (kind === "ind") D.inds.set(+id, x);
    else if (kind === "end") D.ends.set(k.slice(4).replace(":", "|"), x);
    else if (kind === "areas") D.areas = x;
  }
  if (newer("failed", (d.failed || []).join())) failed = new Set(d.failed || []);
  clearTimeout(timer);
  // Asks for nothing where the page is whole; otherwise the parts still out, or lost to an
  // answer that a click overtook.
  timer = setTimeout(() => ask(true), (d.waiting || []).length ? 1000 : 400);
  return fresh;
}

/* ---- drawing */
function paint() {
  if (!P || !co(S.t) || !window.innerWidth) return;
  const tabs = pagesFor(engineOf(S.t));
  if (!tabs.includes(S.tab)) S.tab = "Companies";
  derive();
  const had = document.activeElement, at = had?.dataset || {}, home = had?.closest?.("[data-p]")?.dataset.p, scrolled = $(".drop .scr")?.scrollTop || 0;
  const lost = wants().filter((w) => failed.has(w));
  $("#page").innerHTML = bar(tabs, K.BASES, A.setRows.length) + (lost.some((w) => !w.startsWith("score")) ? `<div class="lost"><span>Some of this page could not be read.</span><button class="btn" data-act="retry">Try again</button></div>` : "") + draw();
  fit();
  for (const el of $$("[data-chart]")) {
    const w = el.clientWidth, h = el.clientHeight;
    if (w > 20 && h > 20) el.innerHTML = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="group">${CHARTS[el.dataset.chart](w, h, rem())}</svg>`;
  }
  $("#tip").hidden = true;
  if (at.act) {
    const same = $$(`[data-act="${at.act}"]`).filter((e) => e.dataset.v === at.v);
    (same.find((e) => e.closest("[data-p]")?.dataset.p === home) || same[0])?.focus({preventScroll: true});
  }
  if (at.pick) $(`[data-pick="${at.pick}"]`)?.focus({preventScroll: true});
  if (scrolled && $(".drop .scr")) $(".drop .scr").scrollTop = scrolled;
  remember();
  ask();
}

/** Rows a short screen has no room for are taken off the end and counted; the company's own
 *  stays. A panel of words loses its last lines the same way. */
function fit() {
  if (stacked()) return;
  for (const tb of $$("[data-fit]")) {
    const rows = [...tb.children].filter((e) => !e.classList.contains("hd")), heads = $$(".hd", tb).reduce((q, e) => q + e.offsetHeight, 0);
    const n = Math.max(2, Math.floor((tb.clientHeight - heads) / (+tb.dataset.fit * rem())));
    if (rows.length <= n) continue;
    const cut = rows.slice(n - 1), mine = cut.find((e) => e.classList.contains("me"));
    if (mine) { const last = rows[n - 2]; last.remove(); cut.push(last); }
    for (const e of cut) if (e !== mine) e.remove();
    const more = document.createElement(tb.dataset.more ? "button" : "span");
    more.className = "s m more";
    if (tb.dataset.more) Object.assign(more.dataset, {act: "drop", v: tb.dataset.more});
    more.textContent = `${cut.length - (mine ? 1 : 0)} more`;
    tb.append(more);
  }
  for (const el of $$("[data-words]")) {
    const lines = [...el.children];
    let i = lines.length - 1;
    while (el.scrollHeight > el.clientHeight + 1 && i > 1) lines[i--].remove();
  }
}

/* ---- the reader's clicks */
let left = null;                           // the company just left, and when: the page may still name it
function go(t) {
  const was = cohort(S.t), engine = engineOf(S.t);
  Object.assign(S, {t, cmp: null, metric: null, drop: null, drug: null});
  if (cohort(t) !== was) Object.assign(S, {sort: null, preset: null, tsort: null});
  if (engineOf(t) !== engine) Object.assign(S, {area: null, ind: null, end: null});
}
const shut = () => { S.drop = null; };
const ACT = {
  tab: (v) => { Object.assign(S, {tab: v, cmp: null, table: false}); shut(); },
  map: (v) => { S.map = v; }, mv: (v) => { S.mv[S.tab] = v; }, low: (v) => { S.low[S.tab] = v; },
  basis: (v) => { S.basis = v; keep(); },
  metric: (v) => { S.metric = S.metric === v ? null : v; keepMetric(v); },
  sort: (v) => { S.sort = v; }, psort: (v) => { S.psort = v; }, tsort: (v) => { S.tsort = v; }, preset: (v) => { S.preset = v; S.tsort = null; },
  table: () => { S.table = !S.table; shut(); },
  drop: (v) => { S.drop = !v || S.drop === v ? null : v; },
  cmp: (v) => { S.cmp = (v === S.t && S.tab !== "Disease areas") || S.cmp === v ? null : v; S.table = false; },
  clear: () => { S.cmp = null; },
  focus: (v) => { if (v === S.t) return; left = {t: S.t, at: Date.now()}; go(v); say({action: "focus", ticker: v}); },
  ind: (v) => { Object.assign(S, {ind: +v, end: null, drug: null}); shut(); },
  area: (v) => { Object.assign(S, {area: v, cmp: null}); S.mv[S.tab] = "map"; shut(); },
  drug: (v) => { S.drug = +v; },
  card: (v) => { const x = D.inds.get(indId()), c = x && x.cands.find((q) => q.id === +v); if (c) say({action: "drug", ind: x.id, asset: c.id, name: c.n}); },
  peer: (v) => editPeer(v), reset: () => resetPeers(),
  retry: () => { failed = new Set(); stamps.failed = null; ask(true); },
};
const act = (b) => { ACT[b.dataset.act]?.(b.dataset.v); paint(); };
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b) act(b);
  else if (S.drop && !e.target.closest(".drop")) { shut(); paint(); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && (S.drop || S.table || S.cmp)) {
    if (S.drop) shut(); else if (S.table) S.table = false; else S.cmp = null;
    paint();
  }
  if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("g[data-act],tr[data-act]")) { e.preventDefault(); act(e.target); }
});
document.addEventListener("change", (e) => {
  const {pick} = e.target.dataset;
  if (pick === "ind") ACT.ind(e.target.value);
  if (pick === "end") S.end = e.target.value;
  if (pick) paint();
});
document.addEventListener("pointermove", (e) => {
  const t = e.target.closest?.("[data-tip]"), tip = $("#tip");
  tip.hidden = !t;
  if (!t) return;
  tip.textContent = t.dataset.tip;
  const r = tip.getBoundingClientRect(), below = e.clientY + 16;
  tip.style.left = clamp(e.clientX + 14, 6, innerWidth - r.width - 6) + "px";
  tip.style.top = Math.max(4, below + r.height > innerHeight ? e.clientY - r.height - 10 : below) + "px";
});
document.addEventListener("pointerleave", () => { $("#tip").hidden = true; });

let first = true;
start({
  render({data}) {
    if (!data) return false;
    let fresh = take(data);
    if (first) { first = false; recall(); where(); }
    if (S.live !== data.live) { S.live = data.live; fresh = true; }
    // An answer sent before the page has come round to a company chosen here names the last.
    const late = left && data.t === left.t && Date.now() - left.at < 20000;
    if (!late) left = null;
    if (!late && data.t !== S.t) { if (S.t) go(data.t); else S.t = data.t; fresh = true; }
    return fresh;
  },
  layout: paint,
});
