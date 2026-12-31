// Tests for frontend/components/footprint/core.js, the rules of the Footprint tab.
// Run: node --test "*.test.js" from this folder. pytest runs them too (test_footprint_ui.py).
import test from "node:test";
import assert from "node:assert/strict";

import * as core from "../../components/footprint/core.js";
import {page} from "./page.js";

const P = page();
const at = (more = {}) => ({...core.start(), ...more});
const ids = (items) => items.map((i) => i.site.id);
const mark = (id, more) => core.markOf(P, core.siteOf(P, id), at(more), core.largest(P));

// --- words ---------------------------------------------------------------------------------

test("a date says as much as its source does", () => {
  assert.equal(core.dateText("2026-12-24"), "24 Dec 2026");
  assert.equal(core.dateText("2027-03"), "Mar 2027");
  assert.equal(core.dateText("2028"), "2028");
  assert.equal(core.dateText(null), "");
  assert.equal(core.brief("Fourth quarter of 2027"), "Q4 2027");
  assert.equal(core.brief("First half of 2028"), "H1 2028");
  assert.equal(core.brief("By the end of 2029"), "By the end of 2029");
});

test("money keeps its currency and never fills a gap", () => {
  assert.equal(core.money(9.722e9, "USD"), "$9.72bn");
  assert.equal(core.money(999.6e6, "USD"), "$1.00bn");
  assert.equal(core.money(999.4e6, "USD"), "$999m");
  assert.equal(core.money(389.13e6, "GBP"), "\u00a3389m");
  assert.equal(core.money(4e9, "SEK"), "SEK 4.00bn");
  for (const none of [null, undefined, NaN]) assert.equal(core.money(none, "USD"), core.MISSING);
  assert.equal(core.money(0, "USD"), "$0m");
  assert.equal(core.percent(0.004), "under 1%");
  assert.deepEqual([core.tight(0.004), core.tight(0.42), core.tight(null)], ["<1%", "42%", core.MISSING]);
  assert.equal(core.percent(0), "0%");
  assert.equal(core.percent(null), core.MISSING);
});

test("a list of sites reads as one, whatever commas their names hold", () => {
  assert.equal(core.list(["a", "b", "c"]), "a, b and c");
  assert.equal(core.called(core.siteOf(P, "river")), "Makewell (Rivermouth)");
  assert.equal(core.called(core.siteOf(P, "north")), "Northtown");
  assert.equal(core.town({group: "own", name: "Shanbally", place: "Ringaskiddy, Ireland"}), "Shanbally");
  assert.equal(core.town({group: "contract", name: "Lonza, Visp", place: "Visp, Switzerland"}), "Visp");
  assert.equal(core.town({group: "own", name: "Lilly, Lehigh Valley", operator: "Eli Lilly", place: "Fogelsville, Pennsylvania"}), "Lehigh Valley");
  assert.equal(core.town({group: "own", name: "Albemarle County, Virginia", operator: "AstraZeneca", place: "Charlottesville, Virginia"}), "Albemarle County");
});

// --- what the reader has chosen ------------------------------------------------------------

test("a country is named in a sentence as it is said", () => {
  assert.deepEqual(["United States", "Netherlands", "Dominican Republic", "Ireland"].map(core.inWords), ["the US", "the Netherlands", "the Dominican Republic", "Ireland"]);
});

test("only filters that some site answers are offered, with how many do", () => {
  const got = core.options(P);
  assert.deepEqual(got.types.map((t) => [t.id, t.n]), [["own", 3], ["contract", 2], ["rnd", 1], ["distribution", 1]]);
  assert.deepEqual(got.statuses.map((t) => [t.id, t.n]), [["open", 5], ["building", 1], ["gone", 1]]);
  assert.deepEqual(got.steps.map((t) => t.id), ["api", "biologic", "vector", "fill", "release"]);
  assert.equal(got.sure, 5);
  // An office is no part of what rests on a plant, so that view offers no filter for one.
  assert.deepEqual(core.options(P, "plants").types.map((t) => t.id), ["own", "contract"]);
});

