// A small page of the shape GET /companies/{ticker}/footprint sends, for the tests here. Every
// company, plant, medicine and figure in it is invented.

const SITE = {
  operator: "Testco", owner: "TEST", kinds: ["manufacturing"], city: "", place: "", country: "US",
  country_id: "840", country_name: "United States", lat: 40, lon: -80, precision: "address",
  status: "operating", status_text: "Operating", facts: {}, role: "owned", group: "own", built: true,
  users: [], links: [], fda: {state: "none", text: "None listed", ended: null, area: "", history: []},
  events: [], projects: [], rating: "B", evidence: [], next: null,
};
const NOTHING = {value: 0, unit: null, year: null, products: [], booked_by: null, share: null, only: 0,
  only_products: [], only_for: "", only_share: null, others: [], size: 0, spread: []};
const YEAR = {unit: "USD", year: 2025};
const VIEWS = ["plants", "fda", "supply", "capacity", "china", "trials", "patients", "people"];

const link = (site, asset, product, step, more = {}) => ({id: `${site}.${product}.${step}`, asset_id: asset, product, step,
  stage: "commercial", market: ["US"], sole: "", sole_text: "", owner: "TEST", owner_name: "Testco", mine: true,
  counted: ["api", "biologic", "vector", "cells", "fill", "device"].includes(step) && (more.stage || "commercial") === "commercial",
  revenue: null, rating: "B", evidence: [], ...more});
const site = (id, name, town, more = {}) => ({...SITE, id, name, city: town, place: `${town}, ${more.region || "Ohio"}`,
  revenue: {...NOTHING, ...(more.sales ? {value: more.sales, size: more.sales, ...YEAR} : {})}, ...more});
const fda = (state, ended) => ({state, text: "", ended, area: "Drug Quality Assurance", history: ended ? [{ended, result: state, area: "", citations: []}] : []});
const sales = (value, more = {}) => ({value, ...YEAR, basis: "reported", by: "", partner: "", ...more});
const trial = (id, medicine, phase, mix, at, more = {}) => ({id, name: id.startsWith("NCT") ? id : `${id} study`, title: `A study of ${id}`, phase, late: ["Phase 3", "Phase 2/3"].includes(phase),
  state: "Recruiting", patients: 100, start: "2025-01-01", medicine, sites: Object.values(mix).reduce((n, x) => n + x, 0), open: null, waiting: null,
  readout: null, mix, at, partner: "", ...more});
const read = (from, to, basis = "registry") => ({from, to, basis, url: null});

/**
 * Three trials and one that lists no site. ALPHA-1 has four of its six sites in China, one of
 * them in a town the registry puts nowhere. BETA-2 runs only there. GAMMA is an early one with
 * a site in Leeds and one in Boston, so neither country has more than half.
 */
const TRIALS = {
  read: "2026-12-28", note: "", unread: 0, rating: "B", evidence: [],
  places: [["Columbus", "US", 40, -83], ["Boston", "US", 42.4, -71.1], ["Shanghai", "CN", 31.2, 121.5], ["Beijing", "CN", 39.9, 116.4],
    ["Leeds", "GB", 53.8, -1.5], ["Nowhere", "CN", null, null]],
  countries: {US: ["840", "United States"], CN: ["156", "China"], GB: ["826", "United Kingdom"]},
  medicines: [{key: "1", name: "Alphamab", sites: 6, n: 1}, {key: "2", name: "Betazol", sites: 4, n: 2}, {key: "3", name: "Gammavec", sites: 2, n: 1}],
  rows: [
    trial("ALPHA-1", "1", "Phase 3", {CN: 4, US: 2}, "0 1 1x3 3", {patients: 600, readout: read("2027-01-01", "2027-06-30", "company")}),
    trial("BETA-2", "2", "Phase 3", {CN: 4}, "2 1x3", {state: "Not yet recruiting"}),
    trial("GAMMA", "3", "Phase 2", {GB: 1, US: 1}, "1 3", {state: "Completed", patients: 40, readout: read("2026-10-31", "2027-02-28")}),
    trial("NCT00000004", "2", "Phase 1", {}, "", {title: "Betazol in healthy adults", patients: null}),
  ],
};
/** Alphamab is on sale and made at Northtown alone. Gammavec's plant is still being built. */
const DELIVERY = [["d1", 1, "Alphamab", "make", "Make"], ["d2", 1, "Alphamab", "treat", "Treat"], ["d3", 3, "Gammavec", "make", "Make"]]
  .map(([id, asset_id, product, step, step_text]) => ({id, asset_id, product, step, step_text, headline: "", text: "", as_of: "2026-12-01", rating: "B", evidence: []}));

