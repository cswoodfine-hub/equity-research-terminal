// The board's arithmetic and wording. Pure: nothing here touches the page.

/** What is being drawn: the board, its companies and their order, and the reader's choices. */
export let G = null, C = {}, O = [];
export const S = {w: "y", col: "move", sort: "w", wk: "lead", yrs: 2, ww: 30};
export function use(board) { G = board; C = board?.cos || {}; O = board?.order || []; }

export const WINDOWS = {
  d: ["Day", "on the day"], w: ["Week", "over a week"], m1: ["1 month", "over a month"],
  m3: ["3 months", "over three months"], y: ["1 year", "over a year"],
};
export const TONE = {approval: "#62B08F", deal: "#D9B26B", trial: "#ABA2DE", fda: "#5B9BE6", fail: "#E07C65", plain: "#A9B5B8"};
export const GROUP = {pharma: "Big pharma", biotech: "Biotech", cellgene: "Cell and gene"};

export const E = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c],
  );
export const pc = (v, d = 1) =>
  v == null
    ? "no data"
    : (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v * 100).toFixed(Math.abs(v) >= 0.9995 ? 0 : d) + "%";
export const cl = (v) => (v == null ? "m" : v < 0 ? "down" : v > 0 ? "up" : "");
export const MO = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
export const dm = (s) => (s ? `${+s.slice(8, 10)} ${MO[+s.slice(5, 7) - 1]}` : "");
export const my = (s) => `${MO[+s.slice(5, 7) - 1]} ${s.slice(0, 4)}`;
export const bn = (v) =>
  v >= 1000
    ? `$${(v / 1000).toFixed(2)}tn`
    : v >= 100
      ? `$${v.toFixed(0)}bn`
      : v >= 1
        ? `$${v.toFixed(1)}bn`
        : `$${(v * 1000).toFixed(0)}mm`;
export const mon = (v) =>
  v == null ? "" : v >= 1000 ? v.toLocaleString("en-US", {maximumFractionDigits: 0}) : v.toFixed(2);
export const mv = (c) => ({d: c.d1, w: c.w, m1: c.m1, m3: c.m3, y: c.y})[S.w];
export const mix = (a, b, t) =>
  "#" +
  [1, 3, 5]
    .map((i) =>
      Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t)
        .toString(16)
        .padStart(2, "0"),
    )
    .join("");
export const heat = (v, m) =>
  v == null
    ? "#1A282D"
    : mix(
        "#1D2B30",
        v < 0 ? "#B34A33" : "#3F8F6F",
        Math.min(1, 0.18 + 0.82 * Math.pow(Math.min(1, Math.abs(v) / m), 0.75)),
      );
export const span = () => {
  const s = S.w === "d" ? G.dates[G.dates.length - 2] : G.starts[S.w];
  let i = G.dates.findIndex((d) => d >= s);
  return G.dates.length - Math.max(0, i);
};
export const ser = (c) => c.cl.slice(-Math.min(span(), c.cl.length));
export const path = (a, x, y) => a.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join("");
export const spark = (a, w, h, col, p = 2) => {
  if (a.length < 2) return "";
  const lo = Math.min(...a),
    hi = Math.max(...a) || 1,
    x = (i) => (i * w) / (a.length - 1),
    y = (v) => p + (h - 2 * p) * (1 - (v - lo) / (hi - lo || 1));
  return `<path d="${path(a, x, y)}" fill="none" stroke="${col}" stroke-width="1.5" stroke-linejoin="round"/>`;
};
export function idx() {
  const n = span(),
    d = G.dates.slice(-n),
    m = O.filter((t) => C[t].cl.length >= n),
    s = Object.fromEntries(
      m.map((t) => {
        const a = C[t].cl.slice(-n);
        return [t, a.map((v) => (v / a[0]) * 100)];
      }),
    );
  const avg = d.map((_, i) => m.reduce((q, t) => q + s[t][i], 0) / m.length);
  const al = (b) => {
    const M = new Map(b);
    let l = null;
    const a = d.map((k) => (l = M.get(k) ?? l));
    const z = a.find((v) => v != null);
    return a.map((v) => (v == null ? 100 : (v / z) * 100));
  };
  return {d, m, s, avg, b: al(G.bench.closes), k: al(G.market)};
}
export const last = (a) => a[a.length - 1];
export const heat2 = (v, m) =>
  v == null
    ? "transparent"
    : mix("#111B1F", v < 0 ? "#A8462F" : "#3F8F6F", Math.min(0.82, 0.14 + 0.7 * Math.min(1, Math.abs(v) / m)));
