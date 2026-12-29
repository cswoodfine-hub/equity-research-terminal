// Tests for frontend/components/footprint/views.js: what each view offers, keeps and draws.
import test from "node:test";
import assert from "node:assert/strict";

import * as core from "../../components/footprint/core.js";
import {MIDDLES} from "../../components/footprint/middles.js";
import * as views from "../../components/footprint/views.js";
import {page} from "./page.js";

const P = page();
const at = (more = {}) => ({...core.start(P), ...more});
/** The same company with a plant that makes a medicine in China and an office there. */
function inChina() {
  const twin = page(), north = core.siteOf(twin, "north");
  const there = {country: "CN", country_id: "156", country_name: "China", lat: 31, lon: 121};
  twin.sites.push({...core.siteOf(twin, "lab"), ...there, id: "office", name: "Shanghai office", kinds: ["headquarters"]},
    {...north, ...there, id: "wuxi", name: "Wuxi", links: north.links.slice(0, 1)});
  return twin;
}

test("a saved state keeps only what this page still offers", () => {
  const kept = views.restore({view: "fda", map: "flat", product: "2", types: ["own", "treatment"], steps: ["nonsense"], sure: true, at: {kind: "site", id: "river", near: ["x"]}}, P);
  assert.deepEqual(kept, {...core.start(P), view: "fda", map: "flat", product: "2", types: ["own"], sure: true, at: {kind: "site", id: "river"}});
  const lost = views.restore({view: "moon", map: "vr", product: "77", all: "yes", plants: 1, at: {kind: "site", id: "gone"}}, P);
  assert.deepEqual(lost, core.start(P));
  assert.deepEqual(views.restore("not a state", P), core.start(P));
  // Everything ticked is the same as nothing ticked.
  assert.equal(views.restore({types: core.options(P).types.map((t) => t.id)}, P).types, null);
});

test("a view this company is not offered is not one a saved state can open", () => {
  const small = {...page(), views: ["plants", "trials"], opens: "trials"};
  assert.equal(views.restore({view: "patients"}, small).view, "trials");
  assert.equal(core.start(small).view, "trials");
});

test("a saved trial opens again only where the options still show it", () => {
  const trial = (more) => views.restore({view: "trials", at: {kind: "trial", id: "GAMMA"}, ...more}, P).at;
  assert.equal(trial({}), null);                                  // an early trial, with late ones on show
  assert.deepEqual(trial({all: true}), {kind: "trial", id: "GAMMA"});
  assert.equal(trial({all: true, view: "plants"}), null);
});

test("each view offers the medicines it can say something about", () => {
  const names = (view, more) => views.medicines(P, at({view, ...more})).flatMap((g) => g.of.map((m) => m.text));
  assert.deepEqual(names("plants"), ["Alphamab, $2.00bn", "Betazol, $500m", "Gammavec"]);
  assert.deepEqual(names("trials"), ["Alphamab, 1 trial", "Betazol, 1 trial"]);
  assert.deepEqual(names("trials", {all: true}), ["Betazol, 2 trials", "Alphamab, 1 trial", "Gammavec, 1 trial"]);
  assert.deepEqual(names("patients"), ["Alphamab", "Gammavec"]);
  assert.deepEqual(names("china"), []);
});

test("a medicine or a place is kept on a new view only where it still means something", () => {
  const turn = (s, view) => views.turnTo(P, at(s), view);
  assert.equal(turn({product: "2"}, "trials").product, "2");
  assert.equal(turn({product: "2"}, "patients").product, "");      // no way to its patients is on file
  assert.deepEqual(turn({at: {kind: "country", code: "IE"}}, "trials").at, {kind: "country", id: undefined, code: "IE"});
  assert.equal(turn({at: {kind: "site", id: "shut"}}, "fda").at, null);
  assert.equal(turn({view: "trials", at: {kind: "trial", id: "ALPHA-1"}}, "china").at, null);
});