test("filters narrow together, and a plant that does not stand has no inspection or tariff", () => {
  const seen = (more) => core.shown(P, at(more)).map((x) => x.id);
  assert.deepEqual(seen(), ["north", "river", "river2", "next", "shut"]);
  for (const view of ["fda", "supply"]) assert.deepEqual(seen({view}), ["north", "river", "river2"]);
  assert.deepEqual(seen({view: "capacity"}), ["north", "dock", "river", "river2", "lab", "next", "shut"]);
  assert.deepEqual(seen({types: ["contract"], sure: true}), ["river"]);
  assert.deepEqual(seen({steps: ["fill"]}), ["north", "river2"]);
  assert.deepEqual(seen({statuses: ["building"]}), ["next"]);
  // Another company's medicine at a shared plant is not a step this company has there.
  assert.ok(!seen({steps: ["fill"]}).includes("river"));
});

// --- marks ---------------------------------------------------------------------------------

test("plants are drawn at the share of sales made there, and only a source makes one the only plant", () => {
  const north = mark("north"), river = mark("river"), river2 = mark("river2"), lab = mark("lab"), next = mark("next");
  assert.deepEqual([north.shape, north.fill, north.tone, north.figure, north.ring], ["circle", "solid", "up", "63%", true]);
  assert.equal(north.r, core.LARGE_R);
  assert.deepEqual([river.shape, river.fill, river.figure, river.ring], ["diamond", "solid", "13%", false]);
  // Area follows sales: a fifth of the sales is the square root of a fifth of the way up.
  assert.ok(Math.abs(river.r - (core.SMALL_R + (core.LARGE_R - core.SMALL_R) * Math.sqrt(0.2))) < 1e-9);
  // Allowed is not made: the plant is an outline and no sales are counted at it.
  assert.deepEqual([river2.fill, river2.tone, river2.figure, river2.rough], ["none", "up", "", true]);
  assert.deepEqual([lab.shape, lab.fill, lab.tone], ["triangle", "none", "muted"]);
  assert.deepEqual([next.fill, next.tone], ["none", "up"]);
  // With no total to be a share of, the sales themselves are said.
  const untold = page();
  for (const x of untold.sites) x.revenue.share = null;
  assert.deepEqual(["north", "river"].map((id) => core.markOf(untold, core.siteOf(untold, id), at(), core.largest(untold)).figure), ["$2.50bn", "$500m"]);
});

test("a name that ends in s takes its apostrophe alone, as the opening sentence writes it", () => {
  assert.equal(core.whose("BioMarin"), "BioMarin's");
  assert.equal(core.whose("United Therapeutics"), "United Therapeutics'");
});

test("a company's only plant is not called the only one anywhere", () => {
  const north = core.siteOf(P, "north"), says = (sole) => core.alone(P, {...north, links: north.links.map((l) => (l.sole ? {...l, sole} : l))});
  assert.equal(says("only"), "Only plant");
  assert.equal(says("own_only"), "Testco's only plant");
  assert.equal(core.alone(P, core.siteOf(P, "river")), "");
});

test("a medicine lights its own plants, each with the step done there", () => {
  const [north, river, river2, lab] = ["north", "river", "river2", "lab"].map((id) => mark(id, {product: "2"}));
  assert.deepEqual([north, river].map((m) => [m.figure, m.fill, m.r, m.dim]), [["Ingredient", "solid", 10, false], ["Ingredient", "solid", 10, false]]);
  assert.deepEqual([river2.figure, river2.fill, river2.r], ["Finished dose", "none", 6]);      // allowed, not in use for it
  assert.deepEqual([river.tone, north.tone, lab.dim], ["down", "up", true]);                  // the plant in trouble says so here too
  assert.deepEqual([mark("north", {product: "1"}).figure, mark("north", {product: "1"}).ring], ["Ingredient, Finished dose", true]);
  assert.deepEqual(core.marks(P, at({product: "2"})).filter((i) => !i.mark.dim).map((i) => i.site.id), ["north", "river", "river2"]);
  assert.equal(core.sizeOf(core.siteOf(P, "dock"), core.productOf(P, "1")), 0);        // released there, not made there
});

