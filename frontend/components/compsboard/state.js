// What the Comps board knows: the payload's parts as they arrive, what the reader has chosen,
// and the comparison worked out from both. Every multiple, median and implied value is
// core.js's own arithmetic (components/compsval), handed in as `K`: nothing here restates it.
import {num, med} from "./kit.js";

export const S = {t: "", tab: "Companies", map: "score", metric: null, cmp: null, basis: "NTM", sort: null, psort: "val",
  table: false, preset: null, tsort: null, low: {}, mv: {}, ind: null, drug: null, end: null, area: null, drop: null, live: true};

export let K = null;                       // core.js
export let P = null, SC = null;            // the companies payload and its scorecard
let C = {};                                // its companies by ticker
export let V = null, A = null;             // core's view and analysis for the open company
export const D = {index: null, leading: [], scored: new Map(), inds: new Map(), ends: new Map(), areas: null, pipe: null, rd: null};
export const bind = (core) => { K = core; };
export const co = (t) => C[t];

export function setCompanies(payload) {
  P = payload;
  SC = payload.scorecard || {companies: {}, cohorts: {}, method: {pillars: {}, metrics: {}}};
  C = Object.fromEntries((payload.companies || []).map((c) => [c.ticker, c]));
}

/* ---- the reader's peers, in the browser storage the Forecast tab's bridge also reads */
let saved = {version: 1, peerEdits: {}};
const readBlob = () => {
  try { const b = JSON.parse(window.localStorage.getItem(K.STORAGE_KEY)); return b && b.version === 1 ? b : {version: 1}; } catch (e) { return {version: 1}; }
};
export function recall() {
  const b = readBlob();
  saved = {version: 1, peerEdits: b.peerEdits || {}, savedSets: b.savedSets || {}, activeSet: b.activeSet || "system"};
  if (K.BASES.includes(b.basis)) S.basis = b.basis;
}
export function keep(extra = {}) {
  try { window.localStorage.setItem(K.STORAGE_KEY, JSON.stringify({...readBlob(), peerEdits: saved.peerEdits, basis: S.basis, ...extra})); } catch (e) { /* storage is a convenience */ }
}
/** The metric a strip was pressed on is the one the Forecast tab's bridge opens with. */
export function keepMetric(id) {
  const b = readBlob();
  if (K.PREMIUM_METRICS.includes(id)) keep({primaryOverride: {...(b.primaryOverride || {}), [engineOf(S.t)]: id}});
}
const coreState = () => K.defaultState(P, {focal: S.t, engine: engineOf(S.t)}, saved);
export function editPeer(t) {
  const on = A.setRows.some((r) => r.ticker === t);
  saved = {...saved, peerEdits: K.reduce(coreState(), {type: on ? "REMOVE_PEER" : "ADD_PEER", ticker: t}, P).peerEdits};
  keep();
}
export function resetPeers() {
  const {[S.t]: _, ...rest} = saved.peerEdits;
  saved = {...saved, peerEdits: rest};
  keep();
}
export const edited = () => { const e = saved.peerEdits[S.t]; return !!e && (e.added || []).length + (e.removed || []).length > 0; };

export function derive() {
  if (!P || !C[S.t]) { V = A = null; return; }
  V = K.deriveView(P, {...coreState(), basis: S.basis, preset: "custom", customColumns: K.COLUMNS.map((c) => c.id), hidden: []});
  A = V.analysis;
}

/* ---- companies */
export const cohort = (t) => (SC.companies[t] || {}).cohort || "clinical";
export const engineOf = (t) => (C[t] || {}).engine || "";
export const coName = (t) => (C[t] || {}).name || t;
export const COLSET = {
  big_pharma: {strips: ["pe", "ev_ebitda", "ev_revenue", "fcf_yield", "pt_upside", "revenue_growth", "eps_cagr", "operating_margin"], field: ["pe", "ev_ebitda", "ev_revenue", "fcf_yield"], preset: "pharma"},
  commercial: {strips: ["ev_revenue", "price_to_sales", "pe", "ev_ebitda", "mcap_to_cash", "pt_upside", "revenue_growth", "revenue_cagr3"], field: ["ev_revenue", "price_to_sales", "pe", "ev_ebitda", "mcap_to_cash"], preset: "core"},
  clinical: {strips: ["mcap_to_cash", "market_cap", "cash_to_mcap", "runway_months", "pt_upside", "catalysts_12m", "late_trials", "trial_concentration"], field: ["mcap_to_cash", "price_to_book", "ev_revenue"], preset: "biotech"}};
