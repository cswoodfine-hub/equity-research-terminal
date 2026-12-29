// The Comps board with no page behind it: what each page says for every company on file, and
// that its figures are the scorecard's and core.js's own.
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import * as core from "../../components/compsval/core.js";
import * as kit from "../../components/compsboard/kit.js";
import {S, D, K, A, bind, co, setCompanies, derive, editPeer, resetPeers, edited, colset, homeInd} from "../../components/compsboard/state.js";
import {CHARTS} from "../../components/compsboard/charts.js";
import {implied} from "../../components/compsboard/panels.js";
import {bar, draw, pagesFor, sideLine} from "../../components/compsboard/pages.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const payload = read("../compsval/fixture_payload.json"), card = read("../../../backend/tests/fixtures/company_score/sample_scorecard.json");
const has = new Set(payload.companies.map((c) => c.ticker));
for (const c of Object.values(card.cohorts)) {
  c.ranked = c.ranked.filter((t) => has.has(t));
  c.not_ranked = (c.not_ranked || []).filter((x) => has.has(x.ticker || x));
}
card.companies = Object.fromEntries(Object.entries(card.companies).filter(([t]) => has.has(t)));
bind(core);
setCompanies({...payload, scorecard: card});

const text = (html) => html.replace(/<[^>]+>/g, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ");
const FRESH = {tab: "Companies", map: "score", metric: null, cmp: null, basis: "NTM", sort: null, psort: "val", table: false, preset: null, tsort: null,
  low: {}, mv: {}, ind: null, drug: null, end: null, area: null, drop: null, live: true};
const page = (over) => { Object.assign(S, structuredClone(FRESH), {low: {}, mv: {}}, over); derive(); return bar(pagesFor(co(S.t).engine), K.BASES, A.setRows.length) + draw(); };
const sound = (html, at) => {
  const said = html.match(/undefined|NaN|\[object|Infinity|>null</);
  assert.equal(said, null, `${at}: ${said && html.slice(Math.max(0, said.index - 80), said.index + 40)}`);
  for (const m of html.matchAll(/data-chart="(\w+)"/g)) assert.doesNotMatch(CHARTS[m[1]](600, 300, 11), /NaN|undefined|Infinity/, `${at} ${m[1]}`);
};
const own = (html, act, v) => html.match(new RegExp(`<button class="tr[^"]*" data-act="${act}" data-v="${v}".*?</button>`, "s"))[0];

/* ---- a disease, an area and a pipeline, small enough to read */
const drug = (id, n, t, rk, o, over = {}) => ({id, n, t, st: "Marketed", bx: false, o, e: o + 5, s: o - 5, v: o, rk, rr: [rk, rk + 1], pl: true,
  reg: {participants: 1200, form: "SC", frequency: "every 2 wk"}, tr: 3, li: ["Won 2 of 2 endpoints in 2 trials.", "Serious adverse events: 1.7 points more than placebo (3% against 1%), averaged."], care: null, ...over});
const cand = (a, over = {}) => ({id: a.id, n: a.n, t: a.t, st: a.st, mk: a.st === "Marketed", br: "Brand " + a.id, me: "an inhibitor", bx: a.bx, tr: 2, wr: 1, m: {per_share: 3.2, pos: 0.5, peak_revenue: 1200, peak_year: 2031, currency: "USD"}, ...over});
const assets = [drug(1, "Alphamab", "NVO", 1, 88), drug(2, "Betanib <b>", "LLY", 2, 80), drug(3, "Gammacept", "LLY", null, null, {pl: false, st: "Phase 3"})];
const gain = (benefit, n, name, proven = n >= 50) => ({proven, name, ticker: "LLY", nct_id: "NCT1", phase: "Phase 3", weeks: 12, arm: "drug", n, value: 20, placebo: 10, reference_kind: "placebo", benefit, estimate: null, ci: null, flags: []});
const disease = (over = {}) => ({id: 7, name: "Dermatitis, Atopic", measures: [{key: "easi", measure: "EASI-75", drugs: 2}, {key: "iga", measure: "IGA", drugs: 1}],
  ends: [{key: "easi", title: "EASI-75", measure: "EASI-75", units: "percentage points", rows: [gain(22.5, 400, "Big"), gain(26, 60, "Middling"), gain(31.4, 40, "Tiny")]}],
  assets, method: {efficacy: "a", safety: "b", evidence: "c", overall: "d", uncertainty: "e", caveat: "f"}, cands: assets.map((a) => cand(a)),
  safety: [{asset_id: 1, name: "Alphamab", ticker: "NVO", trials: 1, control_kind: "placebo", participants: 900, placebo_participants: null, withdrawn_rate: 0.05, placebo_withdrawn_rate: 0.02, serious_rate: null, placebo_serious_rate: null}], ...over});
const holder = (ticker, rank, value, pipeline) => ({ticker, name: ticker, rank, ranked: rank !== null, overall: rank === null ? null : 90 - 10 * rank, scores: {value: 80, pipeline: 60, clinical: null, durability: 40},
  value: {usd_bn: value, top: [{name: "Drugone", usd_bn: value}]}, pipeline: {usd_bn: pipeline, depth: 2, top: [{name: "Nextmab", usd_bn: pipeline}]}, durability: {share: 0.4, products: [{name: "Drugone", loe: "2029-05-01"}]}, clinical: {drugs: []}, readouts: {count: 3}});
const area = (name, companies) => ({slug: name.toLowerCase(), area: name, companies, totals: {risked_usd_bn: 100, ranked: 2}, cards: [], method: {value: "v"}, horizon_end: 2030});
Object.assign(D, {index: [{id: 1, name: "Asthma", companies: 9, tickers: ["AZN", "GSK"]}, {id: 7, name: "Dermatitis, Atopic", companies: 3, tickers: ["LLY", "NVO"]}], leading: [1, 7],
  areas: [area("Oncology", [holder("AZN", 1, 120, 30), holder("LLY", 2, 40, 10)]), area("Metabolic", [holder("LLY", 1, 300, 60), holder("NVO", 2, 70, 20), holder("PFE", null, null, 2)])],
  pipe: payload.companies.map((c, i) => ({ticker: c.ticker, c: {"Phase 1": i, "Phase 1/2": 1, "Phase 2": 2, "Phase 3": 3}})),
  rd: {placed: payload.companies.slice(0, 8).map((c, i) => ({ticker: c.ticker, commercial_score: i * 9 - 20, rd_score: 60 - i * 7, name: c.name, approvals_window: 3, revenue_growth: 0.1, net_margin: 0.2}))}});
D.inds.set(7, disease());
D.scored.set(1, [{id: 9, n: "Asthmab", t: "GSK", o: 88, rk: 1, pl: true}]);

test("words and figures read as people write them", () => {
  assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22, 111].map(kit.ord), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "111th"]);
  assert.deepEqual([kit.plu(1, "company"), kit.plu(3, "company"), kit.plu(2, "drug")], ["1 company", "3 companies", "2 drugs"]);
  assert.deepEqual([kit.bn(612.4), kit.bn(0.035), kit.bn(-2.1), kit.bn(null), kit.bn(0)], ["$612bn", "$35mm", "−$2.1bn", "—", "$0"]);
  assert.deepEqual([kit.disease("Dermatitis, Atopic"), kit.disease("Crohn Disease")], ["Atopic dermatitis", "Crohn disease"]);
  assert.equal(sideLine("Serious adverse events: 1.7 points more than placebo (3.4% against 1.7%), averaged across 6."), "Serious side effects 1.7 points more than placebo");
});