test("a plant that makes one of several ingredients is labelled with it, and shares a step only with its like", () => {
  const p = page(), makes = (id, names) => {
    Object.assign(p.products[1].sites.find((x) => x.site === id), {jobs: names.map((n) => `api:${n}`)});
    Object.assign(core.siteOf(p, id).links.find((l) => l.product === "Betazol"), {part: {names, of: 3}});
  };
  const figure = (id) => core.marks(p, at({product: "2"})).find((i) => i.site.id === id).mark.figure;
  const others = (id) => core.made(p, core.siteOf(p, id)).find((m) => m.name === "Betazol").others.map((x) => x.id);
  makes("north", ["emtricitabine"]);
  makes("river", ["bictegravir", "tenofovir alafenamide"]);
  assert.deepEqual([figure("north"), figure("river")], ["Emtricitabine", "2 of 3 ingredients"], "a long pair is counted");
  assert.deepEqual(others("north"), [], "a plant for another ingredient is no second");
  makes("river", ["emtricitabine", "bictegravir"]);
  assert.deepEqual(others("north"), ["river"]);
  assert.deepEqual([core.inShort({step: "api", part: null}), core.inShort({step: "api", part: {names: [], of: 2}})], ["Ingredient", "Ingredient"]);
});

test("the plant in most trouble leads the regulatory view", () => {
  const items = core.marks(P, at({view: "fda"}));
  assert.equal(items[0].site.id, "river");
  assert.deepEqual([items[0].mark.tone, items[0].mark.glyph, items[0].mark.badges, items[0].mark.figure],
    ["down", "bang", ["warning_letter", "decision"], "20 Jan 2026"]);
  assert.deepEqual(mark("river2", {view: "fda"}).fill, "none");          // none listed is an outline, never a tick
  assert.equal(mark("river2", {view: "fda"}).glyph, "query");
});

test("a project's stage is its fill, and what is still to come leads", () => {
  assert.deepEqual([mark("next", {view: "capacity"}).fill, mark("next", {view: "capacity"}).figure], ["half", "$300m, 2028"]);
  assert.deepEqual([mark("shut", {view: "capacity"}).fill, mark("shut", {view: "capacity"}).tone], ["cross", "muted"]);
  assert.equal(mark("north", {view: "capacity"}).dim, true);
  assert.equal(core.marks(P, at({view: "capacity"}))[0].site.id, "next");
  assert.equal(core.mainProject({projects: [{ahead: false, amount: 9}, {ahead: true, amount: 1}, {ahead: true, amount: 5}]}).amount, 5);
  assert.equal(core.mainProject({projects: [{ahead: false, amount: 9}, {leaving: true, amount: null}]}).leaving, true);   // a plant being sold leads one opened long ago
});

test("another company's project at a shared plant is grey, says whose it is and never hides the company's own", () => {
  const theirs = {id: "p3", name: "Fill line", status: "construction", status_text: "Being built", whose: "Otherco", amount: 3e9, currency: "USD", due: "2029", due_text: "2029", ahead: true};
  const p = page(), river = p.sites.find((x) => x.id === "river");
  river.projects = [theirs];
  const s = {...core.start(p), view: "capacity"}, items = core.marks(p, s), it = items.find((i) => i.site.id === "river").mark;
  assert.deepEqual([it.figure, it.tone, it.fill, it.worded], ["Otherco's", "muted", "half", true]);
  assert.equal(items.filter((i) => !i.mark.dim).pop().site.id, "river");
  assert.equal(core.spoken({lead: {site: river, mark: it}, members: [1]}, "capacity"), "Makewell, Rivermouth, Rivermouth, Ohio, Otherco's project, being built");
  assert.equal(core.row(p, river).project.whose, "Otherco");
  const own = {...theirs, id: "p4", whose: "", ahead: false, amount: null};
  assert.equal(core.mainProject({projects: [theirs, own]}).id, "p4");
});

test("the company's own plant leads one that weighs the same", () => {
  const twin = page();
  twin.sites = [{...core.siteOf(twin, "river"), id: "a", name: "A", fda: P.sites[4].fda}, {...core.siteOf(twin, "north"), id: "z", name: "Z", revenue: core.siteOf(twin, "river").revenue}];
  assert.deepEqual(ids(core.marks(twin, at())), ["z", "a"]);
});

test("sites too close to draw apart share a mark, but never across a tariff", () => {
  const flat = (a, b) => 100 * Math.hypot(a.lat - b.lat, a.lon - b.lon);
  const sets = core.groups(core.marks(P, at()), flat, "plants", P);
  assert.deepEqual(sets.map((g) => ids(g.members)).find((g) => g.includes("river")), ["river", "river2"]);
  const near = () => 0;                                  // everything on one spot
  const supply = core.groups(core.marks(P, at({view: "supply"})), near, "supply", P);
  assert.deepEqual(supply.map((g) => ids(g.members).sort()).sort(), [["north"], ["river", "river2"]]);
  assert.deepEqual(core.groups(core.marks(P, at({product: "1"})), near, "plants", P).map((g) => ids(g.members)), [["north"]]);   // dimmed ones are left out
});

