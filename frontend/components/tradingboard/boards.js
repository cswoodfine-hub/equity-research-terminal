// The boards that come ready made. Each is fitted to the company: one that spends more than it
// earns gets its cash, one with few dated events gives the space to something else, and a
// panel with nothing on file for it makes way for one that has.

import {panel as p, row, col} from "./tree.js";

const events = (d) => (d?.next?.length ?? 9);
const drivers = (d) => (d?.report?.drivers || []).length;
export const burns = (d) => !!(d?.runway?.runway_months && d.runway.burn_annual < 0);
export const priced = (d) => (d?.paths || []).some((q) => q.r.some((r) => r[1] >= 0.005));

/* Until a company is read, its board is laid out as if everything were on file. */
const lacks = (d, value) => !!d?.whole && !(value?.length ?? value);

/** `d` is the company's payload (absent until it is read), `trust` whether the audit lets its
    value be rated, `peers` the companies closest to it in size. */
export const READY = {
  Opportunities: () =>
    row([40, 60], col([46, 31, 23], p("funnel"), p("waiting"), p("record")), col([60, 40], p("cases"), p("moves"))),
  Overview: (d, {trust}) =>
    row([64, 36],
      col([60, 40], p("price"), row([54, 46], p("fundamentals"), p("news"))),
      col(!trust ? [25, 25, 36, 14] : events(d) < 5 ? [34, 21, 31, 14] : [34, 24, 29, 13],
        p("check"), p("next"), p(lacks(d, d?.hold) ? "trades" : "positioning"), p("ask"))),
  Readouts: (d) =>
    row([66, 34],
      col(events(d) < 5 ? [42, 58] : [62, 38],
        p("impact"),
        row([44, 56], p(priced(d) ? "options" : burns(d) ? "days" : "trades"), p(burns(d) ? "cash" : "days"))),
      col([34, 53, 13], p("price", null, {span: "3M"}), p("like"), p("ask"))),
  Results: (d) => {
    const none = lacks(d, d?.report?.report), grown = !lacks(d, d?.trendQ) || (d?.trendA || []).length > 1;
    const left = none
      ? col([46, 54], p("fundamentals"), p(grown ? "trend" : "trades"))
      : burns(d)
        ? col([25, 34, 41], p("results"), p("trend"), p("cash"))
        : col(drivers(d) > 4 ? [50, 50] : drivers(d) ? [42, 58] : [30, 70], p("results"), p("trend"));
    const right = [[31, p(d?.grow ? "growth" : "next")], [32, p("news")], [24, p("filings")], [13, p("ask")]]
      .filter(([, n]) => n.p !== "filings" || !lacks(d, d?.filings));
    return row([36, 34, 30],
      left,
      col([47, 53], p(lacks(d, d?.report?.history) ? "price" : "four"), p("days")),
      col(right.map(([w]) => w), ...right.map(([, n]) => n)));
  },
  Compare: (d, {peers}) => {
    const pins = peers.slice(0, 2).map((t) => p("price", t, {span: "3M"}));
    return row([60, 40],
      col([46, 54], p("compare"), p("peers")),
      pins.length > 1 ? col([50, 50], row([50, 50], ...pins), p("buyouts")) : p("buyouts"));
  },
};
