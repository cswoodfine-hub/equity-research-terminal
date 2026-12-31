// Tests for frontend/components/footprint/chain_view.js: the supply chain view's steps, its panels
// on both sides and its table.
import test from "node:test";
import assert from "node:assert/strict";

import {acting, blank, byClass, press, unfold, words} from "./paper.js";
import * as chain from "../../components/footprint/chain.js";
import * as view from "../../components/footprint/chain_view.js";
import * as core from "../../components/footprint/core.js";
import {renderRight} from "../../components/footprint/panels.js";
import {renderTable} from "../../components/footprint/table.js";
import {page} from "./page.js";

const P = page();
const at = (product, picked = null) => ({...core.start(P), view: "chain", product, at: picked});
const step = (id) => ({kind: "step", id});
function steps(product, p = P, picked) {
  const host = blank(), act = acting();
  view.renderSteps(host, p, at(product, picked), act);
  return {host, act, cards: byClass(host, "sc-step")};
}
function right(product, picked, p = P) {
  const host = blank(), act = acting();
  renderRight(host, p, at(product, picked), act);
  return {host, act, panels: Object.fromEntries(byClass(host, "p").map((x) => [x.dataset.key, words(x)]))};
}
const left = (product, p = P) => Object.fromEntries(view.leftPanels(p, at(product), acting()).map((x) => [x.dataset.key, words(x)]));

test("the steps run in order, and one no source names a plant for says so", () => {
  const {cards} = steps("1");
  assert.deepEqual(cards.map((x) => words(x)), [
    "1 Active ingredient made One plant on file Northtown US", "2 Finished dose made One plant on file Northtown US",
    "3 Packed Not on file No source read names a plant for this step.", "4 Tested and released One site on file Dockside NL",
    "5 Stored and sold on Fridge, 2 to 8 \u00b0C Cencora took 40% of Testco's 2025 revenue.", "6 Reaches the patient Injected"]);
  assert.deepEqual(cards.map((x) => x.attrs["data-tone"]), ["up", "up", "muted", "up", "up", "up"]);
});

test("a step is red where FDA failed a plant that does it, and blue where a centre does", () => {
  assert.deepEqual(steps("2").cards.map((x) => x.attrs["data-tone"]), ["down", "up", "muted", "muted", "up", "up"]);
  const gene = steps("3");
  assert.deepEqual(gene.cards.map((x) => x.attrs["data-tone"]), ["up", "up", "fda"]);
  assert.equal(words(gene.cards[2]), "3 Given to the patient 3 US centres named 3 US centres 1 in training", "the one that only collects is not on this step");
});

test("two plants in one town are one chip that leads to both, and one not in use looks it", () => {
  const p = page(), [one] = p.sites;
  p.sites.push({...one, id: "north2", name: "Westgate, Northtown"});
  const [first] = p.chain.medicines, [made] = first.steps;
  p.chain = {...p.chain, medicines: [{...first, steps: [{...made, places: [made.places[0], {...made.places[0], site: "north2"}]}]}]};
  const {cards: [card], act} = steps("1", p), [chip] = byClass(card, "sc-chip");
  assert.equal(words(chip), "Northtown \u00d72 US");
  press(chip);
  assert.deepEqual(act.asked, [["pick", {kind: "site", id: "north", near: ["north2"]}, true]]);
  assert.ok(byClass(steps("3").cards[0], "sc-chip")[0].classList.contains("is-ahead"));
});

test("a press on a step reads it, and the step being read is the one that is lit", () => {
  const {cards, act} = steps("1", P, step("check"));
  press(byClass(cards[2], "sc-hit")[0]);
  assert.deepEqual(act.asked, [["step", "pack"]]);
  assert.deepEqual(cards.map((x) => x.classList.contains("is-on")), [false, false, false, true, false, false]);
});

test("the medicines are listed with how much of each way is on file", () => {
  const {meds, traced} = left("1");
  assert.ok(meds.includes("Cell, gene and radioactive Gammavec Other medicines on sale Alphamab 50% Betazol 13%"), meds);
  assert.equal(traced, "What we can trace of 2025 sales Ingredient plant named 63% Finished dose plant named 50% Both 50%");
  assert.equal(left("1", {...P, chain: {...P.chain, traced: null}}).traced, undefined);
});