test("a place is never split between two marks", () => {
  // Along a line, in pixels: the large plant in Rivermouth goes into Northtown's mark, and the
  // small one beside it, too far from Northtown to go there on its own, follows it.
  const where = {north: 0, river: 26, river2: 32}, line = (a, b) => Math.abs(where[a.id] - where[b.id]);
  const items = core.marks(P, at()).filter((i) => i.site.id in where);
  const small = items.find((i) => i.site.id === "river2");
  assert.ok(line({id: "north"}, {id: "river2"}) > core.reach(items[0].mark) + core.reach(small.mark) + 3);
  assert.deepEqual(core.groups(items, line, "plants", P).map((g) => ids(g.members)), [["north", "river", "river2"]]);
  assert.deepEqual(core.groups(items, (a, b) => 9 * line(a, b), "plants", P).map((g) => ids(g.members)), [["north"], ["river"], ["river2"]]);
});

test("the globe opens with the heaviest plant in sight and counts what it hides", () => {
  const items = core.marks(P, at()), open = core.opening(items), RAD = Math.PI / 180;
  assert.ok(core.angle(open, core.siteOf(P, "north")) <= 50 * RAD);
  assert.ok(Math.abs(open.lat) <= 34 && open.k >= 1);
  assert.deepEqual(core.opening([]), {lon: -30, lat: 25, k: 1});
  const away = core.hidden(items, (x) => x.country === "US");
  assert.deepEqual(away.map((c) => [c.name, c.n]), [["Ireland", 2]]);
  const all = core.hidden(core.marks(P, at({view: "capacity"})), (x) => x.country === "US");
  assert.deepEqual(all, []);                              // a plant with no project is drawn faintly there, and is not missed
});

test("a view whose heaviest places are all behind the globe is lost, and one in sight is enough", () => {
  const items = ["a", "b", "c", "d", "e"].map((id, i) => ({site: {id}, mark: {dim: i === 0}}));
  const sees = (...ids) => (site) => ids.includes(site.id);
  assert.equal(core.lost(items, sees("d")), false);
  assert.equal(core.lost(items, sees("a", "e")), true);       // one is not part of the view, one is a small place
  assert.equal(core.lost([], sees()), false);                 // nothing to turn to
  assert.equal(core.lost(items.slice(0, 1), sees()), false);
  assert.equal(core.lost(items, sees("d"), 1), true);        // shares of sales: the largest must be seen
  assert.equal(core.lost(items, sees("b"), 1), false);
});

// --- labels --------------------------------------------------------------------------------

const BOX = {x: 0, y: 0, w: 400, h: 300};
const over = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
/** Where a label was put, as a box. */
const boxOf = (p, {side, short, far}) => core.spotOf(p, side, short ? p.short : p.w, short ? 16 : p.h, far);

test("no label covers a mark, another label or what lies over the map", () => {
  const points = [];
  for (let i = 0; i < 24; i += 1) points.push({id: `p${i}`, x: 40 + (i % 6) * 62, y: 40 + Math.floor(i / 6) * 70, r: 6 + (i % 3) * 5, w: 58 + (i % 5) * 9, h: 30, short: 18});
  const covers = [{x: 0, y: 200, w: 120, h: 100}];
  const got = core.placeLabels(points, BOX, null, covers);
  assert.ok(got.size > 5, `${got.size} placed`);
  const boxes = [...got].map(([id, side]) => [id, boxOf(points.find((p) => p.id === id), side)]);
  for (const [id, a] of boxes) {
    assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.w <= BOX.w && a.y + a.h <= BOX.h, `${id} leaves the box`);
    assert.ok(!covers.some((c) => over(a, c)), `${id} is under the key`);
    for (const p of points) if (p.id !== id) assert.ok(!over(a, {x: p.x - p.r, y: p.y - p.r, w: 2 * p.r, h: 2 * p.r}), `${id} covers ${p.id}`);
    for (const [other, b] of boxes) assert.ok(other === id || !over(a, b), `${id} covers ${other}'s label`);
  }
});

