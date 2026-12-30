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
const VIEWS = ["plants", "chain", "fda", "supply", "capacity", "china", "trials", "people"];
const TOTAL = 4e9;

const link = (site, asset, product, step, more = {}) => ({id: `${site}.${product}.${step}`, asset_id: asset, product, step,
  stage: "commercial", market: ["US"], sole: "", sole_text: "", owner: "TEST", owner_name: "Testco", mine: true,
  counted: ["api", "biologic", "vector", "cells", "fill", "device"].includes(step) && (more.stage || "commercial") === "commercial",
  revenue: null, rating: "B", evidence: [], ...more});
const site = (id, name, town, more = {}) => ({...SITE, id, name, city: town, place: `${town}, ${more.region || "Ohio"}`,
  revenue: {...NOTHING, ...(more.sales ? {value: more.sales, size: more.sales, share: more.sales / TOTAL, only_share: 0, products: more.makes, ...YEAR} : {})}, ...more});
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
/**
 * Each medicine's way to its patient. Alphamab's ingredient and dose are made at Northtown and
 * checked at Dockside, and no source says who packs it. Betazol's dose is made nowhere on file:
 * one plant is only allowed to. Gammavec is a gene therapy whose maker already names the centres
 * that will give it: three can, one only collects, and one is in training and has no position.
 */
const goes = (at, product, does, more = {}) => ({site: at, links: [`${at}.${product}.${does}`], market: ["US"], stage: "commercial", sole: "", does: [does], ...more});
const step = (id, title, short, places, more = {}) => {
  const none = !places.length && !more.head;
  return {id, title, short, head: "", text: "", places, named: [], none, clinics: false, rating: none ? "" : "B", evidence: [], ...more};
};
const way = (key, name, kind, value, steps, more = {}) => ({key, name, kind, what: "", value: value || null, unit: value ? "USD" : null, year: value ? 2025 : null,
  share: value ? value / TOTAL : null, sold: value > 0, steps: steps.map((s, i) => ({...s, n: i + 1})), list: null, programmes: false, centres_note: "", rule: null,
  weak: [], lines: [], hub: null, say: `${name} goes this way.`, ...more});
const sells = (head, text) => [step("sold", "Stored and sold on", "Sell", [], {head: "Fridge, 2 to 8 \u00b0C", text, named: ["Cencora"], keep: "fridge"}),
  step("take", "Reaches the patient", "Patient", [], {head})];
const CENTRES = [["Boston General Hospital", "Boston", "MA", 42.36, -71.06, "gives", ["Deltacel", "Etacel and Zetavec"], {2023: 20, 2024: 31}, true, "1 Main Street", false],
  ["Harbor Children's Hospital", "Boston", "MA", 42.34, -71.1, "gives", [], null, false, "", true],
  ["Capital University Hospital", "Washington", "DC", 38.9, -77.05, "gives", ["Deltacel"], {2024: 12}, true, "", true],
  ["San Juan Clinic", "San Juan", "PR", 18.4, -66.06, "collects", [], null, false, "", true],
  ["Lakeside Medical Center", "Chicago", "IL", null, null, "training", [], null, false, "", true]];