export const q85 = (a) => {
  a = a
    .filter((v) => v != null)
    .map(Math.abs)
    .sort((x, y) => x - y);
  return Math.max(0.01, a[Math.floor(a.length * 0.85)] || 0.1);
};
export const clean = (s) => s.replace(/,? (including|with|and|for|in|of)$/, "");
/** The first sentences of a text, never cutting at a drug's decimal point. */
export const first = (s, n = 1) => {
  const a = (s || "").replace(/([a-z)\d%]{2}[.!?]) (?=[A-Z0-9])/g, "$1\u0001").split("\u0001");
  return a.slice(0, n).join(" ");
};
export const bm = (v) =>
  v == null
    ? ""
    : Math.abs(v) >= 1e6
      ? `$${(v / 1e6).toFixed(2)}tn`
      : Math.abs(v) >= 99500
        ? `$${(v / 1e3).toFixed(0)}bn`
        : Math.abs(v) >= 1000
          ? `$${(v / 1e3).toFixed(1)}bn`
          : Math.abs(v) >= 10
            ? `$${v.toFixed(0)}mm`
            : v > 0
              ? `$${v.toFixed(1)}mm`
              : "nil";
export const sg = (v) =>
  (v < 0 ? "−" : "") +
  (Math.abs(v) >= 1000
    ? Math.abs(v).toLocaleString("en-US", {maximumFractionDigits: 0})
    : Math.abs(v) >= 100
      ? Math.abs(v).toFixed(0)
      : Math.abs(v).toFixed(2));
