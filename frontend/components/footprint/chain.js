/**
 * chain.js: one medicine's way from its ingredient to its patient, worked out from
 * ``page.chain``: the steps in order, the places at each, and the centres that can give it. No
 * page and no map library here. A line between two places says that one step follows another. It
 * is not a route that anything is known to travel.
 */
import * as core from "./core.js";

/** Kinds of centre that can give a therapy, against those that only collect, operate or train. */
const GIVES = new Set(["gives", "named", "network", "trained"]);
export const KIND = {
  gives: "can give it",
  named: "can give it",
  network: "in the insurer's network",
  trained: "trained to give it",
  collects: "collects cells only",
  surgery: "takes the tumour sample only",
  training: "in training",
  fact: "accredited",
};
export const STAGE = {
  planned: "lined up",
  clinical: "for trials",
  authorised: "allowed only",
  unstated: "use not confirmed",
};
export const DOES = {
  api: "ingredient",
  biologic: "ingredient",
  vector: "virus",
  cells: "makes the dose",
  fill: "finished dose",
  device: "device",
  pack: "packs",
  test: "tests",
  release: "releases",
};
const RECORD = {US: "US", EU: "EU", Asia: "Asian", China: "China", NZ: "New Zealand", World: "company"};
/** Steps that happen at a treatment centre, and those that send something to or from one. */
export const AT_CENTRE = new Set(["collect", "give"]);
const MOVES = {collect: -1, ship: 1, give: 1};

const RAD = Math.PI / 180,
  FAR_STATES = new Set(["AK", "HI", "PR"]);
export const STATES = {
  AL: "Alabama",
  AK: "Alaska",
  AZ: "Arizona",
  AR: "Arkansas",
  CA: "California",
  CO: "Colorado",
  CT: "Connecticut",
  DE: "Delaware",
  DC: "Washington DC",
  FL: "Florida",
  GA: "Georgia",
  HI: "Hawaii",
  ID: "Idaho",
  IL: "Illinois",
  IN: "Indiana",
  IA: "Iowa",
  KS: "Kansas",
  KY: "Kentucky",
  LA: "Louisiana",
  ME: "Maine",
  MD: "Maryland",
  MA: "Massachusetts",
  MI: "Michigan",
  MN: "Minnesota",
  MS: "Mississippi",
  MO: "Missouri",
  MT: "Montana",
  NE: "Nebraska",
  NV: "Nevada",
  NH: "New Hampshire",
  NJ: "New Jersey",
  NM: "New Mexico",
  NY: "New York",
  NC: "North Carolina",
  ND: "North Dakota",
  OH: "Ohio",
  OK: "Oklahoma",
  OR: "Oregon",
  PA: "Pennsylvania",
  PR: "Puerto Rico",
  RI: "Rhode Island",
  SC: "South Carolina",
  SD: "South Dakota",
  TN: "Tennessee",
  TX: "Texas",
  UT: "Utah",
  VT: "Vermont",
  VA: "Virginia",
  WA: "Washington",
  WV: "West Virginia",
  WI: "Wisconsin",
  WY: "Wyoming",
};
/** Where each state sits on a map made of equal squares: its row, then its column. */
export const TILES = {
  AK: [0, 0],
  ME: [0, 10],
  VT: [1, 9],
  NH: [1, 10],
  WA: [2, 0],
  ID: [2, 1],
  MT: [2, 2],
  ND: [2, 3],
  MN: [2, 4],
  IL: [2, 5],
  WI: [2, 6],
  MI: [2, 7],
  NY: [2, 8],
  RI: [2, 9],
  MA: [2, 10],
  OR: [3, 0],
  NV: [3, 1],
  WY: [3, 2],
  SD: [3, 3],
  IA: [3, 4],
  IN: [3, 5],
  OH: [3, 6],
  PA: [3, 7],
  NJ: [3, 8],
  CT: [3, 9],
  CA: [4, 0],
  UT: [4, 1],
  CO: [4, 2],
  NE: [4, 3],
  MO: [4, 4],
  KY: [4, 5],
  WV: [4, 6],
  VA: [4, 7],
  MD: [4, 8],
  DE: [4, 9],
  AZ: [5, 1],
  NM: [5, 2],
  KS: [5, 3],
  AR: [5, 4],
  TN: [5, 5],
  NC: [5, 6],
  SC: [5, 7],
  DC: [5, 8],
  OK: [6, 3],
  LA: [6, 4],
  MS: [6, 5],
  AL: [6, 6],
  GA: [6, 7],
  HI: [7, 0],
  TX: [7, 3],
  FL: [7, 8],
};

