// The Forecast tab: what a hover, a click or a key does, and when each part is drawn again.
import {$, say, start, cover, uncover} from "./frame.js";
import {D, S, use, openYear, sorted} from "./core.js";
import {call, time, assets, value, need, range, DROPS} from "./panels.js";
import * as card from "./card.js";

/* ---- what the reader chose, kept while the browser tab lives; the year is each company's ---- */
const SAVED = "forecast-tab";
try {
  const was = JSON.parse(sessionStorage.getItem(SAVED) || "{}");
  for (const k of Object.keys(S)) if (k in was && k !== "yr") S[k] = was[k];
} catch (e) { /* a first visit */ }
const keep = () => { try { sessionStorage.setItem(SAVED, JSON.stringify(S)); } catch (e) { /* private window */ } };

/* ---- the tip ---- */
const T = $("tip");
let over = null;
function tip(el, x, y) {
  if (el !== over) { over = el; T.innerHTML = el.dataset.tip; T.hidden = false; }
  const r = T.getBoundingClientRect();
  T.style.left = Math.max(8, Math.min(innerWidth - r.width - 10, x + 16)) + "px";
  T.style.top = Math.max(8, y + 16 + r.height > innerHeight ? y - r.height - 12 : y + 16) + "px";
}
const notip = () => { T.hidden = true; over = null; };

/* ---- the page ---- */
/** The inputs behind the largest asset, for a company with room to show them. */
let few = null;
const lead = () => sorted(D.assets, (a) => a.ps, -1)[0];
const list = () => assets($("assets"), few?.id === lead()?.id ? few.inputs : null);
function draw() {
  if (!D) return;
  shut();
  call($("call"));
  // The right column first: the two panels that end where their rows do set the third's height.
  value($("value"));
  need($("need"));
  range($("range"));
  time($("time"));
  list();
  if (D.assets.length < 3 && D.assets.length && !few) { few = {id: lead().id, inputs: null}; say({card: lead().id, scenario: "base", quiet: true}); }
}

/* ---- a list that drops down over its column ---- */
let down = null;
function shut() { document.getElementById("drop")?.remove(); down = null; }
function drop(k) {
  const from = document.querySelector(`#board [data-dd="${down ? "more" : k}"]`) || document.querySelector(`[data-dd="${k}"]`), at = from?.getBoundingClientRect();
  shut();
  const {title, html, side, whole} = DROPS[k](), column = $(side), el = document.createElement("section");
  el.className = "drop";
  el.id = "drop";
  el.innerHTML = `<div class="h"><h2>${title}</h2><button class="x" data-shut>Close</button></div><div class="body">${html}</div>`;
  if (whole) el.style.cssText = "top:0;bottom:0";
  column.append(el);
  if (!whole && at) {
    // Under its button, or as high as it needs to be for the whole of it to show.
    const box = column.getBoundingClientRect(), tall = Math.min(el.offsetHeight, box.height), top = Math.max(0, Math.min(at.bottom - box.top + 4, box.height - tall));
    el.style.top = top + "px";
    el.style.maxHeight = box.height - top + "px";
  }
  down = k;
  el.querySelector("[data-shut]").focus({preventScroll: true});
}

/* ---- an asset's card ---- */
function openCard(id) {
  notip();
  shut();
  cover();
  if (!card.open(id)) { uncover(); return; }
  document.querySelector("#cc [data-close]").focus({preventScroll: true});
  // Covering the window takes the browser a frame; the pictures are drawn to its size.
  requestAnimationFrame(() => { if (card.C) card.draw(); });
}
function closeCard() {
  if (!card.C) return;
  card.shut();
  notip();
  uncover();
  say({closed: true});
}

