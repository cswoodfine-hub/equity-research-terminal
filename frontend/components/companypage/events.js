// What happened, as both pages draw it: a colour for each kind of event, and labels that
// never cross. A mark is {e: the event, x, y}; `g` is the plot's {r: the type size, left}.
import {esc} from "./core.js";

export const EVENTS = {
  approval: ["#62B08F", "Approval"], refused: ["#E07C65", "Turned down"], readout: ["#A89DE0", "Readout"],
  deal: ["#D9B26B", "Deal"], results: ["#B9C5C6", "Results"], loe: ["#C98A4B", "Exclusivity"],
};
const FIRST_LABELLED = {readout: 0, approval: 1, refused: 0, deal: 2, loe: 3, results: 4};

/* Labels over the events, the ones that matter most placed first, in up to `rows` rows, each
   beside its own stem and across nobody else's. An event with no room keeps its dot. */
export function eventLabels(marks, g, stop, rows = 3) {
  const placed = [], row = 1.35 * g.r, out = [];
  for (const m of [...marks].sort((p, q) => FIRST_LABELLED[p.e.kind] - FIRST_LABELLED[q.e.kind] || q.x - p.x)) {
    const w = m.e.label.length * 0.515 * g.r + 0.9 * g.r;
    let spot = null;
    for (let q = 0; q < rows && !spot; q += 1) {
      for (const side of [1, -1]) {
        const a = side > 0 ? m.x : m.x - w, b = a + w;
        if (a < g.left || b > stop - 4) continue;
        if (placed.some((o) => (o.q === q && a < o.b && b > o.a) || (o.q > q && m.x > o.a + 1 && m.x < o.b - 1)
          || (o.q < q && o.x > a + 1 && o.x < b - 1) || Math.abs(o.x - m.x) < 2)) continue;
        spot = {q, a, b, x: m.x, side};
        break;
      }
    }
    if (!spot) continue;
    placed.push(spot);
    const ty = 1.25 * g.r + spot.q * row, c = EVENTS[m.e.kind][0];
    out.push(`<line class="fd" x1="${m.x}" x2="${m.x}" y1="${ty - 0.75 * g.r}" y2="${m.y - 7}" stroke="${c}" stroke-opacity=".55"/><text class="fd w" x="${m.x + spot.side * 0.45 * g.r}" y="${ty}" text-anchor="${spot.side > 0 ? "start" : "end"}" style="fill:${c}">${esc(m.e.label)}</text>`);
  }
  return out.join("");
}
