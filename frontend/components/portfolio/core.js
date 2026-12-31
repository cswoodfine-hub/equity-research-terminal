// The page's arithmetic and wording with no drawing in it: figures as text, dates, what guards a
// product, and the sales of one line in one year. Tested by node (frontend/tests/portfolio).

import { D, NOW, TIPS, Y0 } from "./state.js";

export const $ = (s, r = document) => r.querySelector(s);
export const OTHER = "#3A464B",
  GREY = ["#7E9098", "#627178", "#4B585E", "#6D7D85", "#56656B"];
export const esc = s =>
  String(s ?? "").replace(
    /[&<>"']/g,
    c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
export const has = x => x !== null && x !== undefined && !Number.isNaN(x),
  sum = a => a.reduce((x, y) => x + (y || 0), 0);
export const neg = s => String(s).replace("-", "−");
export const bn = x =>
  !has(x)
    ? ""
    : Math.abs(x) >= 100
      ? neg("$" + x.toFixed(0) + "bn")
      : Math.abs(x) >= 0.9995
        ? neg("$" + x.toFixed(1) + "bn")
        : x === 0
          ? "$0"
          : Math.abs(x) < 0.0005
            ? "<$1mm"
            : neg("$" + Math.round(x * 1000) + "mm");
export const pc = (x, d = 0) =>
    !has(x)
      ? ""
      : Math.abs(x * 100) < 0.5 / 10 ** d
        ? "0%"
        : x >= 10
          ? Math.round(x + 1).toLocaleString("en-GB") + "×" // a start from almost nothing, as a multiple
          : (x > 0 ? "+" : "") + neg((x * 100).toFixed(d)) + "%",
  pct = (x, d = 0) => (!has(x) ? "" : neg((x * 100).toFixed(d)) + "%");
export const ps = x => (!has(x) ? "" : Math.abs(x) < 0.005 ? "0.00" : neg(x.toFixed(2))),
  cls = x => (!has(x) ? "" : x > 0.0005 ? "up" : x < -0.0005 ? "down" : "");
export const MO = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const day = (s, full) => {
  if (!s) return "";
  const [y, m, d] = String(s).split("-");
  if (!m || (m === "12" && d === "31")) return y;
  return (full && d ? +d + " " : "") + MO[m - 1] + " " + y;
};
export const yrs = s => (new Date(s) - NOW) / 31557600000;
export const tp = html => ` data-tp="${TIPS.push(html) - 1}"`;
export const short = a => (a ? (D.short[a] || a).replace("Area not stated", "Not stated") : "Not stated"),
  acol = a => D.area[a] || "#75858C";
export const pcol = p => D.pal[p.id] || (p.area ? acol(p.area) : OTHER);
export const BASIS = {
  "reference product exclusivity (12y)": "12-year biologic exclusivity",
  "drug substance patent": "Drug substance patent",
  "compound patent": "Compound patent",
  "orphan exclusivity": "Orphan exclusivity",
  patent: "Patent",
};
export const basis = b =>
  !b
    ? ""
    : BASIS[b] ||
      (/^lapsed by/.test(b)
        ? "Lapsed: " + b.replace(/^lapsed by (\d+).*/, "by $1, no patent left")
        : b[0].toUpperCase() + b.slice(1));
export const loeOf = p => p.vloe || p.loe,
  opened = p => p.vpast || (loeOf(p) && yrs(loeOf(p)) < 0);
export const threat = p => {
  const o = [];
  if (p.comp && p.comp[0] === "on the market")
    o.push([`${p.comp[1] === "biosimilar" ? "Biosimilar" : "Generic"} selling`, "d"]);
  else if (p.stack && p.stack.piv)
    o.push([`${p.stack.piv[0]} generic filer${p.stack.piv[0] === 1 ? "" : "s"}`, "y"]);
  else if (p.comp && p.comp[3]) o.push(["Copy licensed", "y"]);
  if (p.ira) o.push([`Medicare price ${p.ira[0]}`, "y"]);
  if (/^withdrawn/.test(p.shelf || "")) o.push(["Withdrawn in US", ""]);
  return o;
};
export const tight = p => {
  const t = threat(p);
  return t.length > 1
    ? t.map(([x, c]) => [
        x
          .replace(" generic filer", " filer")
          .replace("Medicare price", "Medicare")
          .replace(" selling", " sold"),
        c,
      ])
    : t;
};
export const chips = (l, n = 9) =>
  l
    .slice(0, n)
    .map(([x, c]) => `<span class="chip ${c}">${esc(x)}</span>`)
    .join(" ");
export const at = (p, y) => {
  const i = p.fy ? p.fy.indexOf(y) : -1;
  return i >= 0 ? p.fr[i] : y === Y0 && p.fy && p.fy[0] === Y0 + 1 ? (p.b ?? p.base) : null;
};
/* a product sold with a partner: the company's own part of the sales it reports */
export const own = (p, y) => (has((p.hist || {})[y]) ? p.hist[y] * (p.share || 1) : null);
export const latest = p => {
  const ys = Object.keys(p.hist || {}).map(Number);
  return ys.length ? Math.max(...ys) : null;
};
export const salesNow = p => {
  const y = latest(p);
  if (y && y >= D.y0 - 1) return [p.hist[y], y === D.y0 ? "" : `FY${y}`];
  if (p.ytd)
    return [
      p.ytd[2],
      p.ytd[1].length > 1 ? `${p.ytd[0]} to ${p.ytd[1][p.ytd[1].length - 1]}` : `${p.ytd[1][0]} ${p.ytd[0]}`,
    ];
  return y ? [p.hist[y], `FY${y}`] : [null, ""];
};
export const cnt = l =>
  l.filter(p => !p.nc); /* a deal not closed, or anything else the terminal leaves out of the company total */
/* a smooth line through yearly points that never overshoots them */
export function curve(p) {
  const n = p.length;
  if (n < 2) return "";
  const d = [],
    m = [];
  for (let i = 0; i < n - 1; i++) d.push((p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]));
  m[0] = d[0];
  m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (2 * d[i - 1] * d[i]) / (d[i - 1] + d[i]);
  let o = "";
  for (let i = 0; i < n - 1; i++) {
    const h = (p[i + 1][0] - p[i][0]) / 3,
      f = x => x.toFixed(2);
    o += `C${f(p[i][0] + h)} ${f(p[i][1] + m[i] * h)} ${f(p[i + 1][0] - h)} ${f(p[i + 1][1] - m[i + 1] * h)} ${f(p[i + 1][0])} ${f(p[i + 1][1])}`;
  }
  return o;
}
export const step = m => {
  const k = 10 ** (Math.floor(Math.log10(m)) - 1);
  return [1, 2, 2.5, 5, 10, 20, 25, 50, 100].map(q => q * k).find(q => m / q <= 4.6);
};
export const num = v => (v >= 9.95 ? v.toFixed(0) : v >= 0.095 ? v.toFixed(1) : v.toFixed(2));
export const ends2 = el => el.classList.toggle("end", el.scrollTop + el.clientHeight > el.scrollHeight - 4);
export const brief = b => {
  const m = /^\S+ (10-K|20-F), (?:U\.S\. )?(.*?)(?: \(\d{4}[^)]*\))?$/.exec(b || "");
  const t =
    m && m[2].replace("estimated minimum market exclusivity", "company estimate").replace("biologics ", "");
  return m
    ? t[0].toUpperCase() + t.slice(1) + ", " + m[1]
    : basis(b).replace("biologic exclusivity", "biologic");
};
export const bucket = p => (PHX[p.ph] || 1) - 1;
export const iraT = p =>
  `${p.ira[0]} round, ${has(p.ira[1]) ? `at most ${pct(p.ira[1])} off list` : "price not on file"}`;
export const PHX = { "Phase 1": 1, "Phase 1/2": 2, "Phase 2": 2, "Phase 2/3": 3, "Phase 3": 3, "Phase 4": 3 };
export const mvTxt = p => {
  const m = (p.mv || []).slice().sort((a, b) => Math.abs(b.days) - Math.abs(a.days))[0];
  if (!m || !m.days) return null;
  const k = Math.round(m.days / 30.4);
  return [`${k > 0 ? "+" : "−"}${Math.max(1, Math.abs(k))} mo`, m];
};
export const ev = (p, sm) => {
  const [w, d, o] = p.next || [];
  return d
    ? `${esc((x => x[0].toUpperCase() + x.slice(1))(sm ? w.replace(/^Phase \S+ readout/, "readout").replace("next study due", "study due") : w))} <b${o && sm ? ' class="flag"' : ""}>${day(d)}</b>${o && !sm ? ' <span class="flag">overdue</span>' : ""}`
    : w && w !== "no event"
      ? esc(w)
      : '<span class="m">no date on file</span>';
};
