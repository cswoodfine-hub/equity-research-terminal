/**
 * core.js: what the Footprint tab shows, worked out from the payload of
 * GET /companies/{ticker}/footprint. No page and no map library here, so the node tests in
 * frontend/tests/footprint cover every rule a reader depends on.
 *
 * Nothing is valued or estimated. A figure on the page is a figure in the payload, and a
 * missing one stays missing.
 */

// ---------------------------------------------------------------------------------------------
// Words and lists
// ---------------------------------------------------------------------------------------------

export const VIEWS = [
  {id: "plants", label: "Key plants", asks: "What depends on one place?"},
  {id: "fda", label: "Regulatory standing", asks: "Could an inspection stop a drug?"},
  {id: "supply", label: "US supply and tariffs", asks: "Where is each US product made?"},
  {id: "capacity", label: "New capacity", asks: "Is growth being built, and when?"},
  {id: "china", label: "China exposure", asks: "How much rests on China?"},
  {id: "trials", label: "Clinical trials", asks: "Where will the evidence come from?"},
  {id: "chain", label: "Supply chain", asks: "Where does each medicine go, from ingredient to patient?"},
  {id: "people", label: "People and sales", asks: "Where does it employ and earn?"},
];
// The first four read the company's sites, and the site options narrow them. The others read
// countries, trials, one medicine's way to its patients (chain.js), or a filing's split of a total.
const OF_SITES = new Set(["plants", "fda", "supply", "capacity"]);
export const ofSites = (view) => OF_SITES.has(view);
export const CHINA = "CN";          // the mainland: Hong Kong, Macau and Taiwan are counted apart
export const MAPS = [
  {id: "globe", label: "Globe"}, {id: "flat", label: "Flat map"}, {id: "table", label: "Table"},
];
export const TYPES = [
  {id: "own", label: "Own plant", shape: "circle"},
  {id: "contract", label: "Contract or partner plant", shape: "diamond"},
  {id: "rnd", label: "R&D centre", shape: "triangle"},
  {id: "headquarters", label: "Headquarters", shape: "square"},
  {id: "distribution", label: "Release or distribution", shape: "bar"},
  {id: "treatment", label: "Treatment centre", shape: "plus"},
];
export const STEPS = [
  {id: "api", label: "Active ingredient"}, {id: "biologic", label: "Biologic drug substance"},
  {id: "vector", label: "Vector"}, {id: "cells", label: "Cell processing"},
  {id: "fill", label: "Filling or finishing"}, {id: "device", label: "Device assembly"},
  {id: "pack", label: "Packaging"}, {id: "test", label: "Testing"},
  {id: "release", label: "Batch release"},
];
export const STATUSES = [
  {id: "open", label: "Operating", of: ["operating"]},
  {id: "building", label: "Being built", of: ["construction", "built"]},
  {id: "announced", label: "Announced", of: ["announced"]},
  {id: "gone", label: "Closed, closing or sold", of: ["closing", "closed"]},
];
export const FDA = {
  OAI: {label: "Serious findings", full: "Official action indicated", glyph: "bang", tone: "down", rank: 4},
  VAI: {label: "Some findings", full: "Voluntary action indicated", glyph: "dash", tone: "flag", rank: 2},
  none: {label: "No record", full: "None listed", glyph: "query", tone: "muted", rank: 1},
  NAI: {label: "No findings", full: "No action indicated", glyph: "check", tone: "up", rank: 0},
};
/** What FDA last made of a plant, in plain words, with FDA's own beside them. */
export const resultOf = (site) => FDA[site.fda && FDA[site.fda.state] ? site.fda.state : "none"];
export const BADGES = {
  warning_letter: {letter: "W", label: "Warning letter", tone: "down"},
  rejection: {letter: "R", label: "Rejection", tone: "down"},
  decision: {letter: "D", label: "Decision ahead", tone: "fda"},
};
// A project's stage as a fill: an outline is a plan, a half is a building site, a solid mark
// is a finished building, and a cross is one that adds nothing, or takes a plant away.
export const PROJECT_FILL = {announced: "none", construction: "half", built: "solid",
  approved: "solid", operating: "solid", closing: "cross", closed: "cross", selling: "cross",
  sold: "cross", paused: "cross", cancelled: "cross"};
export const STAGES = {commercial: "", clinical: "for trials", planned: "planned",
  authorised: "allowed only", ended: "ended", unstated: "use not confirmed"};
export const MARKS = {filed: "Filed", published: "Published", judgement: "Judgement",
  estimated: "Estimated"};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const MISSING = "\u2013";

/** 24 Dec 2026, Dec 2026 or 2026: as much of a date as the source gives. */
export function dateText(iso) {
  const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$/.exec(iso || "");
  if (!m) return "";
  const month = m[2] ? MONTHS[Number(m[2]) - 1] : "";
  return [m[3] ? String(Number(m[3])) : "", month, m[1]].filter(Boolean).join(" ");
}

/** Whose a thing is, as the opening sentence writes it: BioMarin's, United Therapeutics'. */
export const whose = (name) => (name.endsWith("s") ? `${name}'` : `${name}'s`);

/** A stated period as short as the terminal writes it: Q4 2027, H1 2028. */
export function brief(when) {
  return (when || "").replace(/^(First|Second|Third|Fourth) (quarter|half) of (\d{4})$/,
    (all, n, part, year) => `${part === "half" ? "H" : "Q"}${["First", "Second", "Third", "Fourth"].indexOf(n) + 1} ${year}`);
}

const SIGNS = {USD: "$", GBP: "\u00a3", EUR: "\u20ac"};
export function money(value, unit) {
  if (value === null || value === undefined || !Number.isFinite(value)) return MISSING;
  const sign = SIGNS[unit || "USD"] || `${unit} `;
  const size = Math.abs(value);
  const text = size >= 9.995e8 ? `${(size / 1e9).toFixed(2)}bn` : `${Math.round(size / 1e6).toLocaleString("en-GB")}m`;
  return `${value < 0 ? "\u2212" : ""}${sign}${text}`;
}
export function percent(share) {
  if (share === null || share === undefined || !Number.isFinite(share)) return MISSING;
  const p = share * 100;
  return p > 0 && p < 1 ? "under 1%" : `${Math.round(p)}%`;
}
/** The same where there is only room for a figure: a column, or a label on the map. */
export const tight = (share) => percent(share).replace("under ", "<");
export function count(n, noun) { return `${n.toLocaleString("en-GB")} ${noun}${n === 1 ? "" : "s"}`; }
export function list(words) {
  return words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}