test("a label that fits nowhere falls back to its count, and one that fits keeps its side", () => {
  const tight = [{id: "a", x: 30, y: 30, r: 8, w: 300, h: 30, short: 16}];
  assert.deepEqual(core.placeLabels(tight, {x: 0, y: 0, w: 80, h: 80}, null).get("a").short, true);
  const free = [{id: "a", x: 200, y: 150, r: 8, w: 60, h: 30, short: 0}];
  assert.equal(core.placeLabels(free, BOX, null).get("a").side, "right");
  assert.equal(core.placeLabels(free, BOX, new Map([["a", {side: "below left"}]])).get("a").side, "below left");
  // The site being read has square corners about it, and a label off its corner clears them.
  const corner = (boxed) => core.spotOf({...free[0], r: 24, boxed}, "below right", 60, 30).x - 200;
  assert.ok(corner(true) >= 24 && corner(false) < 24);
});

test("a country with plants on its middle keeps its name, further out and away from its neighbours", () => {
  const country = (id, x, y) => ({id, x, y, r: 0, w: 50, h: 30, short: 0, over: true});
  const plant = (id, x, y) => ({id, x, y, r: 10, w: 0, h: 16, short: 0});
  const crowd = [country("west", 180, 150), country("east", 220, 150), plant("a", 176, 146), plant("b", 224, 154), plant("c", 200, 150)];
  const got = core.placeLabels(crowd, BOX, null), [west, east] = ["west", "east"].map((id) => got.get(id));
  assert.ok(west.far && core.sideOf(west.side)[1] < 0, "the western one goes west");
  assert.ok(east.far && core.sideOf(east.side)[1] > 0, "the eastern one goes east");
  // Alone, a country has its name across its middle.
  assert.deepEqual(core.placeLabels([crowd[0]], BOX, null).get("west"), {side: "over", short: false, far: 0});
});

test("a warning letter's mark covers no plant beside it", () => {
  const at = (id, x, y, badges = []) => ({id, x, y, r: 12, mark: {r: 10, badges}});
  const boxes = (p, corner) => core.badgeSpots(p.mark, corner).map(([x, y]) => ({x: p.x + x - 8, y: p.y + y - 8, w: 16, h: 16}));
  assert.deepEqual(core.badgeCorners([at("a", 100, 100, ["warning"]), at("b", 200, 100)]).get("a"), [1, -1]);
  const near = [at("a", 100, 100, ["warning", "decision"]), at("b", 122, 82), at("c", 78, 82, ["decision"])];
  const got = core.badgeCorners(near), a = boxes(near[0], got.get("a")), c = boxes(near[2], got.get("c"));
  assert.deepEqual([...got.keys()], ["a", "c"]);
  for (const box of a.concat(c)) for (const p of near) {
    if ((a.includes(box) ? "a" : "c") !== p.id) assert.ok(!over(box, {x: p.x - p.r, y: p.y - p.r, w: 2 * p.r, h: 2 * p.r}), `over ${p.id}`);
  }
  assert.ok(!a.some((x) => c.some((y) => over(x, y))), "the letters of two marks stand clear of each other");
  // And no name is laid over them.
  const [one] = [{...at("a", 100, 100, ["warning"]), badges: core.badgeSpots({r: 10, badges: ["warning"]}), w: 60, h: 16, short: 0}];
  const name = boxOf(one, core.placeLabels([one, {id: "x", x: 124, y: 100, r: 6, w: 0, h: 16}, {id: "y", x: 76, y: 100, r: 6, w: 0, h: 16}], BOX, null).get("a"));
  assert.ok(!over(name, boxes(one)[0]));
});

