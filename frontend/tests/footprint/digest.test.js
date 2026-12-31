// Tests for frontend/components/footprint/digest.js: how much of the sales rests on each plant,
// and how each medicine is made.
import test from "node:test";
import assert from "node:assert/strict";

import * as core from "../../components/footprint/core.js";
import {digest, placeOf, decided} from "../../components/footprint/digest.js";
import {page} from "./page.js";

const P = page();
const at = (p, key, i) => p.products.find((x) => x.key === key).sites[i];

test("a medicine is as safe as its thinnest step, and only a source makes a plant the only one", () => {
  assert.deepEqual(digest(P).medicines.map((m) => [m.name, m.verdict, m.ingredient, m.dose, m.trouble]), [
    ["Alphamab", "only", ["north"], ["north"], false],          // a source says so
    ["Betazol", "more", ["north", "river"], [], true],          // two plants, and FDA wrote one of them up
    ["Gammavec", "ahead", ["next"], [], false]]);               // not on sale, and its plant is named
  const quiet = page();
  at(quiet, "1", 0).sole = "";
  assert.equal(digest(quiet).medicine("1").verdict, "one", "one plant on file is not a source that says so");
  const second = page();
  second.products[0].sites.push({...at(second, "1", 0), site: "river", sole: ""});
  assert.equal(digest(second).medicine("1").verdict, "one", "the dose still has one plant, and the claim of one no longer holds");
  const lost = page();
  lost.products[2].sites = [];
  assert.equal(digest(lost).medicine("3").verdict, "none");
});

test("a medicine of several ingredients is as safe as the one that fewest plants make", () => {
  const verdict = (...jobs) => {
    const p = page(), [first] = p.products[1].sites;
    p.products[1].sites = jobs.map((made, i) => ({...first, site: ["north", "river", "river2"][i], jobs: made}));
    return digest(p).medicine("2").verdict;
  };
  assert.equal(verdict(["api:salt"], ["api:base"]), "one", "two plants, and one for each ingredient");
  assert.equal(verdict(["api:base", "api:salt"], ["api:base", "api:salt"]), "more");
  assert.equal(verdict(["api:salt"], ["api:salt"], ["api:base"]), "one");
  assert.equal(verdict(["api?north"], ["api?river"]), "unsure", "no source says which either makes");
  assert.equal(verdict(["api:salt"], ["api?river"]), "one");
});

test("a plant weighs what uses it, and apart from that what has no other plant on file", () => {
  const d = digest(P), {plants} = d;
  assert.deepEqual(plants.slice(0, 2).map((x) => [x.id, x.share, x.aloneShare, x.uses.map((m) => m.name), x.alone.map((m) => m.name)]),
    [["north", 0.625, 0.5, ["Alphamab", "Betazol"], ["Alphamab"]], ["river", 0.125, 0, ["Betazol"], []]]);
  assert.ok(plants.every((x) => x.site.group), "an office is no plant");
  assert.deepEqual(d.built.map((x) => x.id), ["north", "river", "river2"], "one being built and one shut do not stand");
  assert.deepEqual([d.plant("river").serious, d.plant("river").letter.date, d.touched, d.sells], [true, "2026-06-22", 0.125, true]);
  assert.deepEqual([d.plant("lab"), d.medicine("9")], [null, null]);
});

test("a dose made at many plants alike rests on none of them", () => {
  const many = page();
  for (const i of [0, 1]) at(many, "1", i).sole = core.SPREAD;
  assert.equal(digest(many).medicine("1").verdict, "many");
  assert.deepEqual(digest(many).plant("north").alone, []);
});

test("a tie only the trade press makes is told apart, and a better source for any step settles it", () => {
  const rate = (...of) => {
    const p = page();
    of.forEach((r, i) => { p.sites[0].links[i].rating = r; });
    const d = digest(p);
    return [d.press(d.medicine("1"), "north"), d.plant("north").press, d.plant("north").alonePress];
  };
  assert.deepEqual(rate("D", "D", "B"), [true, true, true]);    // Alphamab is most of what the plant carries
  assert.deepEqual(rate("D", "B", "D"), [false, false, false]); // Betazol is the smaller part
});

test("a plant goes by its town, and by its own name as well where the company has two there", () => {
  assert.deepEqual(["north", "river"].map((id) => placeOf(P, core.siteOf(P, id))), ["Northtown", "Rivermouth"]);
  const two = page(), [north] = two.sites;
  two.sites.push({...north, id: "west", name: "Westgate, Northtown"});
  north.name = "Eastgate, Northtown";
  two.products[0].sites.push({...at(two, "1", 0), site: "west", sole: ""});
  assert.deepEqual(["north", "west"].map((id) => placeOf(two, core.siteOf(two, id))), ["Eastgate, Northtown", "Westgate, Northtown"]);
});

test("what FDA is to decide is said without the words for a decision", () => {
  assert.deepEqual(["Betazol decision", "FDA decision due on betazol in asthma", "Betazol PDUFA, treatment of asthma", "Betazol decision, asthma"].map(decided),
    ["Betazol", "Betazol in asthma", "Betazol in asthma", "Betazol in asthma"]);
  // A new dose or form is not something the medicine is "in", and a name keeps its own letters.
  assert.deepEqual(["Betazol PDUFA, a dose every six weeks", "betazol PDUFA, once-weekly tablet for asthma", "mRNA-1010 decision, influenza"].map(decided),
    ["Betazol: a dose every six weeks", "Betazol: once-weekly tablet for asthma", "mRNA-1010 in influenza"]);
});