/* ---- pointer and keys ---- */
document.addEventListener("mousemove", (e) => {
  const el = e.target.closest?.("[data-tip]");
  if (el) tip(el, e.clientX, e.clientY); else if (over) notip();
});
document.documentElement.addEventListener("mouseleave", notip);
document.addEventListener("focusin", (e) => {
  const el = e.target.matches?.("[data-tip]:focus-visible") ? e.target : null;
  if (el) { const r = el.getBoundingClientRect(); tip(el, r.left, r.bottom - 10); }
});
function choose(k, v) {
  if (k === "plot") { card.C.plot = v; card.time(); return; }
  if (k === "tab") { card.C.tab = v; card.lists(); return; }
  if (k === "scenario") { card.read(v); return; }
  shut();
  S[k] = k === "cum" ? +v : v;
  keep();
  if (k === "vv") { value($("value")); range($("range")); }
  else if (["m", "sp", "cum"].includes(k)) time($("time"));
  else { if (k === "ba") time($("time")); list(); }
}
document.addEventListener("click", (e) => {
  const q = (s) => e.target.closest(s);
  let b;
  if (card.C && (q("[data-close]") || e.target.id === "cc")) return closeCard();
  if ((b = q("[data-more]"))) { if (!q("a")) b.classList.toggle("op"); return undefined; }
  if ((b = q("[data-set]"))) return choose(b.dataset.set, b.dataset.v);
  if (q("#undo")) return card.undo();
  if (q("[data-edit]")) return say({edit: card.C.id, scenario: card.C.scenario});
  if (q("[data-excel]")) return card.excel();
  if (card.C) return undefined;
  if ((b = q("[data-dd]:not(select)"))) return down === b.dataset.dd ? shut() : drop(b.dataset.dd);
  if (q("[data-peers]")) { shut(); return say({peers: true}); }
  if ((b = q("[data-old]"))) { shut(); return say({old: +b.dataset.old}); }
  if ((b = q("[data-so]"))) {
    const k = b.dataset.so, all = down === "all";
    if (S.so === k) S.dir = -S.dir; else { S.so = k; S.dir = ["n", "nd", "loe"].includes(k) ? 1 : -1; }
    keep();
    list();
    if (all) drop("all");
    return undefined;
  }
  if ((b = q("[data-as]"))) return openCard(+b.dataset.as);
  if (q("[data-shut]")) return shut();
  if ((b = q("[data-yr]"))) { S.yr = +b.dataset.yr; time($("time")); return list(); }
  if (down && !q("#drop")) shut();
  return undefined;
});
document.addEventListener("input", (e) => { if (e.target.dataset?.lever) card.slide(e.target, false); });
document.addEventListener("change", (e) => {
  const el = e.target;
  if (el.dataset?.lever) card.slide(el, true);
  else if ("pick" in (el.dataset || {})) openCard(+el.value);
  else if (el.dataset?.sel) { S[el.dataset.sel] = el.value; keep(); list(); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { if (card.C) closeCard(); else shut(); notip(); }
  if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("[data-yr]")) { e.preventDefault(); S.yr = +e.target.dataset.yr; time($("time")); list(); }
});

let stamp = null, asked = null, round = null, soon = 0, wait = 400;
start({
  /** Take what Python sent. True when the page itself has to be drawn again. */
  render(args) {
    const fresh = args.stamp !== stamp && !!args.board;
    if (fresh) {
      const other = D?.t !== args.board.t;
      stamp = args.stamp;
      use(args.board);
      card.forget();
      if (other || !D.years.forecast.concat(D.years.reported).includes(S.yr)) S.yr = openYear();
      few = null;
      // An edit made from an open card changes the page beneath it: the card stays, on the new figures.
      if (card.C) {
        const a = D.assets.find((q) => q.id === card.C.id);
        if (other || !a) closeCard(); else { card.C.a = a; if (!args.card) card.open(a.id, card.C.scenario); }
      }
    }
    if (args.card) {
      card.take(args.card);
      if (few?.id === args.card.id && args.card.scenario === "base") { const first = !few.inputs; few.inputs = args.card.inputs; if (first && !fresh && !card.C) list(); }
      if (args.card.open && args.card.open !== asked) { asked = args.card.open; if (!card.C) openCard(args.card.id); }
    }
    card.save(args.file);
    // What was still running is asked for again after each answer, a little later each time.
    if (args.board) D.late = args.board.late;
    if (D?.late.length && args.round !== round && !(card.C && !card.C.x)) {
      round = args.round;
      clearTimeout(soon);
      soon = setTimeout(() => { if (!document.hidden && D.late.length && !card.waiting()) say({again: true}); }, wait);
      wait = Math.min(wait * 1.4, 6000);
    } else if (!D?.late.length) wait = 400;
    return fresh;
  },
  layout: draw,
  resized: () => { if (card.C) card.draw(); },
});
document.addEventListener("visibilitychange", () => { if (!document.hidden && D?.late.length) say({again: true}); });