test("one of the heaviest plants stands its name off on a line before going without", () => {
  // Eight marks round the middle one, with gaps between them for a line and none for its name.
  const ring = Array.from({length: 8}, (_, i) => (i + 0.5) * Math.PI / 4).map((a) => [36 * Math.cos(a), 36 * Math.sin(a)]);
  const points = [{id: "mid", x: 200, y: 150, r: 16, w: 80, h: 30, short: 0}, ...ring.map(([x, y], i) => ({id: `n${i}`, x: 200 + x, y: 150 + y, r: 4, w: 0, h: 16, short: 0}))];
  const got = core.placeLabels(points, BOX, null).get("mid");
  assert.ok(got.far > 0, "it stands off");
  const line = core.tie(points[0], boxOf(points[0], got));
  assert.ok(Math.abs(Math.hypot(line.x1 - 200, line.y1 - 150) - 17) < 1e-9, "the line starts at the mark's edge");
  for (const n of points.slice(1)) for (let i = 0; i <= 20; i += 1) {
    const x = line.x1 + (line.x2 - line.x1) * i / 20, y = line.y1 + (line.y2 - line.y1) * i / 20;
    assert.ok(Math.hypot(x - n.x, y - n.y) > n.r - 1, `the line crosses ${n.id}`);
  }
  // A lighter one in the same place goes without.
  const light = [...Array(4).keys()].map((i) => ({id: `h${i}`, x: 40 + 90 * i, y: 280, r: 6, w: 20, h: 16, short: 0}));
  assert.equal(core.placeLabels([...light, ...points], BOX, null).has("mid"), false);
});

test("in the tariff view a label gives the country's rate once, then the town", () => {
  const seen = new Set(), set = (id) => ({lead: {site: core.siteOf(P, id), mark: mark(id, {view: "supply"})}, members: [1]});
  assert.deepEqual(core.labelFor(set("river"), "supply", P, seen), {title: "Ireland", figure: "15%"});
  assert.deepEqual(core.labelFor(set("river2"), "supply", P, seen), {title: "Rivermouth", figure: ""});
  assert.deepEqual(core.labelFor(set("north"), "plants", P, seen).figure, "");       // its mark was made for the tariff view
});

test("a mark says itself in words", () => {
  const items = core.marks(P, at({view: "fda"}));
  assert.equal(core.spoken({lead: items[0], members: [1, 2]}, "fda"),
    "Makewell, Rivermouth, Rivermouth, Ohio, FDA: serious findings, warning letter, decision ahead, and 1 more site close by");
});

// --- countries, table and panel ------------------------------------------------------------

test("a country is shaded by its rate, or marked where only the country is known", () => {
  assert.deepEqual([0, 10, 25, 100].map(core.rateTone), ["up", "flag", "flag", "down"]);
  const plants = core.countries(P, at(), core.marks(P, at()));
  assert.deepEqual(plants.get("076"), {code: "BR", name: "Brazil", stated: true});
  assert.equal(plants.get("372").rate, undefined);
  const s = at({view: "supply"}), supply = core.countries(P, s, core.marks(P, s));
  assert.deepEqual([supply.get("372").rate, supply.get("372").tone, supply.has("076")], [15, "flag", false]);
  const ireland = core.countryOf(P, "IE");
  assert.deepEqual([ireland.sites.map((x) => x.id), ireland.facts.length, ireland.rule.rate], [["river", "river2"], 1, 15]);
});

test("the table sorts either way and always leaves a blank last", () => {
  const order = (by, down) => core.table(P, at(), {by, down}).map((r) => r.id);
  assert.deepEqual(order("sales", true).slice(0, 2), ["north", "river"]);
  assert.deepEqual(order("sales", false).slice(0, 2), ["river", "north"]);
  for (const down of [true, false]) assert.ok(order("rate", down).slice(-2).every((id) => ["next", "shut"].includes(id)));
  assert.deepEqual(core.table(P, at({types: ["contract"]}), null).map((r) => r.id), ["river", "river2"]);
  const r = core.row(P, core.siteOf(P, "river2"));
  assert.deepEqual([r.products, r.sales, r.fda.label], [[], null, "No record"]);      // allowed is not on sale from there
  assert.equal(core.row(P, core.siteOf(P, "next")).fda, null);
});

test("a site's medicines are one line each, and say where else they are made", () => {
  const north = core.made(P, core.siteOf(P, "north"));
  assert.deepEqual(north.map((m) => [m.name, m.steps, m.sole, m.others.map((x) => x.id)]),
    [["Alphamab", ["biologic", "fill"], "only", []], ["Betazol", ["api"], "", ["river"]]]);
  // The plant that is only allowed to make it is not named as another maker.
  assert.ok(!north[1].others.some((x) => x.id === "river2"));
  assert.deepEqual(core.others(core.siteOf(P, "river")), [{owner: "OTHR", owner_name: "Otherco", name: "Deltacin"}]);
  assert.equal(core.typeText({group: "own", kinds: ["manufacturing", "distribution", "rnd"]}), "Own plant, release or distribution, R&D centre");
});

