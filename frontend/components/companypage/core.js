// What the company page's charts work out before anything is drawn: the bars of each time
// frame, where a moment sits among them, the window on screen, and the shape of a drawing.
// No DOM here, so node runs the tests (frontend/tests/companypage).

export const FRAMES = [
  ["5m", "5m", "5-minute"], ["15m", "15m", "15-minute"], ["30m", "30m", "30-minute"],
  ["1h", "1h", "1-hour"], ["4h", "4h", "4-hour"],
  ["day", "Day", "Daily"], ["week", "Week", "Weekly"], ["month", "Month", "Monthly"],
];
export const FRAME_KEYS = FRAMES.map((f) => f[0]);
export const frameName = (k) => FRAMES[FRAME_KEYS.indexOf(k)][2];
export const isIntraday = (k) => FRAME_KEYS.indexOf(k) < 5;

// A range opens at the time frame that reads best over it. Sessions for the two shortest,
// days back from the last bar for the rest.
export const RANGES = {
  "1D": {frame: "5m", sessions: 1}, "5D": {frame: "15m", sessions: 5}, "1M": {frame: "1h", days: 31},
  "3M": {frame: "day", days: 92}, "1Y": {frame: "day", days: 366}, "5Y": {frame: "week", days: 1827},
  "10Y": {frame: "month", days: 3653},
};

const MIN = 6e4, DAY = 1440;
/* The daily bar stands at four in the afternoon, so a mark made on it falls inside that
   day's session on an intraday view. */
export const DAY_MINUTE = 960;

export const dayMinutes = (day) => Date.parse(day.slice(0, 10) + "T00:00:00Z") / MIN + DAY_MINUTE;
export const barMinutes = (stamp) =>
  stamp.length > 10 ? Date.parse(stamp.slice(0, 16).replace(" ", "T") + ":00Z") / MIN : dayMinutes(stamp);
export const dayOf = (t) => new Date(t * MIN).toISOString().slice(0, 10);
export const clockOf = (t) => new Date(t * MIN).toISOString().slice(11, 16);
export const addDays = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);

/** The sector's close beside each daily bar: its own day's, or the last one before it where
    the fund did not trade. Null before the first. */
export function withSector(daily, sector) {
  let i = -1;
  return daily.map((b) => {
    while (i + 1 < sector.length && sector[i + 1][0] <= b.d) i += 1;
    return {...b, s: i >= 0 ? sector[i][1] : null};
  });
}

/** Rows [stamp, open, high, low, close, volume] as bars, a row with a missing price left out. */
export function toBars(rows, stamped = (s) => barMinutes(s)) {
  const out = [];
  for (const [stamp, o, h, l, c, v] of rows || []) {
    if (c == null) continue;
    const t = stamped(stamp);
    const open = o ?? c;
    out.push({t, d: dayOf(t), o: open, h: h ?? Math.max(open, c), l: l ?? Math.min(open, c), c, v: v ?? null});
  }
  return out;
}

function groupKey(frame) {
  if (frame === "15m" || frame === "30m") {
    const size = parseInt(frame, 10);
    return (b) => Math.floor(b.t / size);
  }
  if (frame === "4h") {
    // Counted from the session's own first bar, whenever that exchange opens.
    let day = null, start = 0;
    return (b) => {
      if (b.d !== day) { day = b.d; start = b.t; }
      return `${b.d}/${Math.floor((b.t - start) / 240)}`;
    };
  }
  if (frame === "week") return (b) => Math.floor((Math.floor(b.t / DAY) + 3) / 7);
  if (frame === "month") return (b) => b.d.slice(0, 7);
  return null;
}

/** The bars of one time frame, from the daily, hourly or five-minute bars it is made of:
    first open, highest high, lowest low, last close, volume added up. */
export function barsFor(frame, {day, hour, five}) {
  const base = !isIntraday(frame) ? day : frame === "1h" || frame === "4h" ? hour : five;
  const key = groupKey(frame);
  if (!key) return base || [];
  const out = [];
  let last;
  for (const b of base || []) {
    const k = key(b);
    if (k !== last) { out.push({...b}); last = k; continue; }
    const a = out[out.length - 1];
    a.h = Math.max(a.h, b.h);
    a.l = Math.min(a.l, b.l);
    a.c = b.c;
    a.v = a.v == null ? b.v : a.v + (b.v ?? 0);
    a.s = b.s;
    // A week or a month is named by its last session; an intraday bar by its first minute.
    if (!isIntraday(frame)) { a.t = b.t; a.d = b.d; }
  }
  return out;
}

