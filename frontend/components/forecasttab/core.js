// The Forecast tab's figures and words: what the reader chose, how a number is printed, and
// the arithmetic between the payload and a picture. Nothing here touches the page.

export let D = null;                              // the company, from forecast_tab_view.board
export const use = (board) => { D = board; };

/** What the reader chose on the page. */
export const S = {m: "revenue", sp: "group", cum: 0, ba: "weighted", yr: null, av: "table", f: "all",
  so: "ps", dir: -1, vv: "source", x: "peak", y: "chance", tm: "rev"};

export const E = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
export const cap = (s) => String(s ?? "").replace(/^./, (c) => c.toUpperCase());

/* ---- names, as the terminal's other pages say them ---- */
const NAME = {"Products on sale": "Marketed", "On sale": "Marketed", "Named pipeline": "Pipeline",
  "Launches the research buys": "Future research", "Research programme": "Future research",
  "Other revenue lines": "Other sales", "Reported, not by product": "Not split out",
  "Products not in the forecast": "No forecast"};
export const named = (s) => NAME[s] || s;
/** A product's name as it is said: the pack it comes in is not part of it. */
export const short = (s) => String(s ?? "").replace(" (Copackaged)", "");

/* ---- numbers ---- */
export const sign = (v) => (v < 0 ? "\u2212" : "");
export const fix = (v, p = 1) => Math.abs(v).toLocaleString("en-GB", {minimumFractionDigits: p, maximumFractionDigits: p});
/** A figure a share, in dollars: every price the terminal quotes is. */
export const px = (v, p = 2, cur = "$") => (v == null ? "" : sign(v) + cur + fix(v, p));
export const signed = (v) => (v == null ? "" : Math.abs(v) < 0.005 ? "$0.00" : (v < 0 ? "\u2212" : "+") + "$" + fix(v, 2));
/** Millions in the company's own currency: $945mm, €2.1bn, kr 1.30tn. */
export function mm(v, cur = D?.cur ?? "$") {
  if (v == null) return "";
  if (v === 0) return cur + "0";
  const a = Math.abs(v), s = sign(v) + cur;
  if (a >= 999500) return s + fix(v / 1e6, 2) + "tn";
  if (a >= 999.5) return s + fix(v / 1e3, 1) + "bn";
  return s + fix(v, a < 1 ? 1 : 0) + "mm";
}
/** On an axis there is room for a sign, not for a word: "kr" is said once, by the title. */
export const axis = (v) => (D?.cur.length > 1 ? mm(v, "") : mm(v)).replace(".0bn", "bn");
export const pc = (v, p = 0) => (v == null ? "" : sign(v) + fix(v * 100, p) + "%");
export const spc = (v, p = 0) => (v == null ? "" : (v > 0 ? "+" : "") + pc(v, p));

/* ---- days ---- */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2027-02" as "Feb 2027", "2027-02-04" as "4 Feb 2027", "2027" as itself. */
export function when(s) {
  if (!s) return "";
  const [y, m, d] = String(s).split("-");
  return (d ? +d + " " : "") + (m ? MONTHS[m - 1] + " " : "") + y;
}
export const month = (s) => when(s).replace(/^\d+ (?=\D)/, "");
/** Whether a day, or the whole of a month or a year, has gone by. */
export const past = (s, today = D?.today) => !!s && s < String(today).slice(0, s.length);

/* ---- a round step for an axis ---- */
export function nice(top) {
  const p = 10 ** Math.floor(Math.log10(top || 1));
  for (const k of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * p >= top) return k * p;
  return top;
}

/* ---- the company's chart ---- */
/** The picture the reader asked for: bands by year, where the forecast starts, and this
 * year's sales whose own forecast opens next year (``late``: [column, amount]). */
