/**
 * peers.js: the company against the others of its kind, one line a measure: every company as a
 * dot, this one lit, and its place in words. The server works the measures out and leaves out
 * any with too few companies behind it (footprint_peers.py).
 */
import * as core from "./core.js";
import {h} from "./dom.js";

const MOST = 6; // lines there is room for beside the map

/** One measure's companies as dots on a line, this one lit. */
export function strip(page, row) {
  const most = Math.max(...row.all.map(([, v]) => v), 0.01),
    at = (v) => `left:${((100 * v) / most).toFixed(1)}%`;
  return h(
    "span",
    {class: "peer-strip", "aria-hidden": "true"},
    row.all.filter(([ticker]) => ticker !== page.ticker).map(([, v]) => h("i", {style: at(v)})),
    h("i", {class: "is-own", style: at(row.value)}),
  );
}

/** The first few measures, each a button that turns to the view it comes from. Returns how many. */
export function renderPeers(host, page, turn) {
  const {rows = [], names = {}} = page.peers || {};
  host.textContent = "";
  for (const r of rows.slice(0, MOST)) {
    const [low] = r.all[0],
      [high] = r.all[r.all.length - 1];
    host.append(
      h(
        "button",
        {
          class: "peer",
          type: "button",
          "data-tone": r.tone || null,
          onclick: () => turn(r.view),
          title: `${r.label}: ${r.rank}. ${r.all.length} have a figure. Lowest ${names[low]}, highest ${names[high]}`,
        },
        h("span", {class: "peer-name"}, r.label),
        strip(page, r),
        h("b", null, core.tight(r.value)),
        h("span", {class: "peer-rank"}, r.rank),
      ),
    );
  }
  return Math.min(MOST, rows.length);
}