/**
 * Testco splits its $4.0bn of sales into the US, a region of three countries, everywhere else,
 * and royalties, which are no place at all. A tenth is split nowhere. Of its 10,000 people it
 * gives the US in round words and Ireland to the head, and says it does not count China's.
 */
const area = (id, what, code, label, value, more = {}) => ({id, what, area: code, covers: "", label, value, unit: what === "sales" ? "USD" : "", as_of: "2025-12-31",
  period: "2025", stated: "", of: code === "*" ? "" : `${what}-all`, note: "", share: null, figure: "", listed: false, rating: "B", evidence: [], ...more});
const AREAS = [
  area("sales-all", "sales", "*", "All countries", 4e9),
  area("sales-us", "sales", "US", "United States", 2.4e9, {share: 0.6}), area("sales-eu", "sales", "", "Europe", 0.8e9, {share: 0.2, covers: "FR;DE;IE"}),
  area("sales-row", "sales", "", "Rest of the world", 0.32e9, {share: 0.08, covers: "rest"}), area("sales-roy", "sales", "", "Royalties", 0.08e9, {share: 0.02, rating: "C"}),
  area("staff-all", "staff", "*", "All countries", 10000, {period: "", stated: "About 10,000"}),
  area("staff-us", "staff", "US", "United States", 6000, {share: 0.6, stated: "Over 6,000"}), area("staff-ie", "staff", "IE", "Ireland", 1234, {share: 0.1234}),
  area("staff-cn", "staff", "CN", "China", null, {note: "It says it has staff there."}),
];
const PEOPLE = {first: "sales",
  measures: [{key: "sales", label: "Sales", total: "sales-all", unsaid: [], rows: [{id: "sales-us", rest: false, at: ["630", "840"]}, {id: "sales-row", rest: true, at: ["076", "124", "156"]},
    {id: "sales-roy", rest: false, at: []}, {id: "sales-eu", rest: false, at: ["250", "276", "372"]}]},
    {key: "staff", label: "Staff", total: "staff-all", unsaid: ["staff-cn"], rows: [{id: "staff-ie", rest: false, at: ["372"]}, {id: "staff-us", rest: false, at: ["630", "840"]}]}],
  names: {"076": ["BR", "Brazil"], 124: ["CA", "Canada"], 156: ["CN", "China"], 250: ["FR", "France"], 276: ["DE", "Germany"], 372: ["IE", "Ireland"], 630: ["PR", "Puerto Rico"], 840: ["US", "United States"]}};

/**
 * Alphamab (1, $2.0bn) is made at Northtown alone and released at Dockside. It is sold in
 * Germany and approved in the UK, where it is not on sale. Betazol (2, $500m)
 * is made at Northtown and at the contract plant in Rivermouth, Ireland. Gammavec (3) is for
 * trials. A second contract plant stands beside the first, one is being built, and one shut.
 */