/** Bars are drawn evenly spaced, so nights and weekends take no room. These two turn a
    moment into a place among the bars and back; past either end the average spacing runs on. */
const spacing = (S) => (S.length > 1 ? (S[S.length - 1].t - S[0].t) / (S.length - 1) : DAY);
export function indexAt(S, t) {
  const n = S.length, gap = spacing(S);
  if (t <= S[0].t) return (t - S[0].t) / gap;
  if (t >= S[n - 1].t) return n - 1 + (t - S[n - 1].t) / gap;
  let a = 0, b = n - 1;
  while (b - a > 1) { const m = (a + b) >> 1; if (S[m].t <= t) a = m; else b = m; }
  return a + (t - S[a].t) / (S[b].t - S[a].t);
}
export function timeAt(S, i) {
  const n = S.length, gap = spacing(S);
  if (i <= 0) return S[0].t + i * gap;
  if (i >= n - 1) return S[n - 1].t + (i - n + 1) * gap;
  const a = Math.floor(i);
  return S[a].t + (i - a) * (S[a + 1].t - S[a].t);
}

/** How many of the newest bars a range shows. */
export function barsInRange(S, range) {
  const r = RANGES[range];
  if (!S.length) return 0;
  let from;
  if (r.sessions) {
    const days = [...new Set(S.map((b) => b.d))];
    from = days[Math.max(0, days.length - r.sessions)];
  } else from = addDays(S[S.length - 1].d, -r.days);
  const i = S.findIndex((b) => b.d >= from);
  return S.length - Math.max(0, i);
}

/** The ranges the daily history can fill, give or take six weeks. A company listed last year
    is not offered ten. */
export function rangesHeld(daily) {
  if (!daily.length) return [];
  const held = (daily[daily.length - 1].t - daily[0].t) / DAY;
  const all = Object.keys(RANGES);
  const fits = all.filter((k) => !RANGES[k].days || RANGES[k].days <= held + 45);
  return fits.length < 4 ? all.slice(0, 5) : fits;
}

/** A scale step that gives at most `most` gridlines: 1, 2, 2.5 or 5 of a power of ten. */
export function niceStep(span, most = 6) {
  if (!(span > 0)) return 1;
  const raw = span / most, p = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].find((m) => m * p >= raw - 1e-12) * p;
}
export const decimalsFor = (step) => [0, 1, 2, 3, 4].find((p) => Math.abs(step * 10 ** p - Math.round(step * 10 ** p)) < 1e-6) ?? 4;

/** The last value recorded on or before a day, or null before the first. */
export function valueOn(record, day) {
  let a = 0, b = record.length - 1, got = null;
  while (a <= b) { const m = (a + b) >> 1; if (record[m][0] <= day) { got = record[m][1]; a = m + 1; } else b = m - 1; }
  return got;
}

/** What a measured move says: the two prices, the change, the days, and the sector's own
    change where both ends are daily closes it has a figure for. */
export function measure(p, q, daily) {
  const [a, b] = p[0] <= q[0] ? [p, q] : [q, p];
  const side = ([t, c]) => {
    const onDay = t % DAY === DAY_MINUTE;
    const bar = onDay ? daily.find((x) => x.d >= dayOf(t)) : null;
    return {t, c, d: dayOf(t), daily: onDay, s: bar ? bar.s : null};
  };
  const x = side(a), y = side(b);
  return {from: x, to: y, change: y.c / x.c - 1, days: Math.round((Date.parse(y.d) - Date.parse(x.d)) / 864e5),
          sector: x.s && y.s && x.d !== y.d ? y.s / x.s - 1 : null};
}

const POINTS = {line: 2, level: 1, zone: 2, measure: 2, note: 1, pen: 2};
/** Drawings as they were saved, anything else dropped. */
export function readDrawings(raw) {
  return (Array.isArray(raw) ? raw : []).filter((d) => d && POINTS[d.k] && Array.isArray(d.p) && d.p.length >= POINTS[d.k]
    && d.p.every((p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1])) && (d.k !== "note" || d.s));
}

