// The Holdings tab on one screen, and a holding's or a trade's card over the whole window.
import {$, rem, say, start, cover, uncover} from "./frame.js";
import {D, S, use} from "./core.js";
import * as W from "./draw.js";

let stamp = null, plot = null, back = null;
const T = $("tip");
function tip(e, html) {
  T.innerHTML = html;
  T.hidden = false;
  T.style.left = `${Math.max(8, Math.min(innerWidth - T.offsetWidth - 8, e.clientX + 14))}px`;
  T.style.top = `${Math.max(8, e.clientY + T.offsetHeight + 20 > innerHeight ? e.clientY - T.offsetHeight - 10 : e.clientY + 16)}px`;
}
const notip = () => { T.hidden = true; };
const field = (id) => $(id).querySelector(".f"), fill = (id, make) => {
  const f = field(id);
  if (f && f.clientWidth > 60 && f.clientHeight > 40) f.innerHTML = make(f.clientWidth, f.clientHeight, rem());
};

function trades() {
  const fit = Math.max(1, Math.floor(($("trades").clientHeight - rem() * 2.6) / (rem() * 7.6)));
  $("trades").innerHTML = W.trades(fit);
  $("trades").querySelectorAll(".tc").forEach((c) => c.classList.toggle("tight", c.scrollHeight > c.clientHeight + 1));
  $("trades").querySelectorAll("[data-plot]").forEach((f) => { f.innerHTML = W.tradeSvg(D.tr[+f.dataset.plot], f.clientWidth, f.clientHeight); });
}
function account() {
  $("acct").innerHTML = W.acctHead();
  plot = null;
  fill("acct", (w, h, u) => (plot = W.acctPlot(w, h, u)).html);
}
function map() { $("map").innerHTML = W.mapHead(); fill("map", W.mapPlot); }
function hold() { $("hold").innerHTML = W.holdHead(); fill("hold", (w, h, u) => W.holdRows(h, u)); }
function cov() {
  $("cov").innerHTML = W.covHead();
  $("cov").querySelectorAll("[data-rng]").forEach((q) => {
    const m = D.rows[+q.dataset.rng].m, plain = "plain" in q.dataset;
    if (m) q.innerHTML = W.range(m, q.clientWidth, rem() * (plain ? 1.5 : 3.3), plain);
  });
  fill("cov", (w, h, u) => W.covRows(h, u));
}
function made() { $("made").innerHTML = W.madeHead(); fill("made", W.madePlot); }
function draw() {
  if (!D) return;
  notip();
  $("bar").innerHTML = W.bar();
  trades(); account(); map(); hold(); cov(); made();
  $("themes").innerHTML = W.themes();
}

/* ---- the cards ---- */
function fit() {
  const k = $("cc").firstElementChild;
  if (!k) return;
  k.style.zoom = 1;
  k.style.zoom = Math.min(1.35, (innerWidth - 40) / k.offsetWidth, (innerHeight - 30) / k.offsetHeight);
}
function open([html, accent], from) {
  back = from;
  notip();
  cover();
  $("cc").innerHTML = `<div class="k9" style="--a:${accent}">${html}</div>`;
  $("cc").hidden = false;
  fit();
  requestAnimationFrame(fit);          // once more at the size the window has given the frame
  $("cc").querySelector("[data-close]").focus({preventScroll: true});
}
function shut() {
  if ($("cc").hidden) return;
  $("cc").hidden = true;
  $("cc").innerHTML = "";
  uncover();
  if (back) document.querySelector(back)?.focus({preventScroll: true});
  back = null;
}

document.addEventListener("mousemove", (e) => {
  const t = e.target.closest?.("[data-tip]"), hit = e.target.id === "hit" && plot;
  if (hit) {
    const i = plot.at(e.clientX - field("acct").getBoundingClientRect().left);
    $("xh").innerHTML = plot.mark(i);
    tip(e, plot.tip(i));
    return;
  }
  if ($("xh")?.innerHTML) $("xh").innerHTML = "";
  if (t) tip(e, t.dataset.tip); else notip();
});
document.addEventListener("mouseleave", () => { notip(); if ($("xh")) $("xh").innerHTML = ""; });
document.addEventListener("click", (e) => {
  const q = (s) => e.target.closest(s);
  let b;
  if (e.target.id === "cc" || q("[data-close]")) return shut();
  if (q("[data-lock]")) { $("board").hidden = true; return say({lock: true}); }
  if ((b = q("[data-sw] button"))) { S[b.parentElement.dataset.sw] = b.dataset.v; return draw(); }
  if ((b = q("[data-page]"))) { S.tp = +b.dataset.page; return trades(); }
  if ((b = q("[data-sort]"))) { S.sort = b.dataset.sort; return hold(); }
  if ((b = q("[data-th]"))) {
    S.th = S.th === b.dataset.th ? null : b.dataset.th;
    map(); hold();
    $("themes").innerHTML = W.themes();
    return undefined;
  }
  if ((b = q("[data-h]"))) return open(W.card(+b.dataset.h), `[data-h="${b.dataset.h}"]`);
  if ((b = q("[data-tr]"))) return open(W.tradeCard(+b.dataset.tr), `[data-tr="${b.dataset.tr}"]`);
  return undefined;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") shut();
  if ((e.key === "Enter" || e.key === " ") && e.target.matches?.(".tile")) { e.preventDefault(); open(W.card(+e.target.dataset.h), `[data-h="${e.target.dataset.h}"]`); }
});

/* Reading this page asks Python for nothing, so it says now and then that it is in use, or
   the passcode would lock it under the reader (holdings_lock.py). */
let told = Date.now();
for (const kind of ["mousemove", "keydown", "click", "touchstart", "wheel"]) document.addEventListener(kind, () => {
  if (Date.now() - told > 150000) { told = Date.now(); say({alive: true}); }
}, {passive: true});

start({
  layout: draw,
  resized: fit,
  render(args) {
    if (!args.board || args.stamp === stamp) return !stamp;
    stamp = args.stamp;
    use(args.board);
    $("board").hidden = false;
    return true;
  },
});