export function page() {
  const north = {asset: 1, revenue: sales(2.0e9)}, beta = {revenue: sales(0.5e9)};
  const sites = [
    site("north", "Northtown", "Northtown", {sales: 2.5e9, rating: "A", fda: fda("VAI", "2026-03-01"),
      links: [link("north", 1, "Alphamab", "biologic", {revenue: north.revenue, sole: "only", sole_text: "The only plant"}),
        link("north", 1, "Alphamab", "fill", {revenue: north.revenue}), link("north", 2, "Betazol", "api", beta)],
      revenue: {...NOTHING, value: 2.5e9, size: 2.5e9, ...YEAR, only: 2.0e9, only_products: ["Alphamab"], only_for: "Alphamab"}}),
    site("dock", "Dockside", "Dockside", {kinds: ["distribution"], group: null, lat: 51, lon: 4, country: "NL", country_id: "528", country_name: "Netherlands",
      links: [link("dock", 1, "Alphamab", "release")]}),
    site("river", "Makewell, Rivermouth", "Rivermouth", {group: "contract", role: "contract", operator: "Makewell", owner: null, sales: 0.5e9,
      lat: 53, lon: -7, country: "IE", country_id: "372", country_name: "Ireland", fda: fda("OAI", "2026-01-20"),
      events: [{kind: "warning_letter", date: "2026-06-22", title: "Warning letter", ahead: false}],
      links: [link("river", 2, "Betazol", "api", beta), link("river", 9, "Deltacin", "fill", {mine: false, owner: "OTHR", owner_name: "Otherco"})]}),
    site("river2", "Fillwell, Rivermouth", "Rivermouth", {group: "contract", role: "contract", operator: "Fillwell", owner: null, precision: "city",
      lat: 53.01, lon: -7.01, country: "IE", country_id: "372", country_name: "Ireland", rating: "C",
      links: [link("river2", 2, "Betazol", "fill", {stage: "authorised", revenue: beta.revenue})]}),
    site("lab", "Hilltop laboratory", "Hilltop", {kinds: ["rnd"], group: null, lat: 47, lon: 8, country: "CH", country_id: "756", country_name: "Switzerland", rating: "C"}),
    site("next", "Southtown", "Southtown", {built: false, status: "construction", status_text: "Being built", lat: 33, lon: -84,
      links: [link("next", 3, "Gammavec", "vector", {stage: "planned"})],
      projects: [{id: "p1", name: "Vector plant", site: "next", status: "construction", status_text: "Being built", amount: 3e8, currency: "USD", due: "2028", due_text: "2028", ahead: true}]}),
    site("shut", "Oldtown", "Oldtown", {built: false, status: "closed", status_text: "Closed", lat: 42, lon: -71,
      projects: [{id: "p2", name: "Oldtown closed", site: "shut", status: "closed", status_text: "Closed", amount: null, currency: null, due: "2025-06-30", due_text: "", ahead: false}]}),
  ];
  const at = (id, step, more = {}) => ({site: id, step, stage: "commercial", market: ["US"], sole: "", counted: true, ...more});
  const product = (key, name, value, places, more = {}) => ({key: String(key), asset_id: key, name, revenue: value ? sales(value) : null, owner: "TEST",
    owner_name: "Testco", sites: places, placed: value > 0, inside: true, share: value / 4e9, alike: 0, us_named: [], eu_only: [], asia_only: [], allowed: [], origin: [], ...more});
  return {
    ticker: "TEST", name: "Testco", as_of: "2026-12-28", past: false, researched: {on: "2026-12-28", note: "A test"}, researched_companies: [],
    revenue: {total: {value: 4e9, ...YEAR}, placed: 2.5e9, placed_share: 0.625, unplaced: []}, sites,
    products: [
      product(1, "Alphamab", 2.0e9, [at("north", "biologic", {sole: "only"}), at("north", "fill"), at("dock", "release", {counted: false, market: ["EU"]})], {us_named: ["north"]}),
      product(2, "Betazol", 0.5e9, [at("north", "api"), at("river", "api"), at("river2", "fill", {stage: "authorised", counted: false})],
        {us_named: ["north"], eu_only: ["river"], allowed: ["river2"], origin: ["IE"]}),
      product(3, "Gammavec", 0, [at("next", "vector", {stage: "planned", counted: false})])],
    projects: [], countries: [{code: "BR", id: "076", name: "Brazil", kind: "operations", product: null, text: "Works here", rating: "C", evidence: []},
      {code: "IE", id: "372", name: "Ireland", kind: "origin", product: "Betazol", text: "Product of Ireland", rating: "B", evidence: []},
      {code: "DE", id: "276", name: "Germany", kind: "sold", product: "Alphamab", text: "", rating: "B", evidence: []},
      {code: "GB", id: "826", name: "United Kingdom", kind: "cleared", product: "Alphamab", text: "", rating: "B", evidence: []}],
    tariff: {status: "agreement", summary: "", rate: 0, until: "2029-01-20", rating: "B", evidence: [], from: "", rules: [],
      countries: {US: {rate: 0}, IE: {rate: 15}, NL: {rate: 15}, CH: {rate: 15}, CN: {rate: 100}}},
    counts: [], gaps: [], changed: [], limits: [], ratings: {A: "", B: "", C: "", D: ""}, matters: ["north", "river"],
    due: [{date: "2027-02-28", title: "Betazol decision", kind: "decision", product: "Betazol", sites: ["river"], from: "calendar"}],
    views: VIEWS, opens: "plants", answers: Object.fromEntries(VIEWS.map((v) => [v, {lead: "", more: ""}])),
    trials: TRIALS, delivery: DELIVERY, rules: [],
    by_country: AREAS, people: PEOPLE,
    china: {bars: [], made: [], to_us: [], late: true, resting: ["ALPHA-1", "BETA-2"], only: ["BETA-2"]},
    sources: {}, values: {loaded: false, unit: null, rows: {}},
  };
}
