// Tests for frontend/components/footprint/chain.js: a medicine's steps, its places and the centres
// that can give it.
import test from "node:test";
import assert from "node:assert/strict";

import * as chain from "../../components/footprint/chain.js";
import * as core from "../../components/footprint/core.js";
import {page} from "./page.js";

const P = page();
const at = (more = {}) => ({...core.start(P), view: "chain", ...more});
const of = (key) => chain.medicineOf(P, at({product: key}));

test("the medicine asked for is read, or the page's own where nothing is", () => {
  assert.deepEqual([of("3").name, of("").name, of("77").name], ["Gammavec", "Alphamab", "Alphamab"]);
  assert.equal(chain.medicineOf({chain: null}, at()), null);
});

test("cell, gene and radioactive medicines are offered first, then the rest by whether they are on sale", () => {
  const says = (p) => chain.groups(p).map(([name, some]) => [name, some.map((m) => m.name)]);
  assert.deepEqual(says(P), [["Cell, gene and radioactive", ["Gammavec"]], ["Other medicines on sale", ["Alphamab", "Betazol"]]]);
  const kinds = (...k) => ({chain: {medicines: k.map(([kind, sold], i) => ({name: String(i), kind, sold}))}});
  assert.deepEqual(says(kinds(["cell", true], ["gene", false])), [["", ["0", "1"]]], "one group needs no name");
  assert.deepEqual(says(kinds(["plain", true], ["plain", true])), [["", ["0", "1"]]]);
  assert.deepEqual(says(kinds(["plain", true], ["plain", false])), [["Other medicines on sale", ["0"]], ["Not on sale yet", ["1"]]]);
  assert.deepEqual(says({chain: null}), []);
});

test("only a centre that can give the medicine is counted, and DC and Puerto Rico are no states", () => {
  const all = chain.centres(P, of("3"));
  assert.deepEqual(all.map((c) => [c.state, c.kind, c.gives]), [["MA", "gives", true], ["MA", "gives", true], ["DC", "gives", true], ["PR", "collects", false], ["IL", "training", false]]);
  assert.equal(chain.centres(P, of("3")), all, "worked out once, because the map reads it on every turn");
  assert.deepEqual(chain.byState(all), [["MA", 2], ["DC", 1]]);
  assert.deepEqual([["MA"], ["MA", "DC"], ["MA", "NY", "DC", "PR"], ["TX", "PR"]].map(chain.spread),
    ["1 state", "1 state and DC", "2 states and DC, and Puerto Rico", "1 state, and Puerto Rico"]);
  assert.deepEqual(chain.ranked(all).map((c) => c.city), ["Boston", "Washington", "Boston", "Chicago", "San Juan"]);
  assert.deepEqual(chain.centres(P, of("1")), []);
});

test("where the company's list could not be read the accredited programmes stand in, and are said to", () => {
  const p = page(), m = {key: "4", name: "Deltacel", kind: "cell", list: null, programmes: true, steps: [], lines: [], hub: null};
  p.chain = {...p.chain, medicines: [m], programmes: [["Boston General Hospital", "Boston", "MA", 42.36, -71.06]]};
  const [one] = chain.centres(p, m);
  assert.deepEqual([one.kind, one.gives, one.name, chain.KIND[one.kind]], ["fact", true, "Boston General Hospital", "accredited"]);
});

test("every state has a name and a square of its own", () => {
  assert.deepEqual(Object.keys(chain.STATES).filter((k) => !chain.TILES[k]), ["PR"], "Puerto Rico is counted apart");
  assert.equal(new Set(Object.values(chain.TILES).map(String)).size, 51);
});