export function figure(d = D, s = S) {
  const f = d.figs[[s.m, s.sp, s.ba].join("|")] || d.figs[[s.m, "group", s.ba].join("|")];
  let first = f.split, lab = f.labels.map(Number);
  let bands = f.bands.map((b) => ({n: named(b.n), c: b.c, h: b.h, v: b.v.slice()}));
  // R&D is reported by year and forecast inside the costs: the same line carried on.
  if (s.m === "rd" && !bands.some((b) => b.v.slice(first).some(Boolean))) {
    const cost = (d.figs["costs|group|" + s.ba]?.bands || []).find((b) => b.n === "R&D");
    if (cost) bands.push({n: "Forecast", c: "#4C9A7A", h: false, v: cost.v.map((v, i) => (i < first ? null : v))});
  }
  let late = s.m === "revenue" && !s.cum && d.later.base > 0 && lab.includes(d.later.year)
    ? [lab.indexOf(d.later.year), d.later.base] : null;
  let cut = 0;
  if (s.cum) {
    cut = first;
    for (const b of bands) { let run = 0; b.v = b.v.map((v, i) => (i < first ? null : (run += v || 0))); }
  } else cut = Math.max(0, lab.findIndex((_, i) => bands.some((b) => b.v[i])));
  lab = lab.slice(cut);
  first = Math.max(0, first - cut);
  bands = bands.map((b) => ({...b, v: b.v.slice(cut)})).filter((b) => b.v.some(Boolean));
  if (late) late = [late[0] - cut, late[1]];
  return {bands, lab, first, late};
}

/** Each year's change on the year before, as a share. The forecast's own like-for-like
 * figure where the read states one; else the bars on either side of it. */
export function growthRow({lab, first}, full, d = D, s = S) {
  const filed = d.reported.revenue;
  return lab.map((y, i) => {
    if (i >= first && s.ba === "weighted" && d.growth?.[y] != null) return d.growth[y];
    if (!i) return null;
    const was = i - 1 < first ? filed[lab[i - 1]] ?? full[i - 1] : full[i - 1];
    const is = i < first ? filed[y] ?? full[i] : full[i];
    return was > 50 && is != null ? is / was - 1 : null;
  });
}
/** Operating profit as a share of sales, by year. */
export function marginRow({lab, first}, full, d = D, s = S) {
  return lab.map((y, i) => {
    const [profit, sales] = i < first ? [d.reported.ebit[y], d.reported.revenue[y] ?? full[i]]
      : [d.total[s.ba].ebit[y], d.total[s.ba].revenue[y]];
    return profit != null && sales > 50 ? profit / sales : null;
  });
}

/** The year the company's sales peak at our odds, inside the years drawn from its assets. */
export function peakYear(d = D) {
  const sales = d.total.weighted.revenue, end = d.years.carried_from || d.years.forecast.at(-1);
  return d.years.forecast.filter((y) => y <= end).reduce((a, y) => (sales[y] > sales[a] ? y : a), d.years.forecast[0]);
}
/** The year the assets table opens on: the peak, or four years out where that is now. */
export function openYear(d = D) {
  const F = d.years.forecast, peak = peakYear(d);
  return peak - F[0] >= 3 ? peak : F[Math.min(4, F.length - 1)];
}

/** The forecast in words. */
export function path(d = D) {
  const sales = d.total.weighted.revenue, last = d.years.reported.at(-1), was = (d.reported.revenue || {})[last];
  const peak = peakYear(d), columns = d.years.reported.concat(d.years.forecast);
  const share = (n) => n.reduce((s, q) => s + (q.share || 0), 0);
  const loss = Object.entries(d.notes).map(([i, n]) => [+columns[i], n]).sort((a, b) => share(b[1]) - share(a[1]))[0];
  const here = d.years.forecast[0], drawn = d.figs["revenue|group|weighted"], at = drawn.labels.map(Number).indexOf(last);
  // A company paid a share of what its product sells for reports far less than the bar shows.
  const alike = Math.abs((was || 0) / drawn.bands.reduce((s, b) => s + (b.v[at] || 0), 0) - 1) < 0.25;
  let out;
  if (was > 500 && peak > here && sales[peak] > was) {
    out = `Sales go from <b>${mm(was)}</b> in ${last} to <b>${mm(sales[peak])}</b> in ${peak} at our odds, about <b>${pc((sales[peak] / was) ** (1 / (peak - last)) - 1)}</b> a year.`;
  } else if (was > 500) {
    const end = Math.min(here + 9, d.years.carried_from || d.years.forecast.at(-1));
    out = `Sales were <b>${mm(was)}</b> in ${last}. At our odds they are <b>${mm(sales[end])}</b> in ${end}.`;
  } else {
    const start = d.years.forecast.find((y) => sales[y] > 1);
    out = `${was > 0 && alike ? `Sales were ${mm(was)} in ${last}. They reach` : start ? `The first sales come in <b>${start}</b> and reach` : "Sales reach"} <b>${mm(sales[peak])}</b> in ${peak} at our odds.`;
  }
  if (loss) {
    const two = loss[1].slice(0, 2);
    out += ` ${E(two.map((q) => short(q.name)).join(" and "))} ${two.length > 1 ? "lose" : "loses"} exclusivity in ${loss[0]}, ${pc(share(two))} of the value${two.length > 1 ? " together" : ""}.`;
  }
  return out;
}