/** The change over a run of [day, price, sector] rows, the sector's where both ends have it. */
export function returns(rows) {
  if (rows.length < 2) return null;
  const a = rows[0], z = rows[rows.length - 1];
  return {own: z[1] / a[1] - 1, sector: a[2] && z[2] ? z[2] / a[2] - 1 : null};
}

/** A smooth line through the points that never rises above or falls below them. */
export function smooth(q) {
  const m = [], N = q.length, o = [`${q[0][0].toFixed(1)} ${q[0][1].toFixed(1)}`];
  const d = q.slice(1).map((p, i) => (p[1] - q[i][1]) / (p[0] - q[i][0]));
  for (let i = 0; i < N; i += 1) m[i] = i === 0 ? d[0] : i === N - 1 ? d[N - 2] : d[i - 1] * d[i] <= 0 ? 0 : (2 * d[i - 1] * d[i]) / (d[i - 1] + d[i]);
  for (let i = 1; i < N; i += 1) {
    const h = (q[i][0] - q[i - 1][0]) / 3;
    o.push(`C${(q[i - 1][0] + h).toFixed(1)} ${(q[i - 1][1] + m[i - 1] * h).toFixed(1)} ${(q[i][0] - h).toFixed(1)} ${(q[i][1] - m[i] * h).toFixed(1)} ${q[i][0].toFixed(1)} ${q[i][1].toFixed(1)}`);
  }
  return o.join("");
}

/* ---- words ---- */
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2026-12-24" as 24 Dec 2026, "2026-12" as Dec 2026. */
export function dayWords(d, year = true) {
  if (!d) return "";
  const [y, m, q] = d.split("-");
  return [q ? String(+q) : null, MONTHS[m - 1], year ? y : null].filter(Boolean).join(" ");
}
export const num = (x, p = 2) => (x < 0 ? "\u2212" : "") + Math.abs(x).toLocaleString("en-GB", {minimumFractionDigits: p, maximumFractionDigits: p});
export const pct = (x, p = 1) => (Math.abs(x * 100) < 0.5 * 10 ** -p ? "" : x < 0 ? "\u2212" : "+") + num(Math.abs(x) * 100, p) + "%";
/** A price at the places it trades in: two, or four below a dollar. */
export const price = (x) => num(x, Math.abs(x) < 1 ? 4 : 2);
export const volume = (v) => (v == null ? "no free data" : v >= 1e9 ? num(v / 1e9, 2) + "bn" : v >= 1e6 ? num(v / 1e6, 1) + "mm" : v >= 1e3 ? num(v / 1e3, 0) + "k" : num(v, 0));
export const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");

/* Our 12-month target is green above the price and red below it (Charles, 29 Dec 2026). */
export const aimInk = (value, now) => (value < now ? "#E07C65" : "#62B08F");
/* ---- the drug card's lists and years (drug.js) ---- */
/** Items packed into pages of `room`, in order. A heading (`head`) never ends a page. */
export function packed(items, room) {
  const pages = [[]];
  let left = room;
  for (const it of items) {
    let page = pages[pages.length - 1];
    if (it.h > left && page.length) {
      const carried = page[page.length - 1].head && page.length > 1 ? [page.pop()] : [];
      page = [...carried];
      pages.push(page);
      left = room - carried.reduce((n, q) => n + q.h, 0);
    }
    page.push(it);
    left -= it.h;
  }
  return pages;
}
/** The years a drug's chart draws: every one from the first reported to the last forecast that
    still sells, each {y, v, past}; a year between with nothing on file is a gap (v null). */
export function salesYears(sales) {
  const all = new Map([...sales.past.map(([y, v]) => [y, {y, v, past: true}]), ...sales.ahead.map(([y, v]) => [y, {y, v, past: false}])]);
  const most = Math.max(...[...all.values()].map((q) => q.v), 0);
  const seen = [...all.keys()].sort((a, b) => a - b);
  while (seen.length > 2 && !all.get(seen[seen.length - 1]).past && all.get(seen[seen.length - 1]).v < most * 0.004) seen.pop();
  while (seen.length > 2 && all.get(seen[0]).v <= most * 0.0005) seen.shift();
  return seen.length ? Array.from({length: seen[seen.length - 1] - seen[0] + 1}, (_, i) => all.get(seen[0] + i) || {y: seen[0] + i, v: null, past: seen[0] + i < (sales.ahead[0]?.[0] ?? 9999)}) : [];
}