test("what is said of a medicine at two steps is said once", () => {
  const north = core.siteOf(P, "north"), said = {...north, links: north.links.map((l) => ({...l, note: "Flooded in July"}))};
  assert.ok(north.links.filter((l) => l.mine && l.product === "Alphamab").length > 1);
  assert.deepEqual(core.made(P, said).map((m) => m.notes), [["Flooded in July"], ["Flooded in July"]]);
});

test("a figure outside the year's total says whose it is or what year it is", () => {
  const sold = (more) => ({value: 1e8, unit: "USD", year: 2025, basis: "reported", by: "", partner: "", ...more});
  assert.equal(core.apart(P, sold()), "");
  assert.equal(core.apart(P, null), "");
  assert.equal(core.apart(P, sold({by: "Otherco"})), "2025, as reported by Otherco");
  assert.equal(core.apart(P, sold({year: 2022})), "2022, the latest on file");
  assert.equal(core.apart(P, sold({year: 2026, basis: "pace"})), "a year at the pace of 2026");
});

test("the evidence box leaves out a medicine that nothing rated A or B ties to a plant", () => {
  // Only Testco itself says Alphamab is made at Northtown, which two regulators name for Betazol.
  const weak = page(), north = core.siteOf(weak, "north");
  for (const l of north.links) if (l.product === "Alphamab") l.rating = "C";
  north.revenue.firm = {...north.revenue, value: 0.5e9, size: 0.5e9, share: 0.125, only: 0, only_share: 0, only_products: []};
  const drawn = (more) => core.markOf(weak, north, at(more), core.largest(weak));
  const said = ({figure, ring}) => [figure, ring], listed = (more) => core.table(weak, at(more), {by: "sales", down: true}).find((r) => r.id === "north");
  assert.deepEqual([said(drawn()), said(drawn({sure: true}))], [["63%", true], ["13%", false]]);
  assert.deepEqual([drawn({product: "1"}).dim, drawn({product: "1", sure: true}).dim, drawn({product: "2", sure: true}).dim], [false, true, false]);
  assert.deepEqual([listed().products, listed({sure: true}).products], [["Alphamab", "Betazol"], ["Betazol"]]);
  assert.deepEqual([listed().sales, listed({sure: true}).sales], [2.5e9, 0.5e9]);
  // The marks keep their scale, so a plant that shrinks has lost sales and nothing else moved.
  assert.equal(drawn().r, core.LARGE_R);
  assert.ok(drawn({sure: true}).r < core.LARGE_R);
});

test("a plant with no sales on file is said to do its surest use alone", () => {
  const does = (...links) => core.doing({links: links.map(([product, stage, step, more = {}]) =>
    ({product, stage, step, sole: "", mine: true, counted: stage === "commercial" && step !== "release" && step !== "pack", ...more}))});
  assert.deepEqual(does(["Betazol", "clinical", "fill"], ["Alphamab", "clinical", "vector"], ["Alphamab", "clinical", "fill"]),
    {stage: "clinical", made: true, does: "Trial supply of", names: ["Alphamab", "Betazol"], steps: ["fill", "vector"], only: []});
  assert.deepEqual(does(["Alphamab", "clinical", "fill"], ["Betazol", "planned", "cells", {sole: "only"}]),
    {stage: "planned", made: true, does: "Lined up for", names: ["Betazol"], steps: ["cells"], only: ["Betazol"]});
  assert.equal(does(["Alphamab", "commercial", "cells"]).does, "Makes");
  // Signing off a batch, or packing it, is not making it, and a plant a source only names may not be in use.
  const signs = does(["Alphamab", "commercial", "release"], ["Alphamab", "commercial", "pack"]);
  assert.deepEqual([signs.does, signs.made], ["Releases and packs", false]);
  assert.equal(does(["Alphamab", "unstated", "fill"]).does, "Named for");
  assert.equal(does(["Alphamab", "commercial", "cells", {mine: false}], ["Betazol", "ended", "cells"]), null);
});

test("a plant goes by its town where its own name is not one", () => {
  const town = (name, more = {}) => core.town({name, place: "Durham, North Carolina", operator: "Testco Limited", group: "own", ...more});
  assert.equal(town("Testco, ralinepag plant"), "Durham");
  assert.equal(town("Testco, Research Park"), "Research Park");
  assert.equal(town("Hub 40, Durham"), "Durham");
  assert.equal(town("Hub 40, east wing"), "Hub 40");
  assert.equal(town("Testco, Research Park", {group: "contract"}), "Durham");
});

