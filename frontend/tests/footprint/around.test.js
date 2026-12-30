// Tests for what stands round the map: the key under it (legend.js), what the pointer says
// (tip.js), the company against its peers (peers.js), the notes (notes.js) and the table (table.js).
import test from "node:test";
import assert from "node:assert/strict";

import {acting, blank, byClass, press, unfold, words} from "./paper.js";
import * as core from "../../components/footprint/core.js";
import {legend} from "../../components/footprint/legend.js";
import {notes} from "../../components/footprint/notes.js";
import {plan} from "../../components/footprint/panels.js";
import {renderPeers} from "../../components/footprint/peers.js";
import {read} from "../../components/footprint/pieces.js";
import {renderTable} from "../../components/footprint/table.js";
import {tipOf} from "../../components/footprint/tip.js";
import * as views from "../../components/footprint/views.js";
import {page} from "./page.js";

const P = page();
const at = (view, more = {}) => ({...core.start(P), view, ...more});
const key = (s, p = P) => words(legend(p, s, views.scene(p, s)));
const tip = (view, id, more) => { const s = at(view, more), lead = views.scene(P, s).items.find((i) => i.site.id === id); return words(tipOf(P, s, {lead, members: [lead]})); };

test("the key explains the marks the view has drawn and no others", () => {
  assert.deepEqual(Object.fromEntries(P.views.map((v) => [v, key(at(v))])), {
    plants: "Size and figure: share of sales own contract or partner serious FDA findings lined up or for trials only plant for a medicine plant there, address not given",
    chain: "1 a plant, numbered by step order of the steps, not routes only plant for a step",
    fda: "serious findings some findings no record W warning letter D decision ahead own contract or partner only plant for a medicine",
    supply: "Rate without its agreement 0% 15% own contract or partner only plant for a medicine",
    capacity: "being built closing or dropped no project",
    china: "trial sites, by how many",
    trials: "Trial sites in a town 2 1",
    people: "Share of sales under 2% 2%+ 5%+ 15%+ 40%+ rest of the world, 8% on no country, 2% not split, 10%"});
  assert.equal(key(at("chain", {product: "3"})), "1 a plant, by step, not in use for it yet centre that can give it does part of it order of the steps, not routes");
  const own = page();
  own.sites = own.sites.filter((x) => x.group !== "contract");
  assert.ok(!key(at("plants"), own).includes("contract or partner") && !key(at("plants"), own).includes("serious"));
});

test("another company's project at a shared plant is named for what it is", () => {
  const p = page(), river = p.sites.find((x) => x.id === "river"), s = at("capacity");
  river.projects = [{id: "p3", name: "Fill line", status: "construction", status_text: "Being built", whose: "Otherco", amount: 3e9, currency: "USD", due: "2029", due_text: "2029", ahead: true}];
  assert.equal(key(s, p), "being built closing or dropped another company's project no project");
  const lead = views.scene(p, s).items.find((i) => i.site.id === "river");
  assert.equal(words(tipOf(p, s, {lead, members: [lead]})), "Makewell, Rivermouth Rivermouth, Ohio $3.00bn Fill line Otherco's project 2029");
  assert.ok(words(plan(river.projects[0], acting({}), true)).startsWith("Fill line 2029 Otherco's project \u00b7 Being built \u00b7 $3.00bn"));
});

test("the pointer names a mark, says what the view is about and never calls a source's claim our own", () => {
  assert.equal(tip("plants", "north"), "Northtown Northtown, Ohio 63% Alphamab, Betazol Only plant for $2.00bn of it");
  assert.equal(tip("fda", "river"), "Makewell, Rivermouth Rivermouth, Ohio Serious findings 20 Jan 2026 W Warning letter D Decision ahead");
  assert.equal(tip("supply", "river"), "Makewell, Rivermouth Rivermouth, Ohio 15% on medicines made in Ireland 0% until 20 Jan 2029 by its own agreement");
  assert.ok(tip("supply", "north").endsWith("No tariff on medicines made in the US"));
  assert.equal(tip("chain", "north"), "Northtown Northtown, Ohio Steps 1 2: ingredient, dose Run by the company itself The only plant for a step, by a source");
  assert.equal(tip("chain", "next", {product: "3"}), "Southtown Southtown, Ohio Step 1: virus Run by the company itself Not in use for it yet");
  const s = at("plants"), items = views.scene(P, s).items.slice(0, 2);
  assert.ok(words(tipOf(P, s, {lead: items[0], members: items})).endsWith("1 more site under this mark. Click to separate them."));
});

