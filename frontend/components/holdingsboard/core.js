// The Holdings board's data, arithmetic and wording. Pure: nothing here touches the page.

/** What is drawn: the payload `D` (backend/holdings_board.py) and the reader's choices `S`. */
export let D = null, A = {}, R = [], TH = [], T = {};
export const S = {amt: "gbp", ch: "i", win: "all", map: "ret", sort: "th", th: null, tp: 0};

const COL = {healthcare: "#62B08F", technology: "#5B9BE6", utilities: "#8B7FC7", "basic materials": "#C98A4B",
  "index funds": "#4FB3BF", energy: "#D9B26B", "financial services": "#8D9EA5", industrials: "#A9B56B",
  "consumer cyclical": "#D98BA5", "consumer defensive": "#7FA8A0", "communication services": "#ABA2DE", "real estate": "#B08D74"};
const SPARE = ["#5B9BE6", "#C98A4B", "#8B7FC7", "#4FB3BF", "#D98BA5", "#A9B56B"];
export const CASH = "#5d7078", GOLD = "#D9B26B", UP = "#62B08F", DOWN = "#E07C65", OURS = "#E07C65";

export function use(payload) {
  D = payload; A = D.acct; T = {};
  R = D.rows.map((r, k) => ({...r, k, w: A.inv ? r.val / A.inv : 0}));
  for (const r of R) {
    const t = (T[r.th] ??= {k: r.th, val: 0, cost: 0, n: 0});
    t.val += r.val; t.cost += r.cost || 0; t.n += 1;
  }
  TH = Object.values(T).sort((a, b) => b.val - a.val);
  let spare = 0;
  TH.forEach((t, i) => {
    const known = COL[t.k.toLowerCase()];
    Object.assign(t, {i, ret: t.cost ? t.val / t.cost - 1 : null, c: known || SPARE[spare++ % SPARE.length],
      name: known ? t.k[0] + t.k.slice(1).toLowerCase() : t.k});
  });
  if (S.th && !T[S.th]) S.th = null;
}

export const E = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
export const MO = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
/** "2026-12-29" as "29 Dec". */
export const dm = (s) => (s && s.length >= 10 ? `${+s.slice(8, 10)} ${MO[+s.slice(5, 7) - 1]}` : "");
/** "2027-06-30" as "Jun 2027": a result's day is never known better than its month. */
export const my = (s) => (s && s.length >= 7 ? `${MO[+s.slice(5, 7) - 1]} ${s.slice(0, 4)}` : "");
export const back = (day, n) => new Date(Date.parse(day) - n * 864e5).toISOString().slice(0, 10);
export const last = (a) => a[a.length - 1];
export const cl = (v) => (v == null ? "m" : v < 0 ? "down" : "up");
const sg = (v, on) => (v < 0 ? "−" : on && v > 0 ? "+" : "");
export const pc = (v, d = 1, on = true) => (v == null ? "no data" : sg(v, on) + Math.abs(v * 100).toFixed(d) + "%");
const SIGN = {GBP: "£", USD: "$", EUR: "€", CAD: "C$", AUD: "A$"};
export const sym = (cur) => SIGN[cur] || `${cur || ""} `;
export const hid = () => S.amt === "pct";
/** An amount in the account's currency or, while amounts are hidden, as a share of the account. */
export const gb = (v, on = false) => {
  if (v == null) return "no data";
  if (hid()) return pc(v / A.total, Math.abs(v / A.total) < 0.01 ? 2 : 1, on);
  const digits = Math.abs(v) < 100 ? 2 : 0;
  return sg(v, on) + sym(A.cur) + Math.abs(v).toLocaleString("en-GB", {minimumFractionDigits: digits, maximumFractionDigits: digits});
};
/** A share price in its own quote: pence for a London line. */
export const px = (v, c) => {
  if (v == null) return "no data";
  if (c === "GBX" || c === "GBp") return `${v.toLocaleString("en-GB", {maximumFractionDigits: v < 100 ? 1 : 0})}p`;
  return (v < 0 ? "−" : "") + sym(c) + Math.abs(v).toLocaleString("en-GB", {minimumFractionDigits: 2, maximumFractionDigits: Math.abs(v) < 1 ? 3 : 2});
};
export const mix = (a, b, t) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("");
export const heat = (v, m) => (v == null ? "#1A282D" : mix("#1D2B30", v < 0 ? "#B34A33" : "#3F8F6F", Math.min(1, 0.18 + 0.82 * Math.pow(Math.min(1, Math.abs(v) / m), 0.75))));
export const bad = (v) => (v < 0 ? "#B34A33" : "#3F8F6F");
export const path = (a, x, y) => a.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join("");
/** A series with each gap carrying the value before it, and the first value back to the start. */
export const filled = (a) => {
  let held = a.find((v) => v != null);
  return a.map((v) => (held = v ?? held));
};
/** A step for an axis that gives no more than `most` lines over `span`. */
export const nice = (span, most = 5) => {
  const raw = (span || 1) / most, m = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((k) => k * m).find((k) => k >= raw * 0.999);
};
export const nth = (n) => n + (n % 100 > 10 && n % 100 < 14 ? "th" : ({1: "st", 2: "nd", 3: "rd"})[n % 10] || "th");