const labelOf = (table, id) => (table.find((t) => t.id === id) || {label: id}).label;
export const stepLabel = (id) => labelOf(STEPS, id);

// ---------------------------------------------------------------------------------------------
// State and filters
// ---------------------------------------------------------------------------------------------

/** What the reader has chosen, on the view ``page`` opens on. A null set is "everything".
 * ``all`` is for early trials as well as late ones, ``plants`` for plants drawn among the trial
 * sites and ``measure`` for what the countries are shaded by, where null leaves either to the
 * page. */
export function start(page) {
  return {view: page ? page.opens : "plants", map: "globe", product: "", types: null, steps: null, statuses: null,
    sure: false, all: false, phases: null, states: null, rests: null, plants: null, measure: null, at: null};
}
/** Nothing picked and nothing held back, on the view and the map in hand. */
export const cleared = (s) => ({...start(), view: s.view, map: s.map});

/** What a site is, first what it mainly is. */
export function typesOf(site) {
  return (site.group ? [site.group] : []).concat(site.kinds.filter((k) => k !== "manufacturing"));
}
/** Its types as one phrase: "Own plant, release or distribution". */
export function typeText(site) {
  return typesOf(site).map((t) => labelOf(TYPES, t)).map((t, i) => (i && t !== "R&D centre" ? t[0].toLowerCase() + t.slice(1) : t)).join(", ");
}
const bucketOf = (site) => (STATUSES.find((b) => b.of.includes(site.status)) || {}).id;
const stepsOf = (site) => new Set(site.links.filter((l) => l.mine).map((l) => l.step));
/** What the evidence box leaves: a plant, or a medicine's tie to one, rated A or B. */
const firm = (row) => row.rating === "A" || row.rating === "B";
const tiesOf = (site, sure) => site.links.filter((l) => l.mine && (!sure || firm(l)));
/** The sales resting on a site. ``firm`` is sent only where leaving out the weaker ties changes them. */
export const stakeOf = (site, sure) => (sure && site.revenue.firm) || site.revenue;

/** The filters worth offering: only values that some site the view draws has, each with its count. */
export function options(page, view = "") {
  const sites = page.sites.filter((x) => drawn(x, view));
  const tally = (table, of) => table
    .map((t) => ({...t, n: sites.filter((s) => of(s).includes(t.id)).length}))
    .filter((t) => t.n);
  return {
    types: tally(TYPES, typesOf),
    steps: tally(STEPS, (s) => [...stepsOf(s)]),
    statuses: tally(STATUSES, (s) => [bucketOf(s)]),
    sure: sites.filter(firm).length,
  };
}

/** How many options are narrowing the view in hand. */
export function filtersOn(s) {
  if (s.view === "trials") return ["phases", "states", "rests"].filter((k) => s[k]).length;
  return ofSites(s.view) ? ["types", "steps", "statuses"].filter((k) => s[k]).length + (s.sure ? 1 : 0) : 0;
}

/** Whether plants are drawn among the trial sites. A company that opens on its trials has
 * nothing on sale, and the plants lined up for it are the other half of its story. */
export const plantsOn = (page, s) => (s.plants === null ? page.opens === "trials" : s.plants);

/** What the people view shades countries by: the measure picked, or the one it opens on. None
 * where no total is on file. */
export function measureOf(page, s) {
  const {measures, first} = page.people;
  return measures.find((m) => m.key === s.measure) || measures.find((m) => m.key === first) || null;
}
/** The standing sites a company runs itself, those with a staff figure first and then its head
 * office. */
export function ownSites(page) {
  const weigh = (x) => (x.facts.staff ? 2 : 0) + (x.kinds.includes("headquarters") ? 1 : 0);
  return page.sites.filter((x) => (x.role === "owned" || x.role === "leased") && ["operating", "built", "closing"].includes(x.status))
    .sort((a, b) => weigh(b) - weigh(a) || (a.name < b.name ? -1 : 1));
}

/** Whether a view of the company's sites draws this one. Offices and research centres are drawn
 * with its people, and where one is being built. Inspections and tariffs are read only for plants
 * that stand: one on paper has nothing to inspect and ships nothing. */
function drawn(site, view) {
  if (view === "fda" || view === "supply") return Boolean(site.built && site.group);
  return view !== "plants" || Boolean(site.group);
}
/** The sites a view and the filters leave. */
export function shown(page, s) {
  if (s.view === "china") return page.sites;
  if (s.view === "trials") return plantsOn(page, s) ? page.sites.filter((x) => x.group && !["closing", "closed"].includes(x.status)) : [];
  if (s.view === "people") {
    // A site says where people work and nothing about where a sale is made.
    const m = measureOf(page, s), picked = s.at && s.at.kind === "site" ? s.at.id : "";
    return ownSites(page).filter((x) => !m || m.key !== "sales" || !m.rows.length || x.id === picked);
  }
  return page.sites.filter((site) => {
    if (!drawn(site, s.view)) return false;
    if (s.types && !typesOf(site).some((t) => s.types.includes(t))) return false;
    if (s.steps && ![...stepsOf(site)].some((t) => s.steps.includes(t))) return false;
    if (s.statuses && !s.statuses.includes(bucketOf(site))) return false;
    return !s.sure || firm(site);
  });
}

export function productOf(page, key) { return page.products.find((p) => p.key === key) || null; }
export function siteOf(page, id) { return page.sites.find((x) => x.id === id) || null; }
const tiedTo = (product) => (l) => String(l.asset_id || l.product) === product.key;
const makes = (site, product, sure) => tiesOf(site, sure).some(tiedTo(product));