export function medicineOf(page, s) {
  if (!page.chain) return null;
  const all = page.chain.medicines;
  return all.find((m) => m.key === s.product) || all.find((m) => m.key === page.chain.default) || all[0];
}
export const listOf = (page, m) => (m && m.list ? page.chain.lists[m.list] : null);
export const stepOf = (m, id) => m.steps.find((x) => x.id === id) || null;
export const picked = (s) => (s.at && s.at.kind === "step" ? s.at.id : "");

/** The medicines a reader can pick: the ones made of cells, genes or a radioactive part first,
 * because their way to a patient is the longest, then the rest by sales. */
export function groups(page) {
  const all = page.chain ? page.chain.medicines : [],
    special = all.filter((m) => ["cell", "gene", "radio"].includes(m.kind)),
    rest = all.filter((m) => !special.includes(m));
  const sold = rest.filter((m) => m.sold),
    not = rest.filter((m) => !m.sold);
  return [
    [special.length === all.length ? "" : "Cell, gene and radioactive", special],
    [special.length || not.length ? "Other medicines on sale" : "", sold],
    [sold.length || special.length ? "Not on sale yet" : "", not],
  ].filter(([, of]) => of.length);
}

// ---- Centres

const held = new WeakMap();
/** The centres on the medicine's own list as objects, or the accredited programmes where the
 * company's list could not be read. ``i`` stays each one's name on the map. */