/* ---- the assets ---- */
export const kind = (a) => (a.k === "pipeline" ? "pipeline" : "marketed");
/** An asset's sales in a year: as reported where they are, else as forecast. */
export function salesIn(a, y) {
  if (a.rep?.[y] != null) return a.rep[y] * (a.cut ?? 1);
  const i = y - a.ys;
  return i >= 0 && i < a.rev.length ? a.rev[i] : null;
}
export const lastSales = (a, d = D) => {
  const v = a.rep?.[d.years.reported.at(-1)];
  return v == null ? null : v * (a.cut ?? 1);
};
export const MEASURE = {value: "$ a share", peak: "Peak sales", year: "Sales in the year",
  fcfy: "Cash in the year", chance: "Odds", loe: "Exclusive to"};
export const measured = (a, k) => ({value: a.ps, peak: a.pk, year: salesIn(a, S.yr),
  fcfy: a.fcf[S.yr - a.ys] ?? null, chance: a.pos, loe: a.loe}[k]);
export const asMeasured = (v, k) => (k === "value" ? px(v, Math.abs(v) < 20 ? 1 : 0) : k === "chance" ? pc(v) : k === "loe" ? String(Math.round(v)) : mm(v));

/** The rows of the table, both kinds sorted the same way, a blank always last. */
export function sorted(list, value, dir) {
  return list.slice().sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (x == null || y == null) return (x == null) - (y == null);
    return (x > y ? 1 : x < y ? -1 : 0) * dir;
  });
}
/** How many rows each kind gets where ``room`` rows fit: neither crowds the other out. */
export function shares(counts, room) {
  if (counts.length < 2) return [Math.min(counts[0] ?? 0, room)];
  const a = Math.min(counts[0], Math.max(Math.ceil(room * 0.55), room - counts[1]));
  return [a, Math.min(counts[1], room - a)];
}

/* ---- the value of a share, in steps ---- */
/** Rows with where each bar starts and ends, for a list whose parts run on from each other. */
export function steps(rows, runs) {
  let run = 0;
  return rows.map((r) => {
    const at = r.strong ? 0 : runs ? r.s ?? 0 : run;
    if (!r.strong) run += r.v;
    return {...r, lo: r.strong ? Math.min(0, r.v) : Math.min(at, at + r.v), hi: r.strong ? Math.max(0, r.v) : Math.max(at, at + r.v)};
  });
}

/* ---- an asset's card ---- */
/** The page's value for the asset over its own page's: they differ where the company's
 * part of the economics, or the day it is struck at, does. */