export const cap1 = (s) => s.charAt(0).toUpperCase() + s.slice(1),
  cut = (s, n) => {
    s = String(s);
    return s.length > n ? s.slice(0, n - 1).replace(/[\s,(]+$/, "") + "…" : s;
  };
export const tc = (n) => (/^[A-Z]{5,}$/.test(n) ? n[0] + n.slice(1).toLowerCase() : n);
export const p0 = (v) => (Math.abs(v) < 0.0005 ? "0.0%" : pc(v));
/** Boxes for a map of the group, largest first, as square as they will go. `items` carry
 * `a`, the area each should have; the areas add up to W times H. */
export function treemap(items, W, H) {
  const out = [];
  let x = 0,
    y = 0,
    w = W,
    h = H,
    q = items.slice();
  while (q.length) {
    const s = Math.min(w, h);
    let row = [],
      best = 1e9;
    while (q.length) {
      const r = [...row, q[0]],
        sum = r.reduce((z, i) => z + i.a, 0),
        wst = Math.max(...r.map((i) => Math.max((s * s * i.a) / (sum * sum), (sum * sum) / (s * s * i.a))));
      if (wst > best) break;
      best = wst;
      row = r;
      q.shift();
    }
    const sum = row.reduce((z, i) => z + i.a, 0),
      th = sum / s;
    let o = 0;
    row.forEach((i) => {
      const l = i.a / th;
      out.push(w >= h ? {...i, x, y: y + o, w: th, h: l} : {...i, x: x + o, y, w: l, h: th});
      o += l;
    });
    if (w >= h) {
      x += th;
      w -= th;
    } else {
      y += th;
      h -= th;
    }
  }
  return out;
}
/** Priced readouts and decisions still ahead, within `years`. One whose odds are settled, or
 * that moves a big company by less than 0.2%, has nothing to show. */
export const stakesAhead = (years = S.yrs) => {
  const end = new Date(G.today);
  end.setFullYear(end.getFullYear() + years);
  const last = end.toISOString().slice(0, 10), least = G.engine === "pharma" ? 0.002 : 0;
  return G.stakes.filter((s) => s.p < 0.995 && s.w - s.f >= least && s.d.length >= 7 &&
    s.d.slice(0, 10) >= G.today.slice(0, s.d.length) && s.d <= last);
};
/** The stories the ranked week draws, each with its first company in the group. */
export const ranked = (n) => G.stories.slice(0, n).map((i) => ({
  ...i, c: TONE[i.tone] || TONE.plain, t: i.tk.find((z) => C[z]),
  who: i.tk[0] === "ALL" ? "All" : i.tk.slice(0, 3).join(" "),
}));
/** Sector stories about companies outside the group that the ranked week does not show. */
export const beyond = (told, n) => {
  const shown = new Set(told.map((i) => i.si));
  return G.sector.map((x, si) => ({...x, si, c: TONE[x.tone] || TONE.plain}))
    .filter((x) => x.tier < 4 && !x.tk.some((t) => C[t]) && !shown.has(x.si)).slice(0, n);
};
/** Every sector story of the fortnight about companies outside the group, by the day of the
    briefing that carried it, newest first; ``kind`` keeps one kind. */
export const sectorDays = (kind = "") => {
  const out = [];
  beyond([], Infinity).filter((x) => !kind || KIND[kind].test(x.kw)).forEach((x) => {
    if (out.at(-1)?.d !== x.d) out.push({d: x.d, rows: []});
    out.at(-1).rows.push(x);
  });
  return out;
};
export const KIND = {Trials: /Trial/, Regulators: /Approval|Regulator|Rejection|FDA|Policy|Labels/, Deals: /Deal/, Financing: /Financing/, Market: /Market|Moves/};

/* ---- what to watch ---- */
export const SIG = {Data: "#62B08F", Management: "#ABA2DE", Ownership: "#A9B5B8", Policy: "#D9B26B", Deals: "#D9B26B"};
const inDays = (n) => { const d = new Date(`${G.today}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
/** The dated events of the next ``days`` days, and what has just happened or is late. One
    with no date is in the whole list alone. */
export const watching = (days) => { const end = inDays(days); return G.watch.filter((r) => r.st !== "ahead" || r.by <= end); };
/** The ``n`` of them most worth a line, still in date order. A signal that has a row keeps
    one: with every stake in, trial readouts alone would fill the panel. */
export const worth = (rows, n) => {
  const ranked = rows.map((r, i) => [r.k, i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]).map((x) => x[1]);
  const pick = ranked.slice(0, n), sig = (i) => rows[i].sig;
  for (const i of ranked.slice(n)) {
    if (rows[i].k < 2 || pick.some((j) => sig(j) === sig(i))) continue;
    const out = pick.findLastIndex((j) => rows[j].st === "ahead" && pick.filter((q) => sig(q) === sig(j)).length > 1);
    if (out >= 0) pick.splice(out, 1, i);
  }
  return rows.filter((_, i) => pick.includes(i));
};

/** The board's rows in the order picked, and how many of them beat the sector fund's week. */
export const boardRows = () => {
  const key = {w: (t) => -(C[t].w ?? -9), y: (t) => -(C[t].y ?? -9), nw: (t) => -C[t].nw,
    nx: (t) => (C[t].nx ? C[t].nx.iso : "9")}[S.sort];
  const rows = O.slice().sort((a, b) => {
    const p = key(a), q = key(b);
    return p < q ? -1 : p > q ? 1 : (C[b].w ?? -9) - (C[a].w ?? -9);
  });
  return {rows, ahead: S.sort === "w" ? rows.filter((t) => C[t].w > G.bench.week).length : -1};
};