export const colset = () => COLSET[cohort(S.t)] || COLSET.clinical;
const LABEL = {pt_upside: "Analysts' upside", eps_cagr: "EPS growth, 2 years", trial_concentration: "Trials on top drug", catalysts_12m: "Events in 12 months"};
export const lb = (id) => LABEL[id] || K.COLUMN_BY_ID[id].label;
export const cellOf = (t, id) => K.cell(C[t], id, A.ctx);
export const valOf = (t, id) => { const c = cellOf(t, id); return c.status === "ok" && num(c.v) ? c.v : null; };
/** A value in the words its column uses. */
export function txt(id, v) {
  const c = K.COLUMN_BY_ID[id], s = K.fmtCell({status: "ok", v}, c), u = c.unit;
  return u === "×" ? s + "×" : u === "%" || u === "% of mean" ? s + "%" : u === "months" ? s + " mo" : u === "{cur} bn" ? "$" + s + "bn" : s;
}
export function show(t, id) {
  const c = cellOf(t, id);
  return c.status === "ok" && num(c.v) ? txt(id, c.v) : c.status === "nb" ? "no burn" : c.status === "nm" ? "n.m." : "—";
}
export const upN = (t) => { const m = (C[t] || {}).model || {}; return m.state === "modelled" ? m.upside_12m : null; };
export const rated = (t) => ((C[t] || {}).model || {}).rated !== false;
export const tierOf = (t) => (((C[t] || {}).model || {}).tier || {}).label || "no tier";
export const people = () => { const c = SC.cohorts[cohort(S.t)]; return c ? [...c.ranked, ...(c.not_ranked || []).map((x) => x.ticker || x)] : []; };
/** The company the why panel is about: the one pressed, or the page's own. */
export const sel = () => S.cmp || S.t;
export const mark = (t) => (t === S.t ? "me" : S.cmp === t ? "c1" : "");
export const ink = (t) => (t === S.t ? "#62B08F" : S.cmp === t ? "#4FB3BF" : "#75888E");
/** The multiple the page opens on: the one pressed, or the set's own. */
export const metric = () => S.metric || (V.primary && V.primary.colId) || colset().strips[0];

/* ---- diseases */
/** The disease to open on: a leading one the company is in, else its most contested. */
export function homeInd() {
  const at = new Map((D.index || []).map((i) => [i.id, i])), has = (id) => (at.get(id) || {tickers: []}).tickers.includes(S.t);
  return D.leading.find(has) ?? ((D.index || []).find((i) => i.tickers.includes(S.t)) || {}).id ?? D.leading[0] ?? ((D.index || [])[0] || {}).id ?? null;
}
export const indId = () => S.ind ?? homeInd();
export const ind = () => D.inds.get(indId()) || null;
export const indRow = (id) => (D.index || []).find((i) => i.id === id) || {id, name: "", tickers: [], companies: 0};
/** The drugs a scorecard placed, best first. */
export const placed = (assets) => (assets || []).filter((a) => a.pl).sort((a, b) => a.rk - b.rk);
/** The brand where the name on file is too long to read in a row. */
export function dn(x, a) {
  const c = ((x && x.cands) || []).find((q) => q.id === a.id) || {};
  return a.n.length > 17 && c.br ? c.br.split(" / ")[0] : a.n;
}

/* ---- disease areas */
export function area() {
  const worth = (q) => { const c = q.companies.find((z) => z.ticker === S.t); return c ? (c.value.usd_bn || 0) + (c.pipeline.usd_bn || 0) : -1; };
  const l = D.areas || [];
  return l.find((a) => a.slug === S.area) || [...l].sort((a, b) => worth(b) - worth(a))[0] || null;
}

/* ---- pipelines: the companies on the same engine, or for the 25 on none, the ones the
   company scorecard ranks them with */
export function pipeRows() {
  const e = engineOf(S.t), mine = cohort(S.t);
  return (P.companies || []).filter((c) => (e ? c.engine === e : cohort(c.ticker) === mine)).map(({ticker: t}) => {
    const c = C[t], q = ((D.pipe || []).find((p) => p.ticker === t) || {c: {}}).c, h = c.healthcare || {}, n = (k) => q[k] || 0;
    const v = (c.model || {}).pipeline_rnpv_usd_m, rd = ((c.periods || {}).FY0 || {}).rd_usd_m, cap = c.market.market_cap_usd_m;
    const p1 = n("Phase 1"), p2 = n("Phase 2") + n("Phase 1/2"), p3 = n("Phase 3") + n("Phase 2/3");
    return {t, p1, p2, p3, n: p1 + p2 + p3, late: h.late_trials, cat: h.catalysts_12m, conc: h.trial_concentration, val: num(v) ? v / 1000 : null,
      share: num(v) && num(cap) && cap ? v / cap : null, rd: num(rd) ? rd / 1000 : null, eff: num(v) && num(rd) && rd > 0 ? v / rd : null, ar: c.areas || {}};
  });
}
export const median = (id, list) => med(list.map((t) => valOf(t, id)));
