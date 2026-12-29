// The Comps board's small tools: words, figures and colours. No page and no payload behind
// them, so node can test each (frontend/tests/compsboard).

export const num = (v) => typeof v === "number" && Number.isFinite(v);
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
export const tip = (s) => (s ? ` data-tip="${esc(s)}"` : "");

/** A ratio as a signed percentage. */
export const sg = (v, d = 0) => (!num(v) ? "—" : +(Math.abs(v) * 100).toFixed(d) === 0 ? "0%" : (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(d) + "%");
export const cls = (v) => (!num(v) ? "m" : v >= 0 ? "up" : "down");
/** A plain figure: two decimals under a hundred, none over. */
export function big(v, d) {
  if (!num(v)) return "—";
  const n = d ?? (Math.abs(v) < 100 ? 2 : 0);
  return (v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: n, maximumFractionDigits: n});
}
/** Billions of dollars, in millions where that is what it is. */
export function bn(v) {
  if (!num(v)) return "—";
  if (Math.abs(v) < 0.0005) return "$0";
  if (v < 0) return "−" + bn(-v);
  if (v >= 100) return "$" + Math.round(v).toLocaleString("en-US") + "bn";
  return v >= 0.05 ? "$" + v.toFixed(1) + "bn" : "$" + Math.round(v * 1000) + "mm";
}
const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
export function when(d) {
  const [y, m] = String(d || "").split("-");
  return m ? `${MONTHS[m - 1]} ${y}` : y || "";
}
export function med(list) {
  const x = list.filter(num).sort((p, q) => p - q), n = x.length;
  return n ? (n % 2 ? x[(n - 1) / 2] : (x[n / 2 - 1] + x[n / 2]) / 2) : null;
}
export const ord = (n) => n + (((n % 100 >> 3) ^ 1) && ["th", "st", "nd", "rd"][n % 10] || "th");
export const plu = (n, w) => `${n} ${n === 1 ? w : w.replace(/y$/, "ie") + "s"}`;
export const list2 = (a) => (a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a[0] || "");
export const sc0 = (v) => (num(v) ? String(Math.round(v)) : "–");

/* A score's colour: the middle half is left grey, so what stands out is what is unusual. */
export const heat = (s) => (!num(s) ? "" : s > 25 && s < 75 ? "background:#141F23;color:#8D9EA5"
  : `background:color-mix(in oklab,${s >= 50 ? "#4C9A7A" : "#C4553B"} ${Math.round(Math.abs(s - 50) * 1.7)}%,#141F23)`);
export const shade = (f, c = "#4C9A7A") => `background:color-mix(in oklab,${c} ${Math.round(clamp(f, 0, 1) * 82)}%,#141F23)`;

/** A registry heading as people say it: "Dermatitis, Atopic" is atopic dermatitis. */
export function low(s) {
  const w = String(s || ""), x = w.includes(", ") ? w.split(", ").reverse().join(" ") : w;
  const t = x.toLowerCase().replace(/\b(crohn|alzheimer|hodgkin|parkinson|huntington|sjogren)/g, (m) => m[0].toUpperCase() + m.slice(1));
  return t.slice(0, 1).toUpperCase() + t.slice(1);
}
const SAID = {"Carcinoma, Non-Small-Cell Lung": "Lung cancer", "Breast Neoplasms": "Breast cancer", "Prostatic Neoplasms": "Prostate cancer",
  "Colitis, Ulcerative": "Ulcerative colitis", "Dermatitis, Atopic": "Atopic dermatitis", "Arthritis, Rheumatoid": "Rheumatoid arthritis",
  "Alzheimer Disease": "Alzheimer's", "Lupus Erythematosus, Systemic": "Lupus"};
export const disease = (name) => SAID[name] || low(name);
export const shortCo = (name) => String(name || "").replace(/,? (Inc\.?|PLC|plc|AG|SE|A\/S|Co|Corporation|N\.V\.|Holdings?|Company|and Company|Ltd\.?|S\.A\.|& Co)\b\.?/g, "").replace(/ and$/, "").trim();

/* A stage: its place in the order, its colour class and its short form. */
export const stageAt = (s) => (s === "Marketed" ? 0 : /Filed/.test(s) ? 1 : /Phase 3/.test(s) ? 2 : /3/.test(s) ? 3 : /Phase 4/.test(s) ? 4 : 5);
export const stageCls = (s) => (s === "Marketed" ? "mk" : /3|Filed/.test(s) ? "p3" : "");
export const stageTx = (s) => s.replace("Marketed · ", "").replace("Phase ", "Ph ").replace(" here", s.startsWith("Marketed ·") ? "*" : "");

/** Round marks for an axis from `lo` to `hi`, about `n` of them. */
export function nice(lo, hi, n) {
  if (!(hi > lo)) return [lo];
  const s = (hi - lo) / n, m = 10 ** Math.floor(Math.log10(s)), k = [1, 2, 2.5, 5, 10].find((q) => q * m >= s) * m, r = [];
  for (let v = Math.ceil(lo / k) * k; v <= hi + k * 1e-6; v += k) r.push(+v.toFixed(10));
  return r;
}
