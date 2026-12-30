// Tests for frontend/components/footprint/tiles.js: each view's answer on the button that opens it.
import test from "node:test";
import assert from "node:assert/strict";

import {blank, byClass, press, words} from "./paper.js";
import * as core from "../../components/footprint/core.js";
import {building, renderTiles, tileOf} from "../../components/footprint/tiles.js";
import {page} from "./page.js";

const P = page();
const says = (p, view) => { const x = tileOf(p, view); return [x.figure, x.says, x.tone]; };

test("every view answers its question in a figure, a few words and a colour", () => {
  assert.deepEqual(P.views.map((v) => [v, ...says(P, v)]), [
    ["plants", "63%", "of sales use one plant", "down"],
    ["chain", "50%", "of sales traced end to end", "up"],
    ["fda", "1", "of 3 plants: serious finding", "down"],
    ["supply", "0%", "until 20 Jan 2029", "up"],
    ["capacity", "1", "project, $300m announced", "fda"],
    ["china", "80%", "of trial sites", "flag"],
    ["trials", "20%", "of trial sites in the US", "fda"],
    ["people", "60%", "of sales are in the US", "fda"]]);
});

test("a bar's parts make up a whole, and the part with nothing else on file is the solid one", () => {
  for (const v of P.views) {
    const {bar} = tileOf(P, v);
    if (bar) assert.ok(Math.abs(bar.reduce((n, b) => n + b.w, 0) - 1) < 1e-9, v);
  }
  assert.deepEqual(tileOf(P, "plants").bar.map((b) => [b.w, Boolean(b.soft)]), [[0.5, false], [0.125, true], [0.375, false]]);
});

test("one plant with much on it is red only where a source calls it the only one", () => {
  const p = page();
  Object.assign(core.siteOf(p, "north").revenue, {only: 0, only_share: 0});
  assert.equal(tileOf(p, "plants").tone, "flag");
  p.products[0].sites.push({...p.products[0].sites[0], site: "river", sole: ""}, {...p.products[0].sites[1], site: "river"});
  assert.equal(tileOf({...p}, "plants").tone, "up", "every step has a second plant on file");
});

test("with too little of its sales placed a company's plants are counted instead", () => {
  const p = page();
  p.revenue = {...p.revenue, placed_share: 0.3};
  assert.deepEqual(says(p, "plants"), ["2", "plants for medicines on sale", "fda"]);
  p.sites = p.sites.filter((x) => x.id === "next");
  p.products = p.products.slice(2);
  assert.deepEqual(says({...p}, "plants"), ["1", "plant lined up", "fda"]);
  assert.deepEqual(says({...p, sites: [], products: []}, "plants"), ["None", "found so far", "fda"]);
  assert.deepEqual(says({...p}, "fda"), [core.MISSING, "no built plant on file", "muted"]);
});

test("without an agreement it is the plants a tariff reaches that are counted", () => {
  const p = page();
  p.tariff.status = "none";
  assert.deepEqual(says(p, "supply"), ["No deal", "2 plants abroad", "flag"]);
  for (const x of p.sites) x.country = "US";
  assert.deepEqual(says({...p}, "supply"), ["No deal", "none needed", "muted"]);
  Object.assign(p.tariff, {status: "before", from: "2026-09-29"});
  assert.deepEqual(says({...p}, "supply"), ["Not yet", "from 29 Sep 2026", "muted"]);
});

test("one sum announced for two projects is counted once, and another currency is not added to it", () => {
  const p = page(), [one] = p.projects;
  p.projects = [one, {...one, id: "p3", name: "Filling line", shared_name: "Vector plant"}, {...one, id: "p4", name: "Warehouse", amount: 5e8, currency: "EUR"},
    {...one, id: "p5", name: "Laboratory", amount: null}];
  assert.deepEqual([building(p).ahead.length, building(p).usd], [4, 3e8]);
  assert.deepEqual(says(p, "capacity"), ["4", "projects, $300m announced", "fda"]);
  assert.deepEqual(says({...p, projects: []}, "capacity"), ["0", "projects on file", "muted"]);
});

test("China leads with sales where the company gives them, and says nothing is there as nought", () => {
  const p = page(), [trials] = p.china.bars;
  p.china = {...p.china, bars: [{...trials, key: "sales", share: 0.04}, {...trials, share: 0.05}]};
  assert.deepEqual(says(p, "china"), ["4%", "of sales, 5% of trial sites", "muted"]);
  assert.deepEqual(says({...p, china: {...p.china, bars: [{...trials, share: 0}]}}, "china"), ["0%", "of trial sites", "muted"]);
});

test("the supply chain leads with a therapy's centres where the company is about it", () => {
  const p = page();
  p.chain = {...p.chain, default: "3"};
  assert.deepEqual(says(p, "chain"), ["3", "US centres can give Gammavec", "fda"]);
  p.chain = {...p.chain, traced: null, medicines: p.chain.medicines.map((m) => ({...m, list: null}))};
  assert.deepEqual(says(p, "chain"), ["3", "of 3 medicines with a plant named", "fda"]);
});

test("a company that splits no sales gives its staff, and one that gives neither says so", () => {
  const p = page();
  p.by_country = p.by_country.filter((r) => r.what === "staff");
  assert.deepEqual(says(p, "people"), ["10,000", "staff", "fda"]);
  assert.deepEqual(says({...p, by_country: []}, "people"), [core.MISSING, "no split on file", "muted"]);
});

test("the view being read is the tile that is pressed in, and a press turns to another", () => {
  const host = blank(), went = [];
  renderTiles(host, P, {...core.start(P), view: "fda"}, (view) => went.push(view));
  const tiles = byClass(host, "tile");
  assert.deepEqual(tiles.filter((x) => x.attrs["aria-pressed"] === "true").map((x) => words(x)), ["FDA record 1 of 3 plants: serious finding"]);
  assert.ok(tiles.every((x) => x.attrs.title.endsWith("?")), "each tile says its question");
  press(tiles[1]);
  assert.deepEqual(went, ["chain"]);
});
