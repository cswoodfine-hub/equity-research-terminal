// What happened, as both pages draw it: a colour and a letter for each kind of event, and
// one row of marks under the chart, so nothing sits on the price itself. A mark is
// {e: the event, j: its bar, x}; days too close to tell apart share one mark.
import {dayWords, esc, pct} from "./core.js";

export const EVENTS = {
  approval: ["#62B08F", "Approval", "A"], refused: ["#E07C65", "Turned down", "X"], readout: ["#A89DE0", "Readout", "R"],
  deal: ["#D9B26B", "Deal", "D"], results: ["#8FA3AA", "Results", "Q"], loe: ["#C98A4B", "Exclusivity", "P"],
};
const MATTERS = {readout: 0, refused: 0, approval: 1, deal: 2, loe: 3, results: 4};

/** Marks nearer than `gap` pixels to the first of a group join it, the ones that matter most
    first. Returns [{x, all}], left to right. */
export function lane(marks, gap) {
  const out = [];
  for (const m of [...marks].sort((p, q) => p.x - q.x)) {
    const at = out[out.length - 1];
    if (at && m.x - at.from < gap) at.all.push(m); else out.push({from: m.x, all: [m]});
  }
  for (const c of out) {
    c.x = (c.from + c.all[c.all.length - 1].x) / 2;
    c.all.sort((p, q) => MATTERS[p.e.kind] - MATTERS[q.e.kind] || q.x - p.x);
  }
  return out;
}

/** The words over a mark. `moveOf(event)` is [the share move, whether it was that very day]. */
export function eventWords(all, moveOf, more = "") {
  const kind = (e) => `<span style="color:${EVENTS[e.kind][0]}">${EVENTS[e.kind][1]}</span> <span class="m">${dayWords(e.date)}</span>`;
  const moved = ([v, same], long) => (v == null ? "" : `${long ? `<br><span class="m">Shares ${same ? "that day" : "next session"}</span>` : ""} <b class="${v < 0 ? "down" : "up"}">${pct(v)}</b>`);
  if (all.length === 1) { const e = all[0].e; return `${kind(e)}<br><b>${esc(e.label)}</b><br>${esc(e.text)}${moved(moveOf(e), true)}${e.url ? more : ""}`; }
  const rest = all.length - 5;
  return all.slice(0, 5).map(({e}) => `<div class="evl">${kind(e)}${moved(moveOf(e))}<br><b>${esc(e.label)}</b></div>`).join("") + (rest > 0 ? `<div class="m">and ${rest} more here</div>` : "");
}