test("the tariff summary keeps who said a plant is used apart", () => {
  const [alpha, beta] = core.supply(P);
  assert.deepEqual([alpha.named.map((x) => [x.town, x.rate]), alpha.eu], [[["Northtown", 0]], []]);
  assert.deepEqual([beta.named.length, beta.eu.map((x) => x.rate), beta.allowed.map((x) => x.town), beta.origin.map((c) => c.name)], [1, [15], ["Rivermouth"], ["Ireland"]]);
  const twin = page();
  twin.products[1].us_named = ["river", "river2"];
  assert.deepEqual(core.supply(twin)[1].named.map((x) => [x.town, x.ids.length]), [["Rivermouth", 2]]);
  Object.assign(twin.products[1], {us_named: [], eu_only: [], asia_only: ["river"], allowed: [], origin: []});
  const [, far] = core.supply(twin);
  assert.deepEqual([far.named, far.eu, far.asia.map((x) => [x.town, x.rate])], [[], [], [["Rivermouth", 15]]]);
});

test("a dose made at many plants alike is lit at each and sized at none", () => {
  const many = page(), dose = {sole: core.SPREAD, counted: true}, places = ["river", "river2", "next"];
  for (const id of places) {
    const x = core.siteOf(many, id);
    Object.assign(x, {country: "US", country_name: "United States"});
    x.links = [{...x.links[0], ...dose, asset_id: 7, product: "Scanitol", stage: "commercial", mine: true}];
    x.revenue = {...x.revenue, value: 0, size: 0, spread: [{name: "Scanitol", plants: 3}]};
  }
  const scan = {...many.products[1], key: "7", asset_id: 7, name: "Scanitol", alike: 3, us_named: places, eu_only: [], allowed: [], origin: [],
    sites: places.map((site) => ({site, step: "fill", stage: "commercial", market: ["US"], ...dose}))};
  many.products.push(scan);
  const lit = (more) => core.markOf(many, core.siteOf(many, "river"), at(more), core.largest(many));
  assert.equal(core.sizeOf(core.siteOf(many, "river"), scan), 0);
  assert.deepEqual([lit().fill, lit().tone, lit().r, lit().figure], ["solid", "up", core.SMALL_R, ""]);
  assert.deepEqual([lit({product: "7"}).fill, lit({product: "7"}).dim], ["solid", false]);
  assert.equal(lit({view: "supply"}).fill, "solid");
  const told = core.supply(many).find((p) => p.key === "7");
  assert.deepEqual(told.named.map((x) => [x.town, x.ids.length, x.wide]), [["Across the US", 3, true]]);
});

test("a plant no US source names says whose register does", () => {
  const says = (...markets) => core.onlyFor({markets: new Set(markets)});
  assert.deepEqual([says("US"), says("EU", "US"), says("World", "Asia"), says()], ["", "", "", ""]);
  assert.deepEqual([says("EU"), says("Asia"), says("Asia", "EU")], ["the EU", "Taiwan or Singapore", "the EU, Taiwan or Singapore"]);
  assert.deepEqual([says("China"), says("China", "US")], ["China", ""]);
  assert.deepEqual([says("NZ"), says("NZ", "Asia"), says("NZ", "US")], ["New Zealand", "Taiwan or Singapore, New Zealand", ""]);
});

test("the summary names the page's own three, or the first three a filter leaves", () => {
  assert.deepEqual(core.matters(P, at()).map((x) => x.id), ["north", "river"]);
  assert.deepEqual(core.matters(P, at({types: ["contract"]})).map((x) => x.id), ["river"]);
  assert.deepEqual(core.matters(P, at({statuses: ["building"]})).map((x) => x.id), ["next"]);
  assert.equal(core.filtersOn(at({types: ["own"], sure: true})), 2);
});

test("the key's circles are round figures no larger than the largest mark", () => {
  assert.deepEqual(core.scaleSteps(9.72e9), [5e9, 5e8]);
  assert.deepEqual(core.scaleSteps(389e6), [2e8, 2e7]);
  assert.deepEqual(core.scaleSteps(0), []);
});
