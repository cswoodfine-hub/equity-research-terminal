// The Financials tab: what a click does, and how the columns share the height. Both bases are
// in the payload, so nothing here asks Python for anything.
import {start, $, rem, stacked} from "./frame.js";
import {axisOf, esc} from "./core.js";
import {lead, biz, draw, products, productsOf, profit, readouts, landed, year, cashDebt, group, head} from "./panels.js";

const FRESH = {view: "income", stmt: "income", lens: "abs"};
const S = {t: null, basis: "Q", ...FRESH};
let d = null, ax = null, hot = null, pinned = null, every = null;

/** A choice the company cannot honour falls back to one it can. */
function settle() {
  if (!d[S.basis]) S.basis = d.Q ? "Q" : "A";
  ax = axisOf(d, S.basis);
  if (ax && S.view.includes(":")) {
    const [statement, key] = S.view.split(":");
    if (!ax.lines[statement].some((l) => l.k === key)) S.view = "income";
  }
  if (ax && !ax.lines[S.stmt].length) S.stmt = ["income", "balance", "cashflow"].find((k) => ax.lines[k].length) || "income";
  if (ax && S.lens === "share" && S.stmt !== "balance" && !ax.base[S.stmt].some((v) => v > 0)) S.lens = "abs";
  if (pinned !== null && (!ax || pinned > ax.last)) pinned = null;
  hot = null;
}

/** The middle column with room for `cap` products. */
function middle(cap) {
  const sold = products(d, ax, S, cap), made = profit(d, ax, S), outs = readouts(d);
  every = sold && sold.drop;
  return [sold?.html, made?.html, !sold && outs?.html, landed(d)].filter(Boolean)
    .map((html) => `<section class="p" style="flex:none">${html}</section>`).join("");
}

function paint() {
  settle();
  const waits = d.clin && d.run.cash_out, held = (productsOf(d, S.basis) || {rows: []}).rows.length;
  let cap = Math.min(held, 14);
  $("#page").innerHTML = lead(d, ax, S) + biz(d, ax, S) + `<div class="col" id="mid">${middle(cap)}</div>
    <div class="col"><section class="p" style="flex:${waits ? "34 1 0" : "0 0 auto"}">${year(d)}</section>
    <section class="p" style="flex:${d.clin ? 30 : 32} 1 0">${cashDebt(d, ax)}</section>
    <section class="p" style="flex:none">${group(d)}</section></div>`;
  if (!stacked()) {
    // As many products as the column holds, then rows as tall as it allows.
    const M = $("#mid"), fs = rem(), gap = parseFloat(getComputedStyle(M).rowGap) || 0;
    const need = () => [...M.children].reduce((a, p) => a + p.offsetHeight, 0) + (M.children.length - 1) * gap;
    M.style.setProperty("--rh", "1.52rem");
    while (need() > M.clientHeight + 0.5 && cap > 3) M.innerHTML = middle(--cap);
    const rows = M.querySelectorAll(".rw").length, free = M.clientHeight - need();
    const most = d.rep.history.length ? 2.3 : 3.2;
    if (rows) M.style.setProperty("--rh", Math.max(1.3, Math.min(1.52 + free / rows / fs, most)).toFixed(3) + "rem");
    M.lastElementChild.style.flex = "1 0 auto";
  }
  fit();
}

/** Statement rows take what they need and the drawing over them the rest. */
function fit() {
  const A = $("#ax");
  if (!A) return;
  const fs = rem(), H = A.clientHeight, n = +$("#st").dataset.rows;
  A.style.setProperty("--lw", Math.max(11.6 * fs, A.clientWidth - 1.4 * fs - ax.n * 8 * fs) + "px");
  const free = H - 3.55 * fs - Math.max(H * 0.33, 120);
  $("#st").style.setProperty("--srh", Math.max(fs * 1.2, Math.min(free / Math.max(n, 14.5), fs * 1.85)) + "px");
  mark();
}

/** The period pointed at, or the one pinned: the drawing's key and the column's shade. */
function mark() {
  const i = hot ?? pinned, band = $("#band");
  if (!band) return;
  draw(d, ax, S, $("#draw"), i);
  band.hidden = i === null;
  if (i === null) return;
  const box = $("#ax").getBoundingClientRect(), cell = $(".per").children[i + 1].getBoundingClientRect();
  band.style.left = cell.left - box.left + "px";
  band.style.width = cell.width + "px";
  band.classList.toggle("pin", hot === null);
}

function under(e) {
  if (!$("#ax")) return null;
  const i = [...$(".per").children].slice(1).findIndex((c) => {
    const r = c.getBoundingClientRect();
    return e.clientX >= r.left && e.clientX < r.right;
  });
  return i < 0 ? null : i;
}

const shut = () => $(".drop")?.remove();
function line(key) {
  if (S.view === key) S.view = "income";
  else { S.view = key; S.stmt = key.split(":")[0]; }
  paint();
}

document.addEventListener("click", (e) => {
  const on = (s) => e.target.closest(s);
  let b;
  if (on("a")) return;
  if ((b = on("[data-set]"))) {
    const {set, v} = b.dataset;
    S[set] = v;
    if (set === "view" && !v.includes(":")) S.stmt = v === "cash" ? "cashflow" : "income";
    if (set === "basis") pinned = null;
    paint();
    $(`[data-set="${set}"][data-v="${CSS.escape(v)}"]`)?.focus({preventScroll: true});
  } else if ((b = on("[data-drop]"))) {
    const o = document.createElement("div");
    o.className = "drop";
    o.innerHTML = head("Every product", "", '<button class="all" data-shut>Close</button>') + `<div>${every()}</div>`;
    b.closest(".col").append(o);
    $("[data-shut]", o).focus();
  } else if (on("[data-shut]") || (!on(".drop") && $(".drop"))) shut();
  else if ((b = on(".sr[data-line],.tile[data-line]"))) line(b.dataset.line);
  else if (on("#draw")) {
    const i = under(e);
    if (i !== null) { pinned = pinned === i ? null : i; hot = null; mark(); }
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") shut();
  if ((e.key === "Enter" || e.key === " ") && e.target.matches(".sr[data-line]")) {
    e.preventDefault();
    line(e.target.dataset.line);
  }
});
document.addEventListener("pointermove", (e) => {
  const t = e.target.closest?.("[data-tip]"), tip = $("#tip");
  tip.hidden = !t;
  if (t) {
    tip.textContent = t.dataset.tip;
    const r = tip.getBoundingClientRect(), below = e.clientY + 18;
    tip.style.left = Math.max(6, Math.min(e.clientX + 14, innerWidth - r.width - 8)) + "px";
    tip.style.top = Math.max(4, below + r.height > innerHeight ? e.clientY - r.height - 12 : below) + "px";
  }
  const i = e.target.closest?.("#ax") ? under(e) : null;
  if (i !== hot && ax) { hot = i; mark(); }
});
document.addEventListener("pointerleave", () => { $("#tip").hidden = true; if (hot !== null) { hot = null; mark(); } });

let drawn = "";
start({
  render({data}) {
    // Python sends the same page again on every rerun: what the reader has open stays open.
    const now = JSON.stringify(data);
    if (now === drawn) return;
    drawn = now;
    d = data;
    if (d.t !== S.t) { Object.assign(S, FRESH, {t: d.t, basis: d.Q ? "Q" : "A"}); pinned = null; }
    if (window.innerWidth) paint();
  },
  layout() { if (d) paint(); },
});