export function centres(page, m) {
  if (!m) return [];
  const key = m.list || (m.programmes ? "programmes" : ""),
    rows = m.list ? page.chain.lists[m.list].places : (m.programmes && page.chain.programmes) || [];
  let kept = held.get(page);
  if (!kept) held.set(page, (kept = new Map()));
  if (!kept.has(key)) {
    kept.set(
      key,
      rows.map((r, i) =>
        m.list
          ? {
              i,
              name: r[0],
              city: r[1],
              state: r[2],
              lat: r[3],
              lon: r[4],
              kind: r[5],
              gives: GIVES.has(r[5]),
              others: r[6],
              stays: r[7],
              fact: r[8],
              address: r[9],
              rough: r[10],
            }
          : {
              i,
              name: r[0],
              city: r[1],
              state: r[2],
              lat: r[3],
              lon: r[4],
              kind: "fact",
              gives: true,
              others: [],
              stays: null,
              fact: true,
              address: "",
              rough: true,
            },
      ),
    );
  }
  return kept.get(key);
}
/** How many can give it in each state, most first. */
export function byState(all) {
  const n = new Map();
  for (const c of all) if (c.gives) n.set(c.state, (n.get(c.state) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
}
/** The states among some codes, and whether Washington DC is one of them, which is no state. */
export function spread(codes) {
  const states = codes.filter((c) => c !== "DC" && c !== "PR").length;
  return `${states} state${states === 1 ? "" : "s"}${codes.includes("DC") ? " and DC" : ""}${codes.includes("PR") ? ", and Puerto Rico" : ""}`;
}
/** Those that can give the most of the listed therapies first. */
export const ranked = (all) =>
  all.slice().sort((a, b) => b.gives - a.gives || b.others.length - a.others.length || (a.name < b.name ? -1 : 1));

// ---- Places

/** Every place the medicine goes through, with the numbers of its steps there. */
export function places(m) {
  const out = new Map();
  for (const x of m.steps) {
    for (const q of x.places) {
      const had = out.get(q.site) || {ns: [], steps: [], live: false, only: false, short: []};
      had.ns.push(x.n);
      had.steps.push(x.id);
      had.short.push(x.short);
      had.live = had.live || q.stage === "commercial";
      had.only = had.only || q.sole === "only" || q.sole === "own_only";
      out.set(q.site, had);
    }
  }
  return out;
}
/** Step numbers in the few characters a mark has: 3, 3 4 or 1-4. */
export function digits(ns) {
  const all = [...new Set(ns)].sort((a, b) => a - b),
    run = all.length > 2 && all[all.length - 1] - all[0] === all.length - 1;
  return run ? `${all[0]}-${all[all.length - 1]}` : all.join(all.length > 3 ? "" : " ");
}
const wide = (text) => 8.5 + 2.3 * Math.max(0, text.length - 1);
export function marks(page, s) {
  const m = medicineOf(page, s);
  if (!m) return [];
  const step = picked(s),
    centre = AT_CENTRE.has(step) || step === "ship";
  return [...places(m)]
    .map(([id, at]) => {
      const site = core.siteOf(page, id),
        bad = core.serious(page, site),
        here = !step || at.steps.includes(step),
        ns = step && here ? [stepOf(m, step).n] : at.ns,
        text = digits(ns);
      return {
        site,
        mark: {
          shape: "circle",
          tone: bad ? "down" : "up",
          fill: at.live ? "solid" : "none",
          glyph: "",
          badges: [],
          ns,
          says: new Map(at.ns.map((n, i) => [n, at.short[i]])),
          digits: text,
          r: wide(text),
          ring: at.only,
          rough: site.precision === "city",
          dim: !here && !centre,
          faint: centre && !here,
          title: core.town(site),
          figure: [...new Set(step && here ? [stepOf(m, step).short] : at.short)].slice(0, 3).join(", "),
          worded: true,
          rank: (at.live ? 2 : 1) + 0.1 * at.ns.length + (site.group === "own" ? 0.05 : 0),
        },
      };
    })
    .sort((a, b) => a.mark.dim - b.mark.dim || b.mark.rank - a.mark.rank || (a.site.name < b.site.name ? -1 : 1));
}
/** A mark that stands for several places carries the numbers of all of them. */
export function merged(set) {
  if (set.members.length < 2) return set;
  const ns = set.members.flatMap((x) => x.mark.ns),
    text = digits(ns),
    says = new Map(set.members.flatMap((x) => [...x.mark.says])),
    words = [...new Set([...new Set(ns)].sort((a, b) => a - b).map((n) => says.get(n)))];
  return {
    ...set,
    lead: {
      site: set.lead.site,
      mark: {
        ...set.lead.mark,
        ns,
        digits: text,
        r: wide(text),
        figure: words.slice(0, 3).join(", "),
        fill: set.members.some((x) => x.mark.fill === "solid") ? "solid" : "none",
        tone: set.members.some((x) => x.mark.tone === "down") ? "down" : set.lead.mark.tone,
        ring: set.members.some((x) => x.mark.ring),
      },
    },
  };
}

// ---- Which way the globe is turned

/** The middle of the smallest round view that holds every place, found by walking a little less
 * each time towards whichever is furthest off. */
function hold(spots) {
  let at = core.middle(spots);
  for (let i = 2; i < 220; i += 1) {
    const far = spots.reduce((a, b) => (core.angle(at, b) > core.angle(at, a) ? b : a));
    at = core.middle(
      [
        {...at, w: i - 1},
        {lon: far.lon, lat: far.lat, w: 1},
      ],
      (q) => q.w,
    );
  }
  return at;
}
const widest = (at, spots) => Math.max(...spots.map((q) => core.angle(at, q)));
/** Turned so that all of some places are in sight, as close as that allows, or towards the most
 * of them where they lie all round the globe. */
function towards(spots, most) {
  if (!spots.length) return null;
  let at = hold(spots);
  if (widest(at, spots) > 74 * RAD) at = core.middle(spots);
  at = {lon: at.lon, lat: Math.max(-30, Math.min(45, at.lat))};
  const out = Math.min(80 * RAD, widest(at, spots) + 0.05);
  return {...at, k: Math.max(1, Math.min(most, 0.9 / Math.sin(out)))};
}
const turned = new WeakMap();
/** One object for a page, a medicine and a step, because the globe turns by itself only when it
 * is given another. A step with no place of its own is read on the view the whole chain has. */
function facing(page, m, step) {
  if (!turned.has(page)) turned.set(page, new Map());
  const kept = turned.get(page),
    all = centres(page, m).filter((c) => c.lat !== null && !FAR_STATES.has(c.state)),
    x = step && stepOf(m, step);
  const own = x ? x.places : [],
    at =
      AT_CENTRE.has(step) && all.length
        ? "centres"
        : step === "ship" && all.length
          ? "centres"
          : own.length
            ? step
            : "";
  const key = `${m.key} ${at}`;
  if (!kept.has(key)) {
    const spots = [...places(m).keys()].map((id) => core.siteOf(page, id));
    kept.set(
      key,
      at === "centres"
        ? towards([...all, ...(m.hub ? [core.siteOf(page, m.hub)] : [])], 2.3)
        : at
          ? towards(
              own.map((q) => core.siteOf(page, q.site)),
              2.3,
            )
          : towards([...spots, ...all], 2.3),
    );
  }
  return kept.get(key);
}

/** What the map draws for the medicine besides its places: a dot a centre, a line where one step
 * follows another, and which way things move when a step that sends something is read. */
export function drawn(page, s) {
  const m = medicineOf(page, s),
    out = {dots: [], arcs: [], flow: null, facing: null};
  if (!m) return out;
  const step = picked(s),
    at = s.at || {},
    all = centres(page, m);
  const lit = (c) =>
    at.kind === "state"
      ? c.state === at.code
      : step === "collect"
        ? c.kind !== "surgery" && c.kind !== "training"
        : step === "give" || step === "ship"
          ? c.gives
          : !step || AT_CENTRE.has(step);
  out.dots = all
    .filter((c) => c.lat !== null)
    .map((c) => ({
      id: `c${c.i}`,
      clinic: c,
      name: c.name,
      country: "US",
      lat: c.lat,
      lon: c.lon,
      n: 1,
      trials: 0,
      lit: lit(c),
      hollow: !c.gives,
      on: at.kind === "clinic" && at.i === c.i,
    }))
    .sort((a, b) => a.on - b.on || a.lit - b.lit || b.hollow - a.hollow);
  const place = (id) => {
    const x = core.siteOf(page, id);
    return [x.lon, x.lat];
  };
  for (const [a, b, to] of m.lines) if (!step || to === step) out.arcs.push({at: [place(a), place(b)], strong: true});
  const hub = m.hub && all.length ? place(m.hub) : null;
  if (hub && (!step || MOVES[step]))
    for (const d of out.dots) if (d.lit && d.clinic.gives) out.arcs.push({at: [hub, [d.lon, d.lat]], strong: false});
  if (hub && MOVES[step]) out.flow = {way: MOVES[step], arcs: out.arcs.filter((x) => !x.strong)};
  else if (step && out.arcs.length) out.flow = {way: 1, arcs: out.arcs};
  out.facing = facing(page, m, step);
  return out;
}
/** Where to turn the map for what has just been picked: a state's centres, or one of them. */
export function frame(page, s, from) {
  const at = s.at || {},
    m = medicineOf(page, s),
    all = centres(page, m).filter((c) => c.lat !== null);
  if (at.kind === "clinic") {
    const c = all.find((x) => x.i === at.i);
    return c ? {lon: c.lon, lat: c.lat, k: Math.max(5, from.k)} : null;
  }
  if (at.kind !== "state") return null;
  const here = all.filter((c) => c.state === at.code);
  if (!here.length) return null;
  const mid = core.middle(here),
    far = Math.max(0.02, ...here.map((c) => core.angle(mid, c)));
  return {...mid, k: Math.max(4, Math.min(11, 0.55 / far))};
}

// ---- Words

/** Where a place is named, which says whose record it is and not where its output goes. */
export function records(q) {
  const of = (q.market || []).map((k) => RECORD[k] || k);
  return of.length ? `${core.list(of)} record${of.length === 1 ? "" : "s"}` : "";
}
/** A centre's kind on this medicine's list, in words. */
export function kindOf(c, name) {
  return (
    {
      gives: `can give ${name}`,
      named: `can give ${name}`,
      trained: `trained to give ${name}`,
      network: `can give ${name}, by an insurer's network`,
    }[c.kind] || KIND[c.kind]
  );
}
/** Every place with its steps, for the table. */
export function rows(page, m) {
  return m.steps.flatMap((x) => x.places.map((q) => ({step: x, place: q, site: core.siteOf(page, q.site)})));
}
