// The Catalysts tab: what a click does. Every company's page is one payload, so choosing,
// filtering and opening ask Python for nothing; only recording an outcome does.
import { $, $$, start, tell } from "./frame.js";
import { S, cur, fresh, hold, picked } from "./core.js";
import { card, draw, drop, list, rail, time } from "./panels.js";
import { full } from "./sheet.js";

let company = null,
  drawn = "";

function shut() {
  $("#over").hidden = true;
  $("#over").innerHTML = "";
  $(".drop")?.remove();
  S.arm = null;
}
const sheetOpen = () => !$("#over").hidden;

function pick(id) {
  S.id = id;
  $$(".rw.on, .gate.on").forEach((e) => e.classList.remove("on"));
  $$(`[data-id="${CSS.escape(id)}"]`).forEach((e) => e.classList.add("on"));
  card();
}

/** The list for a new filter, and a selection that is still on it. */
function refilter() {
  S.page = 0;
  list();
  const l = picked();
  if (l.length && !l.some((r) => r.id === S.id)) pick(l[0].id);
}

/** Met or missed: the first press asks, the second sends it to Python, which records it. */
function recordOutcome(key) {
  if (S.sent) return;
  if (S.arm !== key) S.arm = key;
  else {
    const [what, id, outcome] = key.split("|");
    S.arm = null;
    S.sent = { key, nonce: `${Date.now()}-${Math.random().toString(36).slice(2)}` };
    tell({ do: what, id: Number(id), outcome, nonce: S.sent.nonce });
  }
  redrawControls();
}
/** The record controls again, wherever they are on show, with the sheet kept where it was read to. */
function redrawControls() {
  const open = $(".drop")?.dataset.key;
  if (sheetOpen()) {
    const at = $(".sheet .in").scrollTop;
    full();
    $(".sheet .in").scrollTop = at;
  } else {
    rail();
    if (open) drop(open);
  }
  $(`[data-rec="${CSS.escape(S.arm || "")}"]`)?.focus({ preventScroll: true });
}

const PRESS =
  "[data-rec],[data-id],[data-month],[data-cell],[data-view],[data-show],[data-sort],[data-pg],[data-clear],[data-drop],[data-full],[data-shut]";
document.addEventListener("click", (e) => {
  if (!company) return;
  if (e.target.id === "over") return shut();
  const t = e.target.closest(PRESS);
  if (S.arm && !t?.dataset.rec) {
    S.arm = null;
    if (!t) redrawControls();
  }
  if (!t) return;
  const d = t.dataset;
  if (d.rec) recordOutcome(d.rec);
  else if ("shut" in d) shut();
  else if ("full" in d) full();
  else if (d.drop) drop(d.drop);
  else if (d.id) pick(d.id);
  else if (d.view) {
    S.view = d.view === "area" ? "area" : "value";
    if (d.view !== "area") S.span = +d.view;
    S.month = null;
    S.area = "";
    time();
    refilter();
  } else if (d.show) {
    S.show = d.show;
    refilter();
  } else if (d.sort) {
    S.sort = d.sort;
    refilter();
  } else if (d.pg) {
    S.page += +d.pg;
    list();
  } else if (d.month) {
    S.month = S.month === d.month ? null : d.month;
    S.show = "all";
    time();
    refilter();
  } else if (d.cell) {
    const [area, month] = d.cell.split("|"),
      same = S.month === month && S.area === area;
    S.area = same ? "" : area;
    S.month = same ? null : month;
    S.show = "all";
    time();
    refilter();
  } else if ("clear" in d) {
    S.month = null;
    time();
    refilter();
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "area") {
    S.area = e.target.value;
    S.page = 0;
    refilter();
  }
});
document.addEventListener("keydown", (e) => {
  if (!company) return;
  if (e.key === "Escape") return shut();
  const row = e.target.closest?.(".rw");
  if (!row) return;
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    pick(row.dataset.id);
  }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const l = $$(".rw"),
      next = l[l.indexOf(row) + (e.key === "ArrowDown" ? 1 : -1)];
    if (next) {
      next.focus();
      pick(next.dataset.id);
    }
  }
});

const tip = $("#tip");
document.addEventListener("pointermove", (e) => {
  const t = e.target.closest?.("[data-tip]");
  if (!t || !t.dataset.tip || e.pointerType === "touch") {
    tip.hidden = true;
    return;
  }
  if (tip.dataset.of !== t.dataset.tip) {
    tip.dataset.of = t.dataset.tip;
    tip.innerHTML = t.dataset.tip;
  }
  tip.hidden = false;
  const b = tip.getBoundingClientRect(),
    below = e.clientY + 18;
  tip.style.left = Math.max(6, Math.min(innerWidth - b.width - 8, e.clientX + 14)) + "px";
  tip.style.top = Math.max(4, below + b.height > innerHeight ? e.clientY - b.height - 12 : below) + "px";
});
document.addEventListener("pointerleave", () => {
  tip.hidden = true;
});

/** The page again for new data or a new size, with what the reader has open left open. */
function paint() {
  if (!window.innerWidth) return;
  const open = $(".drop")?.dataset.key,
    sheet = sheetOpen();
  draw();
  if (open) drop(open);
  if (sheet) full();
}

start({
  render({ data, done }) {
    const now = JSON.stringify(data);
    const answered = company && S.sent && done === S.sent.nonce;
    if (now === drawn && !answered) return; // the same page again: leave it as it is
    drawn = now;
    const kept = company?.t === data.t ? S : null;
    if (company && !kept) shut();
    company = data;
    hold(data, kept || fresh(data));
    if (answered) {
      S.sent = null;
      if (cur()?.id !== S.id) shut();
    }
    if (!data.rows.some((r) => r.id === S.id)) S.id = fresh(data).id;
    paint();
  },
  layout() {
    if (company) paint();
  },
});