export const scaleTo = (a, x) => (x?.ps ? a.ps / x.ps : 1);
/** What the company keeps of each risked dollar, on the page's own value. */
export function kept(a, x) {
  const count = D?.shares || x.shares, whole = count ? (x.rnpv * 1e6) / count : 0;
  return x.share != null && x.share < 1 && whole ? a.ps / whole : 1;
}
/** From discounted cash to a value a share: [label, amount, colour, what it is]. */
export function cashSteps(a, x) {
  if (!x.shares) return [];
  const ps = (v) => (v * 1e6) / x.shares, npv = ps(x.npv), risked = ps(x.rnpv), odds = npv * x.pos, k = kept(a, x);
  const pipe = a.k === "pipeline", total = x.ps == null ? a.ps : x.ps * scaleTo(a, x), out = [
    ["Cash flows to " + x.years.at(-1), ps(x.pv), "#4C9A7A", `Every year of free cash flow in the forecast, discounted at ${pc(x.wacc, 2)}`],
    ["After that", ps(x.tv), "#6D7D85", "What is left after the last forecast year"]];
  if (x.pos < 0.9995) out.push([`At ${pc(x.pos)} odds`, odds - npv, "#C4553B", pipe ? "The chance it never reaches the market" : x.pos_basis || "The chance the market narrows"]);
  if (Math.abs(risked - odds) > 0.004) out.push(["Trials still to pay for", risked - odds, "#C4553B", "The remaining trials, launch spending and approval timing, at the chance each is reached"]);
  if (k < 0.9995) out.push([`Partner keeps ${pc(1 - k)}`, total - risked, "#C4553B", "The share of the profit that goes to the partner"]);
  // What the page's value adds beyond the asset's own, so the steps end on the figure shown.
  const left = total - out.reduce((s, q) => s + q[1], 0);
  if (Math.abs(left) > 0.004) out.push(["Timing and rounding", left, "#6D7D85", "The company's value is struck a little apart from the asset's own page"]);
  return out;
}

/* ---- the inputs, in words ---- */
const INPUT = {beta: "Beta", cogs_pct: "Cost of goods", cost_of_debt: "Cost of debt", debt_weight: "Debt in the mix", erp: "Equity risk premium",
  forecast_start_year: "First forecast year", forecast_years: "Years forecast", franchise_growth_pct: "Franchise growth", franchise_revenue: "Franchise sales",
  gross_to_net_pct: "Discount off list price", growth_fade_years: "Years for growth to fade", list_price_per_patient: "List price a patient",
  other_costs_pct: "Other costs", pos: "Odds of approval", rd_pct: "R&D", risk_free: "Risk-free rate", sga_pct: "Selling and admin",
  share_now: "Share of franchise now", share_plateau: "Share of franchise at peak", share_ramp_pct: "Pace of share gain", tax_rate: "Tax rate",
  terminal_growth_pct: "Long-run growth", terminal_growth: "Long-run growth", therapy_mode: "How it is built", discontinuation_pct: "Patients stopping a year",
  base_pool_overlap_pct: "Already counted elsewhere", eligible_pct: "Eligible for treatment", incidence: "New patients a year",
  penetration_peak_pct: "Peak share of patients", prevalence: "People with the disease", ramp_midpoint_year: "Years to half of peak",
  ramp_steepness: "Steepness of launch", economics_share: "Our part of the profit", price_basis: "Price basis", exus_multiple: "Sales outside the US",
  base_revenue: "Starting sales", net_price_per_patient: "Net price a patient", revenue_ceiling_musd: "Sales ceiling", peak_revenue_musd: "Peak sales",
  revenue_growth_pct: "Near-term growth", royalty_pct: "Royalty", cogs_per_patient: "Cost to make, a patient", partner_ticker: "Partner",
  pos_durability: "Odds: effect lasts", pos_failure: "Odds if the next gate fails", pos_launch: "Odds: launch", pos_regulatory: "Odds: approval",
  pos_reimbursement: "Odds: paid for", pos_success: "Odds if the next gate works", terminal_mode: "After the forecast",
  implied_acceptance_high: "Uptake, high", implied_acceptance_low: "Uptake, low", new_patients: "Patients started",
  untreated_carryover_pct: "Untreated carried forward", net_price_decline_pct: "Price fall a year", loe_year: "Exclusive to",
  erosion_year1_pct: "Lost in year one", erosion_decay_pct: "Lost each year after"};
export const inputName = (q) => (INPUT[q.k] || cap(String(q.k ?? "").replace(/_(pct|musd)$/, "").replace(/_/g, " "))) +
  (q.i ? `, ${q.i}` : "") + (q.y ? ` (${q.y})` : "");