test("a town says how many sites and trials it has, a centre what it can give, and a country what it is counted in", () => {
  const dot = (s, name) => words(tipOf(P, s, {dot: views.scene(P, s).dots.find((d) => d.name === name)}));
  assert.equal(dot(at("trials"), "Shanghai"), "Shanghai China 4 sites in 2 trials");
  assert.equal(dot(at("chain", {product: "3"}), "San Juan Clinic"), "San Juan Clinic San Juan, Puerto Rico Collects cells only");
  assert.ok(dot(at("chain", {product: "3"}), "Boston General Hospital").includes("Can give Gammavec"));
  const land = (id) => words(tipOf(P, at("people"), {place: id}));
  assert.deepEqual([land("840"), land("276"), land("076")], ["United States 60% of sales, $2.40bn", "Germany Counted in \u201cEurope\u201d 20% of sales, $800m", "Brazil Counted in \u201cRest of the world\u201d 8% of sales, $320m"]);
});

test("each measure sets the company among its peers, and opens the view it comes from", () => {
  const host = blank(), went = [];
  assert.equal(renderPeers(host, P, (view) => went.push(view)), 2);
  assert.deepEqual(byClass(host, "peer").map((x) => words(x)), ["Sales through one plant 63% Highest of 5", "Trial sites in the US 20% 2nd lowest of 4"]);
  const [first] = byClass(host, "peer-strip"), own = byClass(first, "is-own");
  assert.deepEqual([first.children.length, own.map((x) => x.style.cssText)], [5, ["left:100.0%"]]);
  assert.ok(byClass(host, "peer")[0].attrs.title.endsWith("5 have a figure. Lowest Aco, highest Testco"));
  press(byClass(host, "peer")[1]);
  assert.deepEqual(went, ["trials"]);
  assert.equal(renderPeers(host, {...P, peers: null}, () => {}), 0);
});

test("the notes hold what is not known, how to read the tab and what is newer than the records", () => {
  read(P);
  const says = (p) => { read(p); return words(unfold(notes(p))); };
  const plain = says(P);
  assert.ok(plain.startsWith("1 not known Not known No source read names the plant that packs Alphamab. How to read this"));
  assert.ok(plain.includes("A plant with no inspection on file is not a clean one.") && plain.includes("Researched 28 Dec 2026. A test. Manufacturing plants 4 At 31 Dec 2025."));
  const later = says({...P, newer: {since: "2026-12-28", count: 2, more: 0, rows: [
    {date: "2026-12-29", title: "8-K: a fire at Northtown", url: "https://www.sec.gov/x", said: ["Production has stopped."]}, {date: "2026-12-30", title: "Betazol decision", url: null, said: []}]}});
  assert.ok(later.startsWith("2 newer items Newer than these records Said or due since they were read on 28 Dec 2026, and not in them yet. 29 Dec 2026 8-K: a fire at Northtown"), later.slice(0, 200));
  // Two registers ask for their licence to be named, beside facts that come from them and nowhere else.
  assert.ok(!plain.includes("Open Government Data License"));
  assert.ok(says({...P, sources: {"tfda-licences": {retrieved: "2026-12-28"}}}).includes("read 28 Dec 2026, under the Open Government Data License, version 1.0"));
});

test("the table lists what the map draws, and a heading sorts it", () => {
  const host = blank(), act = acting(), draw = (view, more) => { renderTable(host, P, at(view, more), {by: "sales", down: true}, act); return words(host); };
  assert.ok(draw("plants").startsWith("5 sites of 7 Site Country Makes Sales that use it FDA, last look No-deal rate New capacity Rating Northtown own United States Alphamab and Betazol 63%"));
  press(host.children[0].children.find((x) => x.tag === "thead").children[0].children[1].children[0]);
  press(host.children[0].children.find((x) => x.tag === "tbody").children[1]);
  assert.deepEqual(act.asked, [["sort", {by: "country", down: false}], ["pick", {kind: "site", id: "river"}]]);
  assert.ok(draw("trials").startsWith("2 trials") && draw("trials").includes("BETA-2 study Betazol Phase 3 Not yet recruiting 100 4 None China 100%"));
  assert.ok(draw("people").includes("Europe 3 countries and territories 800 20%"));
});