test("the trials view draws towns, and plants only where they are the other half of the story", () => {
  const s = at({view: "trials"}), scene = views.scene(P, s);
  assert.deepEqual([scene.items.length, scene.dots.length, scene.tested, scene.tone], [0, 4, 10, "text"]);
  assert.deepEqual(scene.points.map((p) => p.site.country), ["CN", "US"]);
  const opened = {...page(), opens: "trials"};
  // The closed plant is not lined up for anything, and a laboratory is not a plant.
  assert.deepEqual(views.scene(opened, {...core.start(opened)}).items.map((i) => i.site.id).sort(), ["next", "north", "river", "river2"]);
  assert.deepEqual(views.scene(opened, {...core.start(opened), plants: false}).items, []);
});

test("one trial draws its own towns alone, and one medicine draws the others faintly", () => {
  const one = views.scene(P, at({view: "trials", at: {kind: "trial", id: "BETA-2"}}));
  assert.deepEqual([one.dots.map((d) => d.name), one.tone, one.tested], [["Beijing", "Shanghai"], "up", 4]);
  const drug = views.scene(P, at({view: "trials", product: "2"}));
  assert.deepEqual([drug.dots.filter((d) => d.lit).length, drug.dots.length, drug.tested], [2, 4, 4]);
});

test("the China view lights China and counts what its bar counts", () => {
  const twin = inChina(), scene = views.scene(twin, at({view: "china"}));
  assert.deepEqual(scene.items.filter((i) => !i.mark.dim).map((i) => [i.site.id, i.mark.figure]), [["wuxi", "Alphamab"], ["office", ""]]);
  assert.deepEqual(scene.dots.filter((d) => d.lit).map((d) => d.name), ["Shanghai", "Beijing"]);
  assert.equal(scene.tested, 8);                                  // with the one in a town of no known place
  assert.deepEqual(scene.outlined, ["156"]);
  assert.ok(scene.facing.lon > 100 && scene.countries.has("156"));
  assert.deepEqual(views.chinaSites(twin).map((x) => x.id), ["wuxi", "office"]);
  assert.deepEqual(views.chinaTrials(P).map((r) => r.id), ["BETA-2", "ALPHA-1"]);   // the one that runs only there leads
});

test("reaching patients draws one medicine's plants and where it is sold", () => {
  const s = at({view: "patients"}), scene = views.scene(P, s);
  assert.equal(core.therapy(P, s).name, "Alphamab");
  assert.deepEqual(scene.items.map((i) => [i.site.id, i.mark.fill, i.mark.ring, i.mark.figure]), [["north", "solid", true, "Biologic drug substance, filling or finishing"]]);
  assert.deepEqual([scene.countries.get("276").quiet, scene.countries.get("826").quiet], [false, true]);
  assert.deepEqual([...scene.wide], ["276"]);                     // approved and not on sale is not a market to keep in sight
  const next = views.scene(P, {...s, product: "3"});
  assert.deepEqual(next.items.map((i) => [i.site.id, i.mark.fill]), [["next", "none"]]);
  assert.deepEqual([views.trialsOf(P, {...s, product: "3"}).map((r) => r.id), next.tested], [["GAMMA"], 2]);
});

test("a click on Puerto Rico opens the United States, which its sites are counted in", () => {
  const known = views.scene(P, at()).known;
  assert.deepEqual([known.get("630"), known.get("840"), known.get("156"), known.get("076")], ["US", "US", "CN", "BR"]);
});

test("a country is found by its trial sites, by its first plant, or else by its middle", () => {
  const where = (s, code) => views.middleOf(P, at(s), {kind: "country", code});
  assert.equal(where({view: "trials"}, "CN").country, "CN");
  assert.equal(where({}, "IE").id, "river");
  assert.deepEqual(where({}, "BR"), {lat: MIDDLES["076"][0], lon: MIDDLES["076"][1]});
  assert.equal(where({}, "ZZ"), null);
});