const SYMBOL = {USD: "$", EUR: "\u20ac", GBP: "\u00a3", JPY: "\u00a5", DKK: "kr ", CHF: "CHF "};
/** An input's figure in the unit it is kept in. */
export function inputValue(q) {
  const v = q.v, u = q.u || "", k = q.k || "";
  if (v == null) return "";
  if (typeof v !== "number") return String(v).replace(/_/g, " ");
  if (/year$/.test(k) && v > 1900 && v < 2100) return String(Math.round(v));
  const money = /\bmm ([A-Z]{3})\b/.exec(u);
  if (money || /_musd$/.test(k)) {
    const cur = money ? SYMBOL[money[1]] ?? money[1] + " " : "$";
    return /per_patient/.test(k) ? cur + Math.round(v * 1e6).toLocaleString("en-GB") : mm(v, cur);
  }
  if (k === "exus_multiple") return fix(v, 2) + "\u00d7 US";
  if (/_pct$|^pos|^share|_share$|^cost_of|weight$|^erp$|risk_free|_rate$|growth$|acceptance|overlap/.test(k)) {
    const h = Math.abs(v * 100);
    return pc(v, Math.abs(h - Math.round(h)) < 0.05 ? 0 : h < 10 ? 2 : 1);
  }
  if (/years|midpoint/.test(k)) return `${sign(v)}${fix(v, v % 1 ? 1 : 0)} years`;
  return v.toLocaleString("en-GB", {maximumFractionDigits: Math.abs(v) > 100 ? 0 : 2});
}
/** The inputs a reader argues with first: the disease, the price, the share, the odds. */
const FIRST = ["base_revenue", "revenue_growth_pct", "franchise_revenue", "franchise_growth_pct", "peak_revenue_musd", "prevalence", "incidence",
  "eligible_pct", "penetration_peak_pct", "discontinuation_pct", "list_price_per_patient", "net_price_per_patient", "gross_to_net_pct",
  "net_price_decline_pct", "new_patients", "ramp_midpoint_year", "pos", "pos_success", "economics_share", "royalty_pct", "cogs_per_patient",
  "exus_multiple", "revenue_ceiling_musd", "terminal_growth_pct"];
const rank = (q) => { const i = FIRST.indexOf(q.k); return i < 0 ? 99 : i; };
export const ranked = (inputs) => inputs.map((q, i) => [q, i]).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map((q) => q[0]);

/** A slider's figure as it reads beside its name. */
export const slid = (v, f) => ({pct: () => sign(v) + fix(v, 1) + "%", pct0: () => fix(v, 0) + "%", pct2: () => sign(v) + fix(v, 2) + "%",
  year: () => String(Math.round(v)), times: () => "\u00d7" + fix(v, 2)}[f] || (() => String(v)))();

const link = (url, words) => `<a href="${E(url)}" target="_blank" rel="noopener">${E(words)}</a>`;
/** A source with what it names made into links: an address, a trial, a filing, a paper and
 * the two market series the rates are read from. A filing needs the company's own number. */
export function linked(text, cik) {
  const at = /(https?:\/\/[^\s,;)]+)|\b(NCT\d{8})\b|\b(\d{10}-\d{2}-\d{6})\b|\b(10\.\d{4,}\/[^\s,;)]+)|\b(DGS10|BAMLC0A3CAEY)\b/g;
  let out = "", i = 0;
  for (const f of String(text ?? "").matchAll(at)) {
    out += E(text.slice(i, f.index));
    const t = f[0].replace(/\.$/, "");
    i = f.index + t.length;
    out += f[1] ? link(t, t.replace(/^https?:\/\/(www\.)?/, "").slice(0, 44))
      : f[2] ? link("https://clinicaltrials.gov/study/" + t, t)
      : f[3] ? (cik ? link(`https://www.sec.gov/Archives/edgar/data/${+cik}/${t.replace(/-/g, "")}/`, t) : E(t))
      : f[4] ? link("https://doi.org/" + t, t) : link("https://fred.stlouisfed.org/series/" + t, t);
  }
  return out + E(String(text ?? "").slice(i));
}