const CHAIN = {
  default: "1",
  medicines: [
    way("1", "Alphamab", "biologic", 2.0e9, [
      step("ingredient", "Active ingredient made", "Ingredient", [goes("north", "Alphamab", "biologic", {sole: "only"})], {head: "One plant on file"}),
      step("fill", "Finished dose made", "Dose", [goes("north", "Alphamab", "fill")], {head: "One plant on file"}),
      step("pack", "Packed", "Pack", []),
      step("check", "Tested and released", "Check", [goes("dock", "Alphamab", "release", {market: ["EU"]})], {head: "One site on file"}),
      ...sells("Injected", "Cencora took 40% of Testco's 2025 revenue."),
    ], {weak: [{tone: "flag", step: "ingredient", text: "A source says Northtown is the only plant for the active ingredient."}, {tone: "muted", step: "pack", text: "No source read names the plant that packs it."}],
      lines: [["north", "dock", "check"]]}),
    way("2", "Betazol", "plain", 0.5e9, [
      step("ingredient", "Active ingredient made", "Ingredient", [goes("north", "Betazol", "api"), goes("river", "Betazol", "api")], {head: "2 plants in 2 countries"}),
      step("fill", "Finished dose made", "Dose", [goes("river2", "Betazol", "fill", {stage: "authorised"})], {head: "One plant is allowed to"}),
      step("pack", "Packed", "Pack", []), step("check", "Tested and released", "Check", []),
      ...sells("Taken by mouth", ""),
    ], {lines: [["north", "river2", "fill"], ["river", "river2", "fill"]]}),
    way("3", "Gammavec", "gene", 0, [
      step("vector", "Virus made", "Virus", [goes("next", "Gammavec", "vector", {stage: "planned"})], {head: "One plant lined up"}),
      step("ship", "Shipped", "Ship", [], {head: "Frozen"}), step("give", "Given to the patient", "Give", [], {head: "3 US centres named", clinics: true}),
    ], {list: "gammavec", hub: "next", rule: {id: "r", country: "US", title: "Who says which centres can give it", text: "The company decides.", rating: "B", evidence: []}}),
  ],
  lists: {gammavec: {name: "Gammavec", by: "Testco", products: ["Gammavec"], whole: true, stated: "", dated: "2026-12-01", count: {gives: 3, collects: 1, training: 1}, n: 3,
    by_state: [["MA", 2], ["DC", 1]], without: ["CA", "TX"], places: CENTRES, rating: "C", evidence: []}},
  traced: {ingredient: 0.625, dose: 0.5, both: 0.5},
  compare: [{key: "delta", name: "Deltacel", by: "Otherco", n: 12, whole: false, mine: false}, {key: "gammavec", name: "Gammavec", by: "Testco", n: 3, whole: true, mine: true}],
  register: {programmes: 2, places: 5, stays: "2024", counted: {rating: "B", evidence: []}, accredited: {rating: "B", evidence: []}},
};
/** Two measures of Testco against four others: the most sales through one plant, and an ordinary count of trials in the US. */
const PEERS = {kind: "biotechs", n: 4, names: {AAA: "Aco", BBB: "Beco", CCC: "Ceco", DDD: "Deco", TEST: "Testco"}, rows: [
  {id: "top", view: "plants", label: "Sales through one plant", value: 0.625, rank: "Highest of 5", tone: "flag", all: [["AAA", 0.1], ["BBB", 0.25], ["CCC", 0.3], ["DDD", 0.5], ["TEST", 0.625]]},
  {id: "us_tests", view: "trials", label: "Trial sites in the US", value: 0.2, rank: "2nd lowest of 4", tone: "", all: [["AAA", 0.1], ["TEST", 0.2], ["CCC", 0.4], ["DDD", 0.8]]}]};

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
 * is made at Northtown and at the contract plant in Rivermouth, Ireland. Gammavec (3) is not on
 * sale. A second contract plant stands beside the first, one is being built, and one shut.
 */