test("a therapy's centres stand beside the other lists, and a part list is only a floor", () => {
  const {reach} = left("3");
  assert.equal(reach, "US treatment centres Deltacel 12+ Gammavec 3 part of the list only 5 different places in all");
  assert.equal(left("1").reach, undefined, "only for a medicine that is given at such a centre");
  // Days are said for a cell therapy, and the medians come from its label.
  const p = page(), [m] = P.chain.medicines.slice(2);
  p.chain = {...p.chain, medicines: [{...m, kind: "cell"}], days: [{name: "Deltacel", ready: [30, 34], given: [42, 42], mine: false}, {name: "Gammavec", ready: [20, 20], given: null, mine: true}]};
  assert.equal(left("3", p).days, "Days from cells to dose Deltacel 42 Gammavec 20 dose ready given medians, US labels");
});

test("the column counts only the centres that can give it, and a state opens its own", () => {
  const {host, act, panels} = right("3");
  assert.ok(panels.who.startsWith("Who can give it in the US list of 1 Dec 2026 3 named centres in 1 state and DC 1 more only collects cells 1 more in training Testco"));
  const [map] = byClass(host, "sc-states"), live = map.children.filter((x) => x.tag === "button");
  assert.deepEqual(live.map((x) => x.attrs.title), ["Massachusetts: 2 centres", "Washington DC: 1 centre"]);
  press(live[0]);
  press(byClass(host, "sc-centre")[1]);
  assert.deepEqual(act.asked, [["state", "MA"], ["pick", {kind: "clinic", i: 0}, true]]);
  assert.ok(right("3", {kind: "state", code: "MA"}).panels.centres.startsWith("Massachusetts All states Centre Town Also gives Boston General Hospital Boston, MA Harbor Children's Hospital Boston, MA"));
});

test("a list that could only be read in part is said to be one", () => {
  const p = page();
  p.chain = {...p.chain, lists: {gammavec: {...p.chain.lists.gammavec, whole: false, stated: "more than 40 activated treatment centres in the US"}}};
  const {who} = right("3", null, p).panels;
  assert.ok(who.startsWith("Who can give it in the US part of the list 3 named centres") && who.includes("Stated: over 40 US centres"), who);
});

test("one centre says what it is named for, how busy it is and which others are near", () => {
  const {panels} = right("3", {kind: "clinic", i: 0});
  assert.ok(panels.top.startsWith("Boston General Hospital 1 Main Street, Boston, Massachusetts"));
  assert.ok(panels.top.endsWith("Gammavec Can give on the company's list Other therapies 2 of the lists we could read Stays in 2024 31 Medicare, CAR-T, any make"));
  assert.ok(panels.near.endsWith("Harbor Children's Hospital Boston, MA 2 Capital University Hospital Washington, DC 395"));
  const none = right("3", {kind: "clinic", i: 1}).panels;
  assert.ok(none.top.endsWith("Medicare stays \u2013 under 11, or not reported") && !none.stays);
});

test("a step's own column names its places and what is thin about it", () => {
  assert.equal(right("1", step("ingredient")).panels.weak, "Where it is thin A source says Northtown is the only plant for the active ingredient.");
  assert.ok(right("1", step("fill")).panels.places.startsWith("Where it happens 1 place US Northtown own US record"));
  assert.ok(right("1", step("pack")).panels.top.endsWith("No filing, label, register or company page we read names the plant for this step."));
  assert.equal(right("1", step("sold")).panels.named, "Who sells it on Cencora");
  const {host, act} = right("1");
  press(byClass(host, "sc-weak")[1]);
  assert.deepEqual(act.asked, [["step", "pack"]]);
});

test("the table has a line for every place and for every step with none", () => {
  const host = blank(), rows = (product) => { renderTable(host, P, at(product), null, acting()); return words(host); };
  const all = rows("1");
  assert.ok(all.startsWith("Alphamab: 6 steps"));
  assert.ok(all.includes("4 Tested and released Dockside Testco Netherlands EU record in use No record") && all.includes("3 Packed No source read names a plant for this step."));
  assert.ok(rows("3").includes("Capital University Hospital"), "a therapy's centres have a line each");
});

test("nothing the view draws holds a value that is missing, whatever is picked and opened", () => {
  const odd = /undefined|NaN|null|\[object|Infinity/;
  for (const m of P.chain.medicines) {
    const spots = [null, ...m.steps.map((x) => step(x.id)), ...chain.centres(P, m).flatMap((c) => [{kind: "clinic", i: c.i}, {kind: "state", code: c.state}])];
    for (const picked of spots) {
      const s = at(m.key, picked), table = blank(), {host} = right(m.key, picked), sides = view.leftPanels(P, s, acting());
      renderTable(table, P, s, null, acting());
      unfold([host, table, ...sides]);
      const said = words([host, table, ...sides, steps(m.key, P, picked).host]);
      assert.ok(!odd.test(said), `${JSON.stringify(s)}: ${said}`);
    }
  }
});