/** Boxes for a map, largest first, as square as they will go. `items` carry `v`, their size. */
export function squares(items, X, Y, W, H) {
  const out = [], total = items.reduce((s, i) => s + i.v, 0);
  if (!total || W <= 0 || H <= 0) return out;
  const k = (W * H) / total, sum = (r) => r.reduce((q, i) => q + i.v * k, 0);
  const worst = (r, s) => { const t = sum(r); return Math.max(...r.map((i) => Math.max((s * s * i.v * k) / (t * t), (t * t) / (s * s * i.v * k)))); };
  let a = items.slice();
  while (a.length) {
    const s = Math.min(W, H), r = [a[0]];
    let n = 1;
    while (n < a.length && worst([...r, a[n]], s) <= worst(r, s)) r.push(a[n++]);
    const t = sum(r) / s;
    let p = 0;
    for (const i of r) {
      const l = (i.v * k) / t;
      out.push(W >= H ? {...i, x: X, y: Y + p, w: t, h: l} : {...i, x: X + p, y: Y, w: l, h: t});
      p += l;
    }
    if (W >= H) { X += t; W -= t; } else { Y += t; H -= t; }
    a = a.slice(n);
  }
  return out;
}

const up = (a, b) => (b ?? -1e9) - (a ?? -1e9);
const ORDER = {th: (a, b) => T[a.th].i - T[b.th].i || b.val - a.val, val: (a, b) => b.val - a.val, gain: (a, b) => up(a.gain, b.gain),
  ret: (a, b) => up(a.ret, b.ret), pick: (a, b) => up(a.pick, b.pick), wk: (a, b) => up(a.wk, b.wk)};
/** The holdings in the order picked, and only the theme picked where one is. */
export const sorted = () => R.slice().sort(ORDER[S.sort]).filter((r) => !S.th || r.th === S.th);

export const covered = () => R.filter((r) => r.m || r.model_ticker);
/** A 12-month value or a target against the price it was set beside. */
export const against = (v, price) => (v == null || !price ? null : v / price - 1);
/** The same in words: a value at or below nil is said, never turned into a percentage. */
export const said = (v, price, d = 0) => (v == null ? "no value" : v <= 0 ? "below nil" : pc(against(v, price), d));
export const callTone = (c) => (/buy/i.test(c) ? "#4C9A7A" : /sell/i.test(c) ? "#B34A33" : "#50646c");
/** The results ahead that would move the holdings most, in date order. */
export function results(rows, n) {
  const many = covered().length > 1, size = (g) => (g.u || 0) - (g.m || 0);
  return rows.flatMap((r) => (r.g || []).map((g) => ({...g, t: many ? r.t : "", r: r.k}))).filter((g) => Math.abs(size(g)) >= 0.005)
    .sort((a, b) => Math.abs(size(b)) - Math.abs(size(a))).slice(0, n).sort((a, b) => (a.d < b.d ? -1 : 1));
}

/** What each trade did, a line a step: its fills, or the price that was wanted. */
export function steps(t) {
  if (t.k !== "placed") return [t.non, t.entry == null ? "" : `Wanted ${t.side === "sell" ? "to sell " : ""}${dm(t.at)} at ${px(t.entry, t.cur)}`].filter(Boolean);
  const one = (f) => `${f.side === "sell" ? (t.left > 1e-6 ? "Sold some" : "Sold") : "Bought"} ${dm(f.d)} at ${px(f.p, t.cur)}${hid() || !f.v || f.side === "sell" ? "" : `, ${sym(f.vc)}${f.v.toLocaleString("en-GB", {maximumFractionDigits: 0})}`}`;
  if (!t.fills.length) return ["No fill recorded"];
  if (t.fills.length === 1) return [one(t.fills[0])];
  return [one(t.fills[0]), one(last(t.fills)) + (t.fills.length > 2 ? `, ${t.fills.length - 2} between` : "")];
}