export function page() {
  const north = {asset: 1, revenue: sales(2.0e9)}, beta = {revenue: sales(0.5e9)};
  const sites = [
    site("north", "Northtown", "Northtown", {sales: 2.5e9, rating: "A", fda: fda("VAI", "2026-03-01"),
      links: [link("north", 1, "Alphamab", "biologic", {revenue: north.revenue, sole: "only", sole_text: "The only plant"}),
        link("north", 1, "Alphamab", "fill", {revenue: north.revenue}), link("north", 2, "Betazol", "api", beta)],
      revenue: {...NOTHING, value: 2.5e9, size: 2.5e9, share: 0.625, products: ["Alphamab", "Betazol"], ...YEAR, only: 2.0e9, only_share: 0.5, only_products: ["Alphamab"], only_for: "Alphamab"}}),
    site("dock", "Dockside", "Dockside", {kinds: ["distribution"], group: null, lat: 51, lon: 4, country: "NL", country_id: "528", country_name: "Netherlands",
      links: [link("dock", 1, "Alphamab", "release")]}),
    site("river", "Makewell, Rivermouth", "Rivermouth", {group: "contract", role: "contract", operator: "Makewell", owner: null, sales: 0.5e9, makes: ["Betazol"],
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
    owner_name: "Testco", sites: places, placed: value > 0, inside: true, share: value / TOTAL, alike: 0, us_named: [], eu_only: [], asia_only: [], allowed: [], origin: [], ...more});
  return {
    ticker: "TEST", name: "Testco", as_of: "2026-12-28", past: false, researched: {on: "2026-12-28", note: "A test"}, researched_companies: [],
    engine: "biotech", revenue: {total: {value: TOTAL, ...YEAR}, placed: 2.5e9, placed_share: 0.625, unplaced: []}, sites,
    products: [
      product(1, "Alphamab", 2.0e9, [at("north", "biologic", {sole: "only"}), at("north", "fill"), at("dock", "release", {counted: false, market: ["EU"]})], {us_named: ["north"]}),
      product(2, "Betazol", 0.5e9, [at("north", "api"), at("river", "api"), at("river2", "fill", {stage: "authorised", counted: false})],
        {us_named: ["north"], eu_only: ["river"], allowed: ["river2"], origin: ["IE"]}),
      product(3, "Gammavec", 0, [at("next", "vector", {stage: "planned", counted: false})])],
    projects: sites.flatMap((x) => x.projects), countries: [{code: "BR", id: "076", name: "Brazil", kind: "operations", product: null, text: "Works here", rating: "C", evidence: []},
      {code: "IE", id: "372", name: "Ireland", kind: "origin", product: "Betazol", text: "Product of Ireland", rating: "B", evidence: []},
      {code: "DE", id: "276", name: "Germany", kind: "sold", product: "Alphamab", text: "", rating: "B", evidence: []},
      {code: "GB", id: "826", name: "United Kingdom", kind: "cleared", product: "Alphamab", text: "", rating: "B", evidence: []}],
    tariff: {status: "agreement", summary: "", rate: 0, until: "2029-01-20", rating: "B", evidence: [], from: "", rules: [],
      countries: {US: {rate: 0}, IE: {rate: 15}, NL: {rate: 15}, CH: {rate: 15}, CN: {rate: 100}}},
    counts: [{what: "Manufacturing plants", stated: "4", as_of: "2025-12-31", note: "", rating: "B", evidence: []}],
    gaps: ["No source read names the plant that packs Alphamab."], limits: ["A plant with no inspection on file is not a clean one."],
    ratings: {A: "Two sources, one official", B: "One official source", C: "The company alone", D: "Trade press only"}, matters: ["north", "river"],
    changed: [{date: "2026-06-22", site: "river", kind: "warning_letter", title: "Warning letter", place: "Rivermouth, Ohio"},
      {date: "2026-01-20", site: "river", kind: "inspection", title: "FDA inspection of Makewell, Rivermouth: official action indicated", place: "Rivermouth, Ohio"},
      {date: "2024-05-01", site: "north", kind: "change", title: "Northtown opened", place: "Northtown, Ohio"}],
    due: [{date: "2027-02-28", title: "Betazol decision", kind: "decision", product: "Betazol", key: "2", sites: ["river"], from: "calendar"},
      {date: "2028", title: "Vector plant due", kind: "project", product: "", key: "", sites: ["next"], from: "register", when: "2028"}],
    views: VIEWS, opens: "plants", answers: Object.fromEntries(VIEWS.map((v) => [v, {lead: "", more: ""}])),
    trials: TRIALS, chain: CHAIN, peers: PEERS, newer: null, rules: [],
    by_country: AREAS, people: PEOPLE,
    china: {bars: [{key: "trials", label: "Late-stage trial sites", share: 0.8, text: "8 of 10", note: "", about: false, rating: "B", evidence: []}], made: [], to_us: [], late: true, resting: ["ALPHA-1", "BETA-2"], only: ["BETA-2"]},
    sources: {}, values: {loaded: false, unit: null, rows: {}},
  };
}