test("the Companies page says something sound for every company, whatever is switched on", () => {
  for (const t of has) {
    for (const map of ["score", "second", "ups"]) sound(page({t, map}), `${t} ${map}`);
    for (const low of ["worth", "price", "bars", "words"]) sound(page({t, low: {Companies: low}}), `${t} ${low}`);
    for (const drop of ["how", "peers"]) sound(page({t, drop}), `${t} ${drop}`);
    sound(page({t, table: true}), `${t} table`);
  }
});

test("no em dash is written as punctuation: one alone is a missing figure", () => {
  for (const f of ["kit", "state", "charts", "panels", "pages", "main", "frame"]) {
    const code = readFileSync(new URL(`../../components/compsboard/${f}.js`, import.meta.url), "utf8");
    for (const m of code.matchAll(/.{0,30}—.{0,30}/g)) assert.doesNotMatch(m[0], /[A-Za-z.,)] ?— ?[A-Za-z]/, `${f}: ${m[0]}`);
  }
});

test("the ranked board is the scorecard: its order, its scores and its rank", () => {
  const html = page({t: "LLY"}), rows = [...html.split('data-p="board"')[1].matchAll(/data-act="cmp" data-v="(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual(rows.slice(0, card.cohorts.big_pharma.ranked.length), card.cohorts.big_pharma.ranked);
  const s = card.companies.LLY, row = text(own(html.split('data-p="board"')[1], "cmp", "LLY"));
  assert.ok(row.trim().startsWith(`${s.rank} LLY ${Math.round(s.score)}`), row);
  for (const p of ["growth", "profitability", "pipeline"]) if (s.pillars[p] && s.pillars[p].score !== null) assert.ok(row.split(" ").includes(String(Math.round(s.pillars[p].score))), p);
});

test("a heading sorts the board, highest first and the unscored last", () => {
  const rows = [...page({t: "LLY", sort: "pipeline"}).split('data-p="board"')[1].matchAll(/data-act="cmp" data-v="(\w+)"/g)].map((m) => (card.companies[m[1]].pillars.pipeline || {}).score ?? -1);
  assert.deepEqual(rows, [...rows].sort((a, b) => b - a));
});

test("a pressed company is set against the page's own, and pressing the page's own sets it against the best", () => {
  assert.match(text(page({t: "LLY", cmp: "NVO"})), /Why NVO is \d+\w\w.*NVO LLY/);
  const first = card.cohorts.big_pharma.ranked[0];
  assert.match(text(page({t: "LLY"})), new RegExp(`Why LLY is \\d+\\w\\w.*LLY ${first}`));
});

test("a share at its peers' multiples is core.js's own bridge", () => {
  page({t: "PFE"});
  const f = implied(colset());
  assert.ok(f.r.length >= 2);
  for (const r of f.r) {
    const id = colset().field.find((c) => K.COLUMN_BY_ID[c].label === r.l), b = K.bridge(co("PFE"), A.setRows, {colId: id}, A.ctx);
    assert.deepEqual([r.v, r.lo, r.hi], [b.V, ...b.range]);
  }
});

test("a peer taken out leaves the set until the usual set is put back", () => {
  page({t: "LLY"});
  const n = A.setRows.length, t = A.setRows.find((r) => r.ticker !== "LLY").ticker;
  editPeer(t);
  page({t: "LLY"});
  assert.equal(A.setRows.length, n - 1);
  assert.ok(edited());
  resetPeers();
  page({t: "LLY"});
  assert.equal(A.setRows.length, n);
  assert.ok(!edited());
});

test("big pharma has four pages and the other engines two", () => {
  assert.deepEqual(pagesFor("pharma"), ["Companies", "Indications", "Disease areas", "Pipelines"]);
  assert.deepEqual(pagesFor("cellgene"), ["Companies", "Pipelines"]);
});

test("Indications opens on a leading disease the company is in, best drug first", () => {
  S.t = "LLY";
  assert.equal(homeInd(), 7);
  const html = page({t: "LLY", tab: "Indications"}), said = text(html);
  sound(html, "Indications");
  assert.match(said, /Atopic dermatitis, best drug first.*Alphamab is the best on trial results\. Then Betanib/);
  assert.match(said, /Why Alphamab is 1st.*Not certain: anywhere from 1st to 2nd/);
  assert.doesNotMatch(html, /Betanib <b>/);                       // a name is words, never markup
  assert.ok(!html.split('data-p="board"')[1].includes("Gammacept"), "a drug with no score is not ranked");
  assert.ok(html.indexOf('data-act="ind" data-v="7"') < html.indexOf('data-act="ind" data-v="1"'), "the company's own diseases lead the tiles");
  for (const low of ["effect", "side", "who", "mine"]) sound(page({t: "LLY", tab: "Indications", low: {Indications: low}}), low);
  for (const drop of ["ihow", "cands"]) sound(page({t: "LLY", tab: "Indications", drop}), drop);
  assert.match(page({t: "LLY", tab: "Indications", drop: "cands"}), /data-act="card" data-v="3"/);
});

test("the biggest gain named is a win, in the order it was served", () => {
  const said = () => text(page({t: "LLY", tab: "Indications"}));
  assert.match(said(), /22\.5 points better\. Big, the biggest win over its control in 100 people or more/);
  const at = (rows, units = "months") => { const x = disease(); x.ends[0] = {...x.ends[0], units, rows}; D.inds.set(7, x); };
  at([gain(9.9, 300, "Missed", false), gain(4.2, 60, "Won")]);
  assert.match(said(), /4\.2 months longer\. Won, the biggest win over its control, in only 60 people/);
  at([gain(1.25, 156, "Fewer")], "exacerbations a year");
  assert.match(said(), /1\.3 fewer exacerbations a year\. Fewer/);
  at([gain(9.9, 300, "Missed", false)]);
  assert.match(said(), /No clear winner\. No drug here has beaten its control/);
  D.inds.set(7, disease());
});

test("a drug left out of the ranking says why", () => {
  const x = disease();
  x.assets[2] = {...x.assets[2], e: 70, s: 60, v: 50, why: "supportive care"};
  D.inds.set(7, x);
  page({t: "LLY", tab: "Indications"});
  assert.doesNotMatch(CHARTS.imap(600, 300, 11), /Gammacept/, "nor is it on the map");
  assert.match(page({t: "LLY", tab: "Indications", drop: "cands"}), /Not ranked: supportive care/);
  D.inds.set(7, disease());
});

test("a disease nobody has scored, or one still being read, says so", () => {
  D.inds.set(7, disease({assets: [], cands: [], ends: [], measures: [], safety: []}));
  const html = page({t: "LLY", tab: "Indications"});
  sound(html, "empty disease");
  assert.match(text(html), /No drug here has posted enough results to be scored/);
  D.inds.delete(7);
  assert.match(text(page({t: "LLY", tab: "Indications"})), /Reading every drug in atopic dermatitis/);
  D.inds.set(7, disease());
});

test("Disease areas opens where the company holds most, best company first", () => {
  const html = page({t: "LLY", tab: "Disease areas"}), said = text(html);
  sound(html, "areas");
  assert.match(said, /Metabolic, best company first.*Eli Lilly is the best placed/);
  assert.match(said, /40% of sales lose patents by 2030: Drugone 2029/);
  const all = page({t: "LLY", tab: "Disease areas", mv: {"Disease areas": "all"}});
  sound(all, "every area");
  assert.match(text(all), /88% of LLY is in metabolic/);
  sound(page({t: "LLY", tab: "Disease areas", drop: "ahow"}), "ahow");
});

test("a company on no engine is set among the ones its scorecard ranks it with", () => {
  const was = co("ABEO").engine, mine = card.companies.ABEO.cohort;
  co("ABEO").engine = null;
  const html = page({t: "ABEO", tab: "Pipelines"}), rows = [...html.split('data-p="board"')[1].matchAll(/data-act="cmp" data-v="(\w+)"/g)].map((m) => m[1]);
  co("ABEO").engine = was;
  sound(html, "no engine");
  assert.deepEqual(rows.sort(), [...has].filter((t) => card.companies[t].cohort === mine).sort());
  assert.ok(rows.length > 3);
});

test("Pipelines counts Phase 1/2 with Phase 2, and claims no more than the five areas on file", () => {
  for (const t of ["LLY", "VKTX", "KRYS"]) for (const mv of ["worth", "score", "areas"]) sound(page({t, tab: "Pipelines", mv: {Pipelines: mv}}), `${t} ${mv}`);
  const row = text(own(page({t: "LLY", tab: "Pipelines"}).split('data-p="board"')[1], "cmp", "LLY")).trim().split(" ");
  assert.deepEqual(row.slice(0, 4), ["LLY", String(payload.companies.findIndex((c) => c.ticker === "LLY")), "3", "3"]);
  if (Object.keys(co("LLY").areas).length === 5) assert.match(text(page({t: "LLY", tab: "Pipelines"})), /Its five largest areas/);
});