// ---------------------------------------------------------------------------------------------
// Marks
// ---------------------------------------------------------------------------------------------

export const SMALL_R = 5;
export const LARGE_R = 17;
const BRIEF = 18;                  // letters in a staff count that a label has room for

/** A dose that lasts hours is made near each patient, at many plants alike. No one of them
 * holds up its sales, so its marks are lit and never sized. */
export const SPREAD = "one_of_many";
const spreads = (site, product, sure) => tiesOf(site, sure).some((l) => l.counted && l.sole === SPREAD && (!product || tiedTo(product)(l)));
/** The sales a mark is drawn at: the site's, or one product's where it is made there. With the
 * evidence box ticked, a medicine that nothing rated A or B ties to the site adds nothing. */
export function sizeOf(site, product, sure = false) {
  if (!product) return stakeOf(site, sure).size;
  const here = tiesOf(site, sure).some((l) => l.counted && l.sole !== SPREAD && tiedTo(product)(l));
  return here && product.revenue ? product.revenue.value : 0;
}
/** Area follows sales, so twice the sales reads as twice the mark. */
export function radius(value, most) {
  if (!(value > 0) || !(most > 0)) return SMALL_R;
  return SMALL_R + (LARGE_R - SMALL_R) * Math.sqrt(Math.min(1, value / most));
}
// How far each shape's furthest point stands from its middle, for a radius of one. The shapes
// cover the same area, so a diamond reaches further than a circle.
export const REACH = {circle: 1, diamond: 1.25, triangle: 1.35, square: 0.89, bar: 1.2, plus: 1.1};
export const reach = (mark) => mark.r * REACH[mark.shape] + (mark.ring ? 4 : 0);
/** The largest sales at one site, over every site, so a filter never rescales the marks. */
export function largest(page) { return Math.max(0, ...page.sites.map((s) => s.revenue.size)); }

export function badgesOf(page, site) {
  const out = [];
  for (const kind of ["warning_letter", "rejection"]) {
    if (site.events.some((e) => e.kind === kind)) out.push(kind);
  }
  if (page.due.some((d) => d.kind === "decision" && d.sites.includes(site.id))) out.push("decision");
  return out;
}
/** The one medicine a company has plants on file for, where it has only one: its plants are then
 * told apart by what each does and not by sales, which would be the same figure at every one. */
export function lone(page) {
  const some = page.products.filter((p) => p.sites.length);
  return some.length === 1 ? some[0] : null;
}
/** The project that says most about a site: the company's own before another company's, what is
 * still to come before what is closing or being sold, and of each the largest. */
export function mainProject(site) {
  const weight = (p) => (p.whose ? 0 : 4) + (p.ahead ? 2 : p.leaving ? 1 : 0);
  const own = site.projects.slice().sort((a, b) => weight(b) - weight(a) || (b.amount || 0) - (a.amount || 0));
  return own[0] || null;
}
/** Whose only plant a site is for some medicines sold from it. A company that says "our only
 * plant" has not said that nobody else makes the medicine, and a register sometimes names who
 * does. */
export function alone(page, site) {
  if (!site.revenue.only_products.length) return "";
  const own = site.links.some((l) => l.mine && l.counted && l.sole === "own_only");
  return own ? `${whose(page.name)} only plant` : "Only plant";
}
/** A text's sentences, each with the space after it. A full stop inside a figure ends none. */
export const sentences = (text) => text.match(/[^.]+(?:\.(?!\s|$)[^.]*)*\.?\s*/g) || [text];
/** A site's name inside a sentence that lists several: "Lonza (Visp)", because many names hold
 * a comma of their own. */
export const called = (site) => site.name.replace(/^([^,]+), (.+)$/, "$1 ($2)");
/** What a map calls a site: its town, or its own name where the town is not part of it, as
 * BioMarin's Shanbally plant stands in Ringaskiddy and Lilly's Lehigh Valley plant in Fogelsville. */
export function town(site) {
  const at = site.place.split(",")[0], [who, where] = site.name.split(", ");
  if (site.group !== "own" || site.name.toLowerCase().includes(at.toLowerCase())) return at;
  if (!where || !(site.operator || "").includes(who)) return who;
  return /^[a-z]/.test(where) ? at : where;
}

