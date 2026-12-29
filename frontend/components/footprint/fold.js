/**
 * fold.js: keeps the fact sheet on one screen. A list that would run off the bottom holds its
 * last rows back and says how many, and a plant's section closes to one line that still gives
 * its answer. A click gives either back, and what is less important gives way to it. What the
 * reader has asked for is kept in ``opened``, a set of keys, for as long as the panel is on
 * one thing.
 *
 * In a narrow window the sheet stands under the map at its full height and the page scrolls. It
 * is shortened there too, to about a screen, so that what matters is not far apart.
 */

import {h, icon} from "./dom.js";

const LINE = 28;                    // the height of the line that says how many are held back
const UNDER = 900;                  // the height a sheet under the map is shortened to

/** Rows that may be held back, down to ``least`` of them. A list with twice the ``weight`` of
 * another stays about twice as long. */
export function folding(key, rows, {least = 1, weight = 1, cls = ""} = {}) {
  const kept = rows.flat(Infinity).filter(Boolean);
  if (!kept.length) return null;
  return h("div", {class: `fold ${cls}`.trim(), "data-key": key, "data-least": least, "data-weight": weight}, kept);
}

/** A section that may close to one line. ``brief`` is that line: the section's answer, so that
 * closing it hides detail and not the point. ``rank`` is its place in the queue: the highest
 * number closes first. */
export function part(key, title, rank, opened, brief, kids, aside = null) {
  const body = h("div", {class: "part-body", id: `part-${key}`}, kids);
  const button = h("button", {class: "cap-btn", type: "button", "aria-expanded": "true", "aria-controls": body.id, onclick: () => {
    const shut = body.hidden;
    opened.delete(`part:${key}`);
    opened.delete(`shut:${key}`);
    opened.add(`${shut ? "part" : "shut"}:${key}`);
    foldTo(button.closest(".sheet"), opened);
    button.scrollIntoView({block: "nearest"});
  }}, h("span", {class: "cap-name"}, title), h("span", {class: "cap-brief"}, brief), aside, icon("down"));
  const box = h("section", {class: "part is-part", "data-key": key, "data-rank": rank}, h("h3", {class: "cap"}, button), body);
  box.turn = (open) => { body.hidden = !open; box.classList.toggle("is-shut", !open); button.setAttribute("aria-expanded", String(open)); };
  return box;
}

/** A line that opens more under it, as its button and its box. One that is ``spare`` stands
 * open by itself wherever the sheet has room for it. */
export function disclose(key, label, opened, kids, spare = false) {
  const box = h("div", {class: "disclosed", "data-key": key, "data-spare": spare, hidden: !opened.has(key)}, kids);
  const button = h("button", {class: "disclose", type: "button", "aria-expanded": String(opened.has(key)), onclick: () => {
    if (box.hidden) opened.add(key); else opened.delete(key);
    show(button, box, box.hidden);
    if (!box.hidden) box.scrollIntoView({block: "nearest"});
  }}, icon("down"), label);
  box.button = button;
  return {button, box};
}
function show(button, box, open) { box.hidden = !open; button.setAttribute("aria-expanded", String(open)); }

/** Make the sheet fit its room: lists shorten first, the longest before the others, and then
 * sections close, the least important before the others and what the reader opened last. In the
 * smallest window the lines then move closer together, and a list may shorten to one row. */
export function foldTo(host, opened) {
  const under = getComputedStyle(host).overflowY === "visible";
  const over = () => host.clientHeight > 0 && host.scrollHeight > (under ? UNDER : host.clientHeight) + 1;
  const asked = [...opened];
  const parts = [...host.querySelectorAll(".is-part")].map((box) => {
    const at = asked.indexOf(`part:${box.dataset.key}`);
    return {box, rank: at < 0 ? Number(box.dataset.rank) : -1 - at, open: !opened.has(`shut:${box.dataset.key}`)};
  });
  for (const p of parts) p.box.turn(p.open);
  const lists = [...host.querySelectorAll(".fold")].map((box) => {
    const old = box.querySelector(":scope > .fold-more");
    if (old) old.remove();
    const rows = [...box.children], home = parts.find((p) => p.box.contains(box));
    for (const row of rows) row.hidden = false;
    return {box, rows, n: rows.length, least: Number(box.dataset.least), weight: Number(box.dataset.weight), rank: home ? home.rank : 0,
      whole: opened.has(box.dataset.key), inside: Boolean(home), more: null};
  });
  const spare = [...host.querySelectorAll('.disclosed[data-spare="true"]')];
  for (const box of spare) show(box.button, box, true);
  if (over()) for (const box of spare) show(box.button, box, false);

  /** How many rows to hold back next: one, or two where one would free no more than the line
   * that says so takes. None where the list is as short as it may be. */
  const step = (l, least) => {
    if ((l.whole && l.inside) || l.n - 1 < least || !l.box.offsetHeight) return 0;
    if (l.more || l.rows[l.n - 1].offsetHeight > LINE + 6) return 1;
    return l.n - 2 >= least ? 2 : 0;
  };
  const shorten = (least) => {
    while (over()) {
      const can = lists.filter((l) => step(l, least(l)));
      if (!can.length) break;
      const list = can.reduce((a, b) => (b.n / b.weight > a.n / a.weight ? b : a));
      cut(host, list, list.n - step(list, least(list)), opened);
    }
  };
  host.classList.remove("is-tight");
  shorten((l) => l.least);
  // One section stays open, unless the panel has its answer above them (``data-lead``).
  const queue = parts.filter((p) => p.open).sort((a, b) => b.rank - a.rank), last = host.querySelector("[data-lead]") ? 0 : 1;
  while (over() && queue.length > last) queue.shift().box.turn(false);
  // Where that is not enough the lines move closer together, and then a list may keep one row.
  host.classList.toggle("is-tight", over());
  shorten(() => 1);
  // The last cut can free more than was needed: give back what fits, where it matters most.
  for (const list of lists.filter((l) => l.more).sort((a, b) => a.rank - b.rank || b.weight - a.weight)) {
    while (!over() && list.n < list.rows.length) {
      const was = list.n;
      cut(host, list, was + 1, opened);
      if (over()) cut(host, list, list.rows.length, opened);
      if (over()) { cut(host, list, was, opened); break; }
    }
  }
  // Outside a section, a list the reader has opened is shown whole and closes nothing else.
  for (const list of lists) if (list.more && list.whole) cut(host, list, list.rows.length, opened);
  for (const box of spare) if (opened.has(box.dataset.key)) show(box.button, box, true);
}

/** Show the first ``n`` rows of a list, and under them how many are held back. */
function cut(host, list, n, opened) {
  list.n = n;
  list.rows.forEach((row, i) => { row.hidden = i >= n; });
  if (n === list.rows.length) { if (list.more) list.more.remove(); list.more = null; return; }
  if (!list.more) {
    list.text = h("span", null);
    list.more = h("div", {class: "fold-more"}, h("button", {class: "disclose", type: "button", onclick: () => {
      const home = list.box.closest(".is-part"), next = list.rows[list.n];
      opened.add(list.box.dataset.key);
      if (home) { opened.delete(`part:${home.dataset.key}`); opened.add(`part:${home.dataset.key}`); }
      foldTo(host, opened);
      const to = next.matches("button, a") ? next : next.querySelector("button, a");
      if (to) to.focus({preventScroll: true});
    }}, icon("down"), list.text));
    list.box.append(list.more);
  }
  list.text.textContent = `${list.rows.length - n} more`;
}
