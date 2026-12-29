// What every panel shares: numbers in words, scales, marks and the hover note. Nothing here
// touches the page until it is called, so node can test it.
export const $ = (s, r = document) => r.querySelector(s),
  $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const E = (s) =>
  String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
export const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
export const num = (x, d = 2) =>
  x == null
    ? ""
    : x.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
/** A price: two places, three under a dollar. `whole` is for an axis or a range. */
export const cost = (x, whole = false) => (x == null ? "" : num(x, Math.abs(x) < 1 ? 3 : whole && Math.abs(x) >= 10 ? 0 : 2));
export const pct = (x, d = 1, s = true) =>
  x == null
    ? ""
    : +Math.abs(x * 100).toFixed(d) === 0
      ? (0).toFixed(d) + "%"
      : (x < 0 ? "−" : s && x > 0 ? "+" : "") + Math.abs(x * 100).toFixed(d) + "%";
export const usd = (x) => (x == null ? "" : (x < 0 ? "−" : "") + "$" + big(Math.abs(x)));
export const big = (x) => {
  const a = Math.abs(x);
  const f =
    a >= 1e12
      ? [1e12, "tn", 2]
      : a >= 1e9
        ? [1e9, "bn", 1]
        : a >= 1e6
          ? [1e6, "m", a >= 1e8 ? 0 : 1]
          : a >= 1e3
            ? [1e3, "k", 0]
            : [1, "", 0];
  return (x < 0 ? "−" : "") + (a / f[0]).toFixed(f[2]) + f[1];
};
export const tn = (x) => (x == null ? "" : x > 0 ? "up" : x < 0 ? "down" : "");
const M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
export const day = (s, y = false) => {
  const [a, b, c] = s.split("-");
  return (c ? +c.slice(0, 2) + " " : "") + M[b - 1] + (y || !c ? " " + a : "");
};
export const mon = (s) => M[+s.slice(5, 7) - 1];
export const T = (s) => {
  const [a, b, c] = s.slice(0, 10).split("-").map(Number);
  return Date.UTC(a, (b || 1) - 1, c || 15) / 864e5;
};
export const lin = (a, b, c, d) => {
  const k = (d - c) / (b - a || 1);
  const f = (x) => c + (x - a) * k;
  f.inv = (y) => a + (y - c) / k;
  return f;
};
export const ticks = (lo, hi, n) => {
  const r = (hi - lo) / Math.max(1, n),
    p = 10 ** Math.floor(Math.log10(r || 1)),
    s = [1, 2, 2.5, 5, 10].map((k) => k * p).find((k) => k >= r) || p * 10,
    o = [];
  for (let v = Math.ceil(lo / s) * s; v <= hi + 1e-9; v += s) o.push(+v.toFixed(10));
  return o;
};
export const svg = (w, h, b, x = "") =>
  `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" ${x}>${b}</svg>`;
export const line = (x1, y1, x2, y2, c = "var(--rule)", w = 1, x = "") =>
  `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${c}" stroke-width="${w}" ${x}/>`;
export const rect = (x, y, w, h, c, x2 = "") =>
  `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(0, w).toFixed(1)}" height="${Math.max(0, h).toFixed(1)}" fill="${c}" ${x2}/>`;
export const text = (x, y, s, a = "start", c = "", x2 = "") =>
  `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${a}" class="${c}" ${x2}>${E(s)}</text>`;
export const path = (pts, c, w = 1.6, x = "") =>
  `<path d="${pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join("")}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round" ${x}/>`;
export const dot = (x, y, r, c, x2 = "") =>
  `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${c}" ${x2}/>`;
let tipEl;
export function tip(html, x, y) {
  if (!html) {
    tipEl?.remove();
    return;
  }
  if (!tipEl) {
    tipEl = document.createElement("div");
    tipEl.className = "tip";
  }
  if (tipEl.parentNode !== document.body) document.body.append(tipEl);
  tipEl.innerHTML = html;
  const w = tipEl.offsetWidth,
    h = tipEl.offsetHeight;
  tipEl.style.left = Math.max(4, Math.min(innerWidth - w - 6, x + 14)) + "px";
  tipEl.style.top = Math.max(4, y + h + 16 > innerHeight ? y - h - 10 : y + 12) + "px";
}
/** Anything carrying data-tip shows it on hover. */
export function tips() {
  addEventListener("pointermove", (e) => {
    const t = e.target.closest?.("[data-tip]");
    if (t) tip(E(t.dataset.tip), e.clientX, e.clientY);
    else if (tipEl?.isConnected && !e.target.closest?.("[data-chart]")) tip();
  });
  document.documentElement.addEventListener("pointerleave", () => tip());
  addEventListener("pointerdown", () => tip());
}
/** A company's name without the words that say what kind of company it is. */
export const firm = (s) =>
  String(s || "").replace(
    /,? (Inc\.?|plc|PLC|Corp(oration)?\.?|Incorporated|and Company|& Co|Co|Company|Ltd\.?|Holdings|Limited|N\.V\.|SE|S\.A\.|A\/S|AG)(?![\w]).*$/,
    "",
  );
/** The first of the month this many months from a day. */
export const months = (day, n) => {
  const d = new Date(day.slice(0, 7) + "-01T00:00:00Z");
  d.setUTCMonth(d.getUTCMonth() + n);
  return d.toISOString().slice(0, 10);
};
export const none = (s) => `<p class="none">${s || "No free data."}</p>`;
export const sw = (name, opts, on) =>
  `<span class="sw" role="group" aria-label="${E(name)}">${opts
    .map((o) => {
      const [v, l] = Array.isArray(o) ? o : [o, o];
      return `<button data-o="${name}" data-v="${v}" aria-pressed="${v === on}">${l}</button>`;
    })
    .join("")}</span>`;