const RECENT = 18;                  // months a warning letter counts as recent
/** A plant's newest FDA warning letter of the last 18 months. */
export function letterOf(page, site) {
  const [y, m, d] = page.as_of.split("-").map(Number), at = y * 12 + m - 1 - RECENT;
  const since = `${Math.floor(at / 12)}-${String((at % 12) + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  return site.events.find((e) => e.kind === "warning_letter" && e.date >= since) || null;
}
/** A standing plant FDA wrote up most seriously at its last inspection, or warned of late. */
export const serious = (page, site) => Boolean(site.built && site.group && (site.fda.state === "OAI" || letterOf(page, site)));
const PLAIN = {api: "Ingredient", biologic: "Ingredient", vector: "Vector", cells: "Cells", fill: "Finished dose", device: "Device", pack: "Packing", test: "Testing", release: "Release"};
/** A step in the word or two there is room for beside a plant. */
export const plainStep = (id) => PLAIN[id] || id;
/** The jobs a plant does for a medicine: its step, or where the medicine has several active ingredients one job for each
 * that it makes (``jobs`` in backend/footprint_words.py). In a job with a question mark no source says which it is. */
export const jobsOf = (row) => row.jobs || [row.step];
export const unsaid = (job) => job.includes("?");
/** A step in a few words, or how many of a medicine's active ingredients where the plant does not make them all. */
export const inShort = (link) => (link.part && link.part.names.length ? `${link.part.names.length} of ${link.part.of} ingredients` : plainStep(link.step));
/** The same beside a mark on the map, by name where the names are short. */
const beside = (link) => {
  const names = link.part ? link.part.names.join(", ") : "";
  return names && names.length <= 22 ? names.replace(/^./, (c) => c.toUpperCase()) : inShort(link);
};

/** One site as the view draws it. ``rank`` says which of several sites close together
 * stands for the group: the largest, or in the regulatory view the one in most trouble. */
export function markOf(page, site, s, most) {
  const product = s.product ? productOf(page, s.product) : null;
  const type = typesOf(site)[0], ties = tiesOf(site, s.sure);
  const size = sizeOf(site, product, s.sure);
  const planned = ties.some((l) => ["planned", "clinical", "authorised"].includes(l.stage));
  const mark = {
    shape: (TYPES.find((t) => t.id === type) || {shape: "circle"}).shape,
    tone: "muted", fill: "none", glyph: "", badges: [], r: radius(size, most),
    ring: ties.some((l) => l.counted && (l.sole === "only" || (l.sole === "own_only" && stakeOf(site, s.sure).only > 0))),
    rough: site.precision === "city", dim: !!product && !makes(site, product, s.sure),
    title: town(site), figure: "", rank: size / (most || 1),
  };
  if (s.view === "plants") {
    const bad = serious(page, site), one = product || lone(page);
    if (one) {
      const links = ties.filter((l) => l.stage !== "ended" && tiedTo(one)(l)), live = links.filter((l) => l.counted);
      mark.r = live.length ? 10 : 6; mark.tone = bad ? "down" : links.length ? "up" : "muted"; mark.fill = live.length ? "solid" : "none";
      mark.figure = [...new Set((live.length ? live : links).map(beside))].slice(0, 2).join(", "); mark.worded = true;
      mark.ring = live.some((l) => l.sole === "only" || l.sole === "own_only"); mark.rank = live.length ? 1 : 0.5;
    } else if (size > 0) {
      // A share of sales where the company reports a total for the year, and the sales themselves where none of its plants has one.
      const share = stakeOf(site, s.sure).share;
      mark.tone = bad ? "down" : "up"; mark.fill = "solid";
      mark.figure = share ? tight(share) : page.sites.some((x) => x.revenue.share) ? "" : money(size, page.revenue.total ? page.revenue.total.unit : "USD");
    } else if (spreads(site, product, s.sure)) { mark.tone = "up"; mark.fill = "solid"; mark.rank += 0.002; }
    else if (site.group && planned) { mark.tone = "up"; mark.rank += 0.001; }
  } else if (s.view === "fda") {
    const state = FDA[site.fda.state] || FDA.none;
    mark.tone = state.tone; mark.glyph = state.glyph; mark.fill = state === FDA.none ? "none" : "solid";
    mark.badges = badgesOf(page, site);
    mark.r = Math.max(8, mark.r);
    mark.rank = Math.max(state.rank, mark.badges.some((b) => b !== "decision") ? 3 : 0) + Math.min(0.9, mark.rank);
    mark.figure = site.fda.ended ? dateText(site.fda.ended) : "";
  } else if (s.view === "supply") {
    // Small marks: the colour under them, which is the country's rate, is what this view says.
    mark.tone = "text"; mark.fill = size > 0 || spreads(site, product, s.sure) ? "solid" : "none"; mark.r = SMALL_R + (mark.r - SMALL_R) * 0.4;
  } else if (s.view === "china") {
    const names = [...new Set(site.links.filter((l) => l.mine && l.counted).map((l) => l.product))];
    mark.dim = site.country !== CHINA; mark.ring = false; mark.r = 8;
    mark.fill = PROJECT_FILL[site.status]; mark.tone = mark.fill === "cross" ? "muted" : "up";
    mark.figure = names.length > 1 ? count(names.length, "medicine") : names.join(""); mark.worded = true;
    mark.rank = (site.group ? 2 : 1) + (site.built ? 0.5 : 0) + Math.min(0.4, 0.1 * names.length);
  } else if (s.view === "trials") {
    // A second layer, so small and without figures: the trial sites are what this view is about.
    mark.dim = !!s.product && (!product || !makes(site, product));
    mark.ring = false; mark.tone = "up"; mark.fill = size > 0 ? "solid" : "none"; mark.r = SMALL_R + 1;
  } else if (s.view === "people") {
    // Small and white over the shaded countries, and solid where a count of its staff is on file.
    const staff = site.facts.staff ? site.facts.staff.text : "";
    mark.dim = false; mark.ring = false; mark.tone = "text"; mark.fill = staff ? "solid" : "none"; mark.r = SMALL_R + 1;
    mark.figure = staff.length <= BRIEF ? staff : ""; mark.worded = true;
    mark.rank = (staff ? 2 : 0) + (site.kinds.includes("headquarters") ? 1 : 0) + Math.min(0.9, mark.rank);
  } else {
    const project = mainProject(site);
    if (!project) mark.dim = true;
    else {
      // Another company's project at a plant the two share is grey and carries that company's name.
      const fill = PROJECT_FILL[project.status], theirs = Boolean(project.whose);
      mark.theirs = theirs; mark.tone = fill === "cross" || theirs ? "muted" : "up"; mark.fill = fill; mark.r = 9;
      mark.rank = theirs ? 0 : (project.ahead ? 2 : fill === "cross" ? 0.1 : 1) + Math.min(0.9, (project.amount || 0) / 1e11);
      mark.worded = theirs;
      mark.figure = theirs ? whose(project.whose)
        : [project.amount ? money(project.amount, project.currency) : "", dateText(project.due)].filter(Boolean).join(", ");
    }
    mark.ring = false;
  }
  return mark;
}

/** Every site in the view with its mark, lit ones first and the heaviest first of those. Of
 * two that weigh the same the company's own plant leads. */
export function marks(page, s) {
  const most = largest(page);
  return shown(page, s).map((site) => ({site, mark: markOf(page, site, s, most)}))
    .sort((a, b) => (a.mark.dim - b.mark.dim) || b.mark.rank - a.mark.rank
      || (b.site.group === "own") - (a.site.group === "own") || (a.site.name < b.site.name ? -1 : 1));
}

/** Two sites nearer than this, in pixels, are one place at the zoom in hand. */
const ONE_PLACE = 8;
/** Sites too close to draw apart, as one mark each. ``apart(a, b)`` is the distance between
 * two sites in pixels. A place is never split: a small plant follows the large one beside it
 * into that one's mark, or the map would name the town by the lesser of the two. In the tariff
 * view a mark stands for one rate, and never for plants in the US with plants outside it. */
export function groups(items, apart, view, page) {
  const out = [];
  const rate = (site) => (site.country === "US" ? "US" : (page.tariff.countries[site.country] || {}).rate);
  for (const item of items) {
    if (item.mark.dim) continue;
    const may = view === "supply" ? out.filter((g) => rate(g.lead.site) === rate(item.site)) : out;
    const home = may.find((g) => g.members.some((m) => apart(m.site, item.site) < ONE_PLACE))
      || may.find((g) => apart(g.lead.site, item.site) < Math.max(20, reach(g.lead.mark) + reach(item.mark) + 3));
    if (home) home.members.push(item); else out.push({lead: item, members: [item]});
  }
  return out;
}

const RAD = Math.PI / 180;
/** Angle between two places on the sphere, in radians. */
export function angle(a, b) {
  const p = Math.sin((b.lat - a.lat) * RAD / 2), q = Math.sin((b.lon - a.lon) * RAD / 2);
  const h = p * p + Math.cos(a.lat * RAD) * Math.cos(b.lat * RAD) * q * q;
  return 2 * Math.asin(Math.min(1, Math.sqrt(h)));
}

const MOST_TILT = 34;              // degrees the opening leans from the equator
/** A place as a point on a sphere of radius one. */
export const unit = ({lon, lat}) => [Math.cos(lat * RAD) * Math.cos(lon * RAD), Math.cos(lat * RAD) * Math.sin(lon * RAD), Math.sin(lat * RAD)];
const back = ([x, y, z]) => ({lon: Math.atan2(y, x) / RAD, lat: Math.atan2(z, Math.hypot(x, y)) / RAD});
/** The middle of some places on the sphere, each pulling by its weight. */
export function middle(places, weigh = () => 1) {
  const sum = [0, 0, 0];
  for (const p of places) unit(p).forEach((v, i) => { sum[i] += v * weigh(p); });
  return back(sum);
}
/** Where the globe opens: the middle of the lit sites by weight, turned if it must be so
 * that the heaviest one is in plain sight, at most ``lean`` degrees from the middle. ``front``
 * leaves out those that would be behind it, which would otherwise pull the rest towards the rim. */
export function opening(items, {front = false, lean = 50} = {}) {
  const lit = items.filter((i) => !i.mark.dim);
  if (!lit.length) return {lon: -30, lat: 25, k: 1};
  const weight = new Map(lit.map(({site, mark}) => [site, 0.2 + Math.sqrt(Math.max(0, mark.rank))]));
  const pull = (places) => middle(places, (site) => weight.get(site));
  let at = pull([...weight.keys()]);
  const seen = front ? [...weight.keys()].filter((site) => angle(at, site) < 80 * RAD) : [];
  if (seen.length) at = pull(seen);
  at.lat = Math.max(-MOST_TILT, Math.min(MOST_TILT, at.lat));
  const top = lit[0].site;
  for (let i = 0; i < 20 && angle(at, top) > lean * RAD; i += 1) {
    const a = unit(at), b = unit(top);
    at = back(a.map((v, j) => v + 0.15 * b[j]));
  }
  const spread = Math.max(...lit.map(({site}) => angle(at, site)));
  const k = spread < 0.5 ? Math.min(2.4, 0.7 / Math.max(0.12, Math.sin(spread) + 0.1)) : 1;
  return {lon: at.lon, lat: Math.max(-MOST_TILT, Math.min(MOST_TILT, at.lat)), k: Math.max(1, k)};
}

/** Whether the three heaviest things a view draws are all out of sight, so that turning to the
 * view would open it on a side of the globe with none of what it is about. Where a view is about
 * the largest share, ``most`` is one: the heaviest alone must be seen. */
export function lost(items, inSight, most = 3) {
  const top = items.filter((i) => !i.mark.dim).slice(0, most);
  return top.length > 0 && !top.some(({site}) => inSight(site));
}

/** Lit sites a globe hides behind itself, by country and most first. A mark that stands for a
 * whole country's trial sites counts them all (``n``), and one that stands for a share of sales
 * or staff says that (``figure``). */
export function hidden(items, inSight) {
  const by = new Map();
  for (const {site, mark} of items) {
    if (mark.dim || inSight(site)) continue;
    const have = by.get(site.country) || {code: site.country, name: site.country_name, n: 0, figure: mark.share ? mark.figure : "", lon: site.lon, lat: site.lat};
    have.n += mark.n || 1; by.set(site.country, have);
  }
  return [...by.values()].sort((a, b) => b.n - a.n || (a.name < b.name ? -1 : 1));
}

// ---------------------------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------------------------

const hits = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

const CORNERS = [[1, -1], [-1, -1], [1, 1], [-1, 1]];
/** The middles of a mark's letters, out from one corner of it and measured from its own middle. */
export const badgeSpots = (mark, [across, down] = CORNERS[0]) =>
  mark.badges.map((_, i) => [across * (mark.r * 0.75 + 7 + 15 * i), down * (mark.r * 0.75 + 6)]);
/** The corner each mark's letters stand at: up and to the right, or the first of the others
 * where they cover no other mark and no other letters. */
export function badgeCorners(points) {
  const taken = points.map((p) => ({id: p.id, x: p.x - p.r, y: p.y - p.r, w: 2 * p.r, h: 2 * p.r}));
  const out = new Map();
  for (const p of points.filter((q) => q.mark.badges.length)) {
    const boxes = (corner) => badgeSpots(p.mark, corner).map(([x, y]) => ({id: p.id, x: p.x + x - 8, y: p.y + y - 8, w: 16, h: 16}));
    const corner = CORNERS.find((c) => boxes(c).every((b) => taken.every((t) => t.id === p.id || !hits(b, t)))) || CORNERS[0];
    out.set(p.id, corner);
    taken.push(...boxes(corner));
  }
  return out;
}

/** A side as up or down (-1, 0, 1) and left or right (-1, 0, 1). */
export function sideOf(side) {
  return [side.startsWith("above") ? -1 : side.startsWith("below") ? 1 : 0,
    side.endsWith("right") ? 1 : side.endsWith("left") ? -1 : 0];
}
/** The box of a label on one side of its mark, ``far`` pixels further out than it need be. The
 * site being read has square corners drawn about it (``boxed``), so its label clears those. */
export function spotOf(p, side, w, h, far = 0) {
  const [up, across] = sideOf(side);
  const off = far + (!up || !across ? p.r + 6 : p.boxed ? p.r + 2 : p.r * 0.7 + 3);
  return {x: across > 0 ? p.x + off : across < 0 ? p.x - off - w : p.x - w / 2,
    y: up < 0 ? p.y - off - h : up > 0 ? p.y + off : p.y - h / 2, w, h};
}
/** The line that ties a label set further out to its mark, edge to edge. */
export function tie(p, box) {
  const x2 = Math.max(box.x, Math.min(p.x, box.x + box.w)), y2 = Math.max(box.y, Math.min(p.y, box.y + box.h));
  const at = (p.r + 1) / (Math.hypot(x2 - p.x, y2 - p.y) || 1);
  return {x1: p.x + (x2 - p.x) * at, y1: p.y + (y2 - p.y) * at, x2, y2};
}
/** A line as small boxes along it, to hold against marks and labels. */
function beads({x1, y1, x2, y2}) {
  const n = Math.max(1, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 4));
  return Array.from({length: n}, (_, i) => ({x: x1 + (x2 - x1) * (i / n) - 1.5, y: y1 + (y2 - y1) * (i / n) - 1.5, w: 3, h: 3}));
}

const SIDES = ["right", "left", "above", "below", "above right", "above left", "below right", "below left"];
const OVER = ["over", "above", "below", "right", "left"];      // a country's name lies across its middle
const FURTHER = [0, 18, 34, 52];
const HEAVY = 4;                   // labels that may stand off their mark on a line of their own

/** A side for each label, heaviest first, that covers no mark, badge or label, stays inside the
 * box and out from under what lies over the map (``covers``). One of the heaviest that fits
 * nowhere close stands further out, tied to its mark by a line. Any other is left off, down to
 * how many sites its mark stands for (``short``, its width), and hovering the mark still says
 * it. ``held`` keeps the side a label had, so labels do not hop as the map turns. */
export function placeLabels(points, box, held, covers = []) {
  const placed = covers.slice(), out = new Map();
  const spots = points.filter((p) => p.r).map((p) => ({id: p.id, x: p.x - p.r, y: p.y - p.r, w: 2 * p.r, h: 2 * p.r}))
    .concat(points.flatMap((p) => (p.badges || []).map(([x, y]) => ({id: "", x: p.x + x - 8, y: p.y + y - 8, w: 16, h: 16}))));
  const free = (p, spot) => !placed.some((q) => hits(spot, q)) && !spots.some((q) => q.id !== p.id && hits(spot, q));
  const inside = (spot) => spot.x >= box.x && spot.y >= box.y && spot.x + spot.w <= box.x + box.w && spot.y + spot.h <= box.y + box.h;
  // A country's name stood further out goes the way that leaves its nearest neighbours behind.
  const outward = (p) => {
    const near = points.filter((q) => q.over && q !== p).map((q) => [p.x - q.x, p.y - q.y, (p.x - q.x) ** 2 + (p.y - q.y) ** 2]).filter(([, , d]) => d > 0);
    const [x, y] = near.reduce(([a, b], [dx, dy, d]) => [a + dx / d, b + dy / d], [0, 0]);
    const along = (side) => { const [up, across] = sideOf(side); return (x * across + y * up) / Math.hypot(up, across); };
    return SIDES.slice().sort((a, b) => along(b) - along(a));
  };
  const put = (p, w, h, short, reaches) => {
    const old = held && held.get(p.id), was = old && !(p.over && old.far) ? old : {side: "", far: 0};
    const tries = reaches.flatMap((far) => (!p.over ? SIDES : far ? outward(p) : OVER).map((side) => ({side, far})))
      .sort((a, b) => (b.side === was.side && b.far === (was.far || 0)) - (a.side === was.side && a.far === (was.far || 0)));
    for (const {side, far} of tries) {
      const spot = spotOf(p, side, w, h, far), line = far ? beads(tie(p, spot)) : [];
      // A country's line starts among the marks that stand in it, and may run behind them.
      const open = (q) => (p.over ? !placed.some((r) => hits(q, r)) : free(p, q));
      if (!inside(spot) || !free(p, spot) || !line.every(open)) continue;
      placed.push(spot, ...line);
      out.set(p.id, {side, short, far});
      return;
    }
  };
  points.forEach((p, i) => { if (p.w) put(p, p.w, p.h, false, i < HEAVY ? FURTHER : [0]); });
  for (const p of points) if (p.short && !out.has(p.id)) put(p, p.short, 16, true, [0]);
  return out;
}

/** What a group's label says. In the tariff view it is the country and its rate, once a
 * country (``seen`` remembers), because the rate is the country's and not the plant's. */
export function labelFor(set, view, page, seen) {
  const {site, mark} = set.lead;
  if (view !== "supply") return {title: mark.title, figure: mark.figure, worded: mark.worded};
  const rule = page.tariff.countries[site.country];
  if (seen.has(site.country) || !rule) return {title: mark.title, figure: ""};
  seen.add(site.country);
  return {title: site.country_name, figure: `${rule.rate}%`};
}

/** A group in words, for a reader who cannot see the map. */
export function spoken(set, view) {
  const {site, mark} = set.lead;
  const more = set.members.length - 1;
  const said = view === "fda" ? [`FDA: ${(FDA[site.fda.state] || FDA.none).label.toLowerCase()}`, ...mark.badges.map((b) => BADGES[b].label.toLowerCase())]
    : view === "capacity" ? [mark.theirs && `${mark.figure} project`, (mainProject(site) || {status_text: ""}).status_text.toLowerCase(), !mark.theirs && mark.figure]
      : view === "china" ? [site.status_text.toLowerCase(), mark.figure && `makes ${mark.figure}`]
        : view === "chain" ? [mark.figure.toLowerCase(), mark.fill === "none" && "not in use for it yet"]
          : view === "people" ? [site.facts.staff && `staff: ${site.facts.staff.text}`]
            : [mark.figure && (mark.worded ? mark.figure.toLowerCase() : `${mark.figure} of sales`), mark.ring && "the company's only plant for some of them"];
  return [site.name, site.place, ...said].filter(Boolean).join(", ") + (more ? `, and ${count(more, "more site")} close by` : "");
}

// ---------------------------------------------------------------------------------------------
// Countries
// ---------------------------------------------------------------------------------------------

/** A rate's colour. A day before the tariff was in force has none. */
export function rateTone(rate) { return rate === undefined ? "muted" : rate <= 0 ? "up" : rate <= 25 ? "flag" : "down"; }

/** What a country is drawn as: the tariff on what is made there, a place the company says it
 * works in without giving an address, or simply one with a site. */
export function countries(page, s, items) {
  const out = new Map();
  if (s.view === "people") return out;           // people.js shades them, by region and not one by one
  const put = (id, value) => out.set(id, {...(out.get(id) || {}), ...value});
  for (const {site, mark} of items) {
    if (mark.dim) continue;
    put(site.country_id, {code: site.country, name: site.country_name, sites: true});
    const rule = page.tariff.countries[site.country];
    if (s.view === "supply" && rule) put(site.country_id, {rate: rule.rate, tone: rateTone(rule.rate)});
  }
  if (s.view === "plants" && !s.product) {
    for (const c of page.countries) if (c.kind === "operations" && !out.has(c.id)) put(c.id, {code: c.code, name: c.name, stated: true});
  }
  return out;
}
// The countries whose names want an article, as the server has them (footprint_words.py).
const SPOKEN = {"United States": "the US", "United Kingdom": "the UK", "United Arab Emirates": "the UAE", Netherlands: "the Netherlands",
  Philippines: "the Philippines", "Dominican Republic": "the Dominican Republic"};
/** A country's name inside a sentence. */
export const inWords = (name) => SPOKEN[name] || name;
/** Everything on file about one country, for its panel. */
export function countryOf(page, code) {
  const sites = page.sites.filter((x) => x.country === code);
  const facts = page.countries.filter((c) => c.code === code);
  const known = sites[0] && sites[0].country_name, listed = page.trials.countries[code];
  const counted = Object.values(page.people.names).find(([c]) => c === code);
  const name = known || (facts.length ? facts[0].name : listed ? listed[1] : counted ? counted[1] : code === CHINA ? "China" : code);
  return {code, name, areas: page.by_country.filter((r) => r.area === code), sites: sites.sort((a, b) => b.revenue.size - a.revenue.size || (a.name < b.name ? -1 : 1)),
    facts, rule: page.tariff.countries[code] || null};
}

// ---------------------------------------------------------------------------------------------
// The table
// ---------------------------------------------------------------------------------------------

export const COLUMNS = [
  {id: "name", label: "Site"}, {id: "country", label: "Country"},
  {id: "products", label: "Makes"},
  {id: "sales", label: "Sales that use it", num: true}, {id: "fda", label: "FDA, last look"},
  {id: "rate", label: "US tariff", num: true}, {id: "project", label: "New capacity"},
  {id: "rating", label: "Rating"},
];
const LAST = "\uffff";

export function row(page, site, sure = false) {
  const made = [...new Set(tiesOf(site, sure).filter((l) => l.counted).map((l) => l.product))];
  const rule = page.tariff.countries[site.country];
  const project = mainProject(site);
  const state = site.fda ? FDA[site.fda.state] || FDA.none : null;
  return {
    id: site.id, name: site.name, country: site.country_name, town: site.city, types: typesOf(site),
    type: typeText(site),
    products: made, sales: sizeOf(site, null, sure) || null,
    fda: state && site.built ? {...state, when: site.fda.ended || ""} : null,
    rate: site.built && rule ? rule.rate : null,
    project: project ? {name: project.name, whose: project.whose, status: project.status_text, amount: project.amount, currency: project.currency, due: project.due} : null,
    rating: site.rating,
  };
}
const KEY = {
  name: (r) => r.name, country: (r) => r.country,
  products: (r) => r.products.length || null, sales: (r) => r.sales,
  fda: (r) => (r.fda ? r.fda.rank * 1e8 + Number((r.fda.when || "0").replace(/-/g, "")) : null),
  rate: (r) => r.rate, project: (r) => (r.project ? r.project.due || LAST : null), rating: (r) => r.rating,
};
/** Rows in the order asked for. A blank is always last, whichever way the column runs. */
export function ordered(rows, keys, sort) {
  if (!sort || !keys[sort.by]) return rows;
  const key = keys[sort.by], way = sort.down ? -1 : 1;
  return rows.map((r, i) => ({r, i, k: key(r)})).sort((a, b) => {
    if (a.k === null || b.k === null) return (a.k === null) - (b.k === null) || a.i - b.i;
    return (a.k < b.k ? -way : a.k > b.k ? way : 0) || a.i - b.i;
  }).map((x) => x.r);
}
export function table(page, s, sort) {
  return ordered(marks(page, s).filter((i) => !i.mark.dim).map((i) => row(page, i.site, s.sure)), KEY, sort);
}

// ---------------------------------------------------------------------------------------------
// The panel's facts
// ---------------------------------------------------------------------------------------------

/** The medicines tied to a site, one line each with its steps, most sales first. */
export function made(page, site) {
  const out = new Map();
  for (const l of site.links) {
    if (!l.mine) continue;
    const key = String(l.asset_id || l.product);
    const have = out.get(key) || {key, asset_id: l.asset_id, name: l.product, revenue: l.revenue, steps: [],
      counted: false, sole: "", sole_text: "", stages: new Set(), markets: new Set(), rows: []};
    if (!have.steps.includes(l.step)) have.steps.push(l.step);
    have.counted = have.counted || l.counted;
    if (l.sole) { have.sole = l.sole; have.sole_text = l.sole_text; }
    have.stages.add(l.stage);
    l.market.forEach((m) => have.markets.add(m));
    have.rows.push(l);
    out.set(key, have);
  }
  return [...out.values()].map((m) => ({...m, others: elsewhere(page, site, m), notes: [...new Set(m.rows.map((l) => l.note).filter(Boolean))]}))
    .sort((a, b) => (b.counted - a.counted) || ((b.revenue || {}).value || 0) - ((a.revenue || {}).value || 0)
      || (a.name < b.name ? -1 : 1));
}

/** Which sales a medicine's figure is, where it is not in the company's own total for the year. */
export function apart(page, r) {
  const total = page.revenue.total;
  if (!r) return "";
  if (r.basis === "pace") return `a year at the pace of ${r.year}`;
  if (r.by) return `${r.year}, as reported by ${r.by}`;
  return total && r.year !== total.year ? `${r.year}, the latest on file` : "";
}

const WORK = {pack: "packs", test: "tests", release: "releases"};
/** What a plant with no sales on file does for the company: its surest use, and that alone. A plant
 * that signs off or packs a medicine on sale is not making it (``made`` is false), and one that a
 * source names without saying it is in use is only named. */
export function doing(site, sure = false) {
  const rows = tiesOf(site, sure);
  for (const [stage, does] of [["commercial", "Makes"], ["planned", "Lined up for"], ["clinical", "Trial supply of"],
    ["authorised", "Allowed to make"], ["unstated", "Named for"]]) {
    const here = rows.filter((l) => l.stage === stage), of = (key, some = here) => [...new Set(some.map((l) => l[key]))];
    if (!here.length) continue;
    const made = stage !== "commercial" || here.some((l) => l.counted), verbs = of("step").filter((k) => WORK[k]).map((k) => WORK[k]);
    return {stage, made, does: made ? does : list(verbs).replace(/^./, (a) => a.toUpperCase()), names: of("product").sort(), steps: of("step"),
      only: of("product", here.filter((l) => l.sole === "only"))};
  }
  return null;
}

const ELSEWHERE = [["EU", "the EU"], ["China", "China"], ["Asia", "Taiwan or Singapore"], ["NZ", "New Zealand"]];
/** Whose record names this plant for a medicine, where no US source does. */
export function onlyFor(m) {
  if (m.markets.has("US") || m.markets.has("World")) return "";
  return ELSEWHERE.filter(([key]) => m.markets.has(key)).map(([, says]) => says).join(", ");
}

/** The other sites on file that do any of the same jobs for the same medicine. */
function elsewhere(page, site, m) {
  const product = page.products.find((p) => p.key === m.key);
  if (!product) return [];
  const here = new Set(product.sites.filter((x) => x.site === site.id && m.steps.includes(x.step)).flatMap(jobsOf));
  const ids = new Set(product.sites.filter((x) => x.site !== site.id && x.stage === "commercial" && jobsOf(x).some((j) => here.has(j))).map((x) => x.site));
  return [...ids].map((id) => siteOf(page, id)).filter(Boolean);
}

/** Products made by others at a shared plant, one line each. */
export function others(site) {
  const out = new Map();
  for (const l of site.links) if (!l.mine) out.set(`${l.owner} ${l.product}`, {owner: l.owner, owner_name: l.owner_name, name: l.product});
  return [...out.values()];
}

/** The sites the summary lists: the three the page names, or with a filter on, the first three
 * of what the filter leaves. */
export function matters(page, s) {
  if (!filtersOn(s)) return page.matters.map((id) => siteOf(page, id));
  const own = {...s, view: "plants", product: ""}, lit = marks(page, own).map((i) => i.site), sells = lit.filter((x) => sizeOf(x, null, s.sure));
  return (sells.length ? sells : lit).slice(0, 3);
}

/** Where one product is made for the US and the rate that country meets. ``named`` are plants a
 * US source names, ``eu`` plants only the EU register does, ``asia`` plants only a licence in
 * Taiwan, Singapore or New Zealand does. Plants in one town are one place, with how many there
 * are, and so are the many plants alike that a country has (``wide``). */
export function supplyOf(page, p) {
  const rate = (code) => (page.tariff.countries[code] || {}).rate;
  const places = (ids) => {
    const out = new Map(), many = new Set(p.sites.filter((x) => x.sole === SPREAD).map((x) => x.site));
    for (const x of ids.map((id) => siteOf(page, id)).filter(Boolean)) {
      const wide = many.has(x.id), at = wide ? `Across ${inWords(x.country_name)}` : town(x);
      const key = `${at}|${x.country}`;
      if (out.has(key)) out.get(key).ids.push(x.id);
      else out.set(key, {ids: [x.id], town: at, country: x.country, rate: rate(x.country), wide});
    }
    return [...out.values()];
  };
  return {key: p.key, name: p.name, revenue: p.revenue,
    named: places(p.us_named), eu: places(p.eu_only), asia: places(p.asia_only), allowed: places(p.allowed),
    origin: p.origin.map((code) => ({code, name: (page.countries.find((c) => c.code === code) || {name: code}).name, rate: rate(code)}))};
}
/** The same for each product with sales on file. */
export function supply(page) {
  return page.products.filter((p) => p.revenue && [p.us_named, p.eu_only, p.asia_only, p.origin, p.allowed].some((x) => x.length))
    .map((p) => supplyOf(page, p));
}

/** Two round figures to show how large a mark is. */
export function scaleSteps(most) {
  if (!(most > 0)) return [];
  const nice = (v) => { const p = 10 ** Math.floor(Math.log10(v)); return [5, 2, 1].map((m) => m * p).find((x) => x <= v) || p; };
  const top = nice(most);
  return [top, nice(top / 8)];
}