test("a place keeps the number of every step done there", () => {
  const all = chain.places(of("1"));
  assert.deepEqual([...all].map(([id, x]) => [id, x.ns, x.short, x.live, x.only]), [["north", [1, 2], ["Ingredient", "Dose"], true, true], ["dock", [4], ["Check"], true, false]]);
  assert.equal(chain.places(of("2")).get("river2").live, false, "a plant only allowed to do a step is not doing it");
  assert.deepEqual([[3], [4, 3], [1, 2, 3, 4], [1, 3, 5], [1, 2, 4, 6], [2, 2]].map(chain.digits), ["3", "3 4", "1-4", "1 3 5", "1246", "2"]);
  assert.deepEqual(chain.rows(P, of("2")).map((r) => [r.step.n, r.site.id]), [[1, "north"], [1, "river"], [2, "river2"]]);
});

test("a mark for several places carries all their steps and the worst of what FDA found", () => {
  const marks = chain.marks(P, at({product: "2"})), [north, river] = marks;
  assert.deepEqual([north.site.id, river.site.id, river.mark.tone], ["north", "river", "down"]);
  const {lead} = chain.merged({lead: north, members: marks});
  assert.deepEqual([lead.mark.digits, lead.mark.figure, lead.mark.tone, lead.mark.fill], ["1 2", "Ingredient, Dose", "down", "solid"]);
  const alone = {lead: north, members: [north]};
  assert.equal(chain.merged(alone), alone);
});

test("reading a step lights its places and sends the lines that end there", () => {
  const drawn = (id, product = "1") => chain.drawn(P, at({product, at: id ? {kind: "step", id} : null}));
  assert.deepEqual(chain.marks(P, at({at: {kind: "step", id: "check"}})).map((q) => [q.site.id, q.mark.dim]), [["dock", false], ["north", true]]);
  assert.deepEqual([drawn("").arcs.length, drawn("").flow], [1, null]);
  assert.deepEqual([drawn("check").arcs.length, drawn("check").flow.way], [1, 1]);
  assert.deepEqual([drawn("fill").arcs.length, drawn("fill").flow], [0, null], "one plant does both, so nothing leads there");
  assert.equal(drawn("fill", "2").arcs.length, 2);
});

test("cells and doses go between the plant and every centre that can give the medicine", () => {
  const s = (id) => at({product: "3", at: id && {kind: "step", id}}), {dots} = chain.drawn(P, s(null));
  assert.deepEqual(dots.map((d) => [d.name, d.lit, d.hollow]), [["San Juan Clinic", true, true], ["Boston General Hospital", true, false],
    ["Harbor Children's Hospital", true, false], ["Capital University Hospital", true, false]], "one with no position is not drawn, and is still counted");
  const ship = chain.drawn(P, s("ship"));
  assert.deepEqual([ship.flow.way, ship.arcs.length, ship.arcs.some((x) => x.strong)], [1, 3, false]);
  assert.equal(chain.drawn(P, s("vector")).arcs.length, 0);
  assert.equal(chain.drawn(P, at({product: "3", at: {kind: "state", code: "MA"}})).dots.filter((d) => d.lit).length, 2);
});

test("a state or a centre that is picked is turned to, and closer", () => {
  const from = {lon: 0, lat: 0, k: 1}, go = (q) => chain.frame(P, at({product: "3", at: q}), from);
  const state = go({kind: "state", code: "MA"}), centre = go({kind: "clinic", i: 2});
  assert.ok(Math.abs(state.lon + 71.08) < 0.1 && state.k >= 4 && state.k <= 11);
  assert.deepEqual([centre.lon, centre.lat, centre.k], [-77.05, 38.9, 5]);
  assert.deepEqual([go({kind: "clinic", i: 4}), go({kind: "state", code: "IL"}), go({kind: "step", id: "ship"})], [null, null, null], "one with no position is nowhere to turn to");
});

test("whose record a place is on is said, never that its output goes there", () => {
  assert.deepEqual([["US"], ["US", "EU"], ["Asia"], ["China"], ["NZ"], []].map((market) => chain.records({market})), ["US record", "US and EU records", "Asian record", "China record", "New Zealand record", ""]);
  const says = (kind) => chain.kindOf({kind}, "Gammavec");
  assert.deepEqual(["gives", "network", "collects", "training"].map(says), ["can give Gammavec", "can give Gammavec, by an insurer's network", "collects cells only", "in training"]);
});
