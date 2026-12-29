// Tests for frontend/components/footprint/trials.js: trial sites by country and by town.
import test from "node:test";
import assert from "node:assert/strict";

import * as core from "../../components/footprint/core.js";
import * as trials from "../../components/footprint/trials.js";
import {page} from "./page.js";

const P = page();
const at = (more = {}) => ({...core.start(P), view: "trials", ...more});
const row = (id) => trials.trialOf(P, id);
const ids = (rows) => rows.map((r) => r.id);
const all = {all: true};

test("a trial's towns are read back from their steps", () => {
  assert.deepEqual(trials.towns(row("ALPHA-1")), [[0, 1], [1, 1], [2, 3], [5, 1]]);
  assert.deepEqual(trials.towns(row("GAMMA")), [[1, 1], [4, 1]]);
  assert.deepEqual(trials.towns(row("NCT00000004")), []);
});

test("a trial rests on a country only with more than half of its sites there", () => {
  assert.equal(trials.leader(row("ALPHA-1")), "CN");
  assert.equal(trials.leader(row("GAMMA")), "");                 // a half is not more than half
  assert.equal(trials.leader(row("NCT00000004")), "");
  assert.ok(trials.noUS(row("BETA-2")) && !trials.noUS(row("ALPHA-1")));
  assert.ok(!trials.noUS(row("NCT00000004")), "a trial that lists no site is not one with none in the US");
});

test("a trial goes by its name, and by its title where it has none", () => {
  assert.equal(trials.called(row("ALPHA-1")), "ALPHA-1 study");
  assert.equal(trials.called(row("NCT00000004")), "Betazol in healthy adults");
});

test("a readout is as wide as it is known", () => {
  const says = (from, to) => trials.reads({readout: {from, to}});
  assert.equal(says("2027-02-14", "2027-02-14"), "14 Feb 2027");
  assert.equal(says("2027-02-01", "2027-02-28"), "Feb 2027");
  assert.equal(says("2027-01-01", "2027-06-30"), "H1 2027");
  assert.equal(says("2027-07-01", "2027-12-31"), "H2 2027");
  assert.equal(says("2027-10-01", "2027-12-31"), "Q4 2027");
  assert.equal(says("2027-01-01", "2027-12-31"), "2027");
  assert.equal(says("2027-03-15", "2027-07-13"), "Mar to Jul 2027");
  assert.equal(says("2026-10-31", "2027-02-28"), "Oct 2026 to Feb 2027");
  assert.equal(trials.reads({readout: null}), "");
});

test("late-stage trials come first, and a company with none shows what it has", () => {
  assert.deepEqual(ids(trials.kept(P, at())), ["ALPHA-1", "BETA-2"]);
  assert.equal(trials.kept(P, at(all)).length, 4);
  assert.ok(trials.mixed(P));
  const early = page();
  early.trials = {...early.trials, rows: early.trials.rows.filter((r) => !r.late)};
  assert.deepEqual([trials.kept(early, at()).length, trials.mixed(early)], [2, false]);
});

test("options narrow together, and either place option may let a trial in", () => {
  const seen = (more) => ids(trials.kept(P, at(more)));
  assert.deepEqual(seen({...all, phases: ["Phase 2", "Phase 1"]}), ["GAMMA", "NCT00000004"]);
  assert.deepEqual(seen({states: ["Recruiting"]}), ["ALPHA-1"]);
  assert.deepEqual(seen({rests: ["no_us"]}), ["BETA-2"]);
  assert.deepEqual(seen({rests: ["no_us", "one"]}), ["ALPHA-1", "BETA-2"]);
  assert.deepEqual(seen({rests: ["no_us"], states: ["Recruiting"]}), []);
  const offered = trials.options(P, at());
  assert.deepEqual(offered.phases, [{id: "Phase 3", label: "Phase 3", n: 2}]);
  assert.deepEqual(offered.rests.map((t) => [t.id, t.n]), [["no_us", 1], ["one", 2]]);
  assert.equal(trials.stateLabel("Active not recruiting"), "Enrolment closed");
});

test("one medicine or one trial is read, and only medicines with a trial are offered", () => {
  assert.deepEqual(ids(trials.focus(P, at({product: "2"}))), ["BETA-2"]);
  assert.deepEqual(ids(trials.focus(P, at({product: "2", at: {kind: "trial", id: "ALPHA-1"}}))), ["ALPHA-1"]);
  assert.deepEqual(trials.medicines(P, at()).map((m) => [m.name, m.n]), [["Alphamab", 1], ["Betazol", 1]]);
  assert.deepEqual(trials.medicines(P, at(all)).map((m) => [m.name, m.n]), [["Betazol", 2], ["Alphamab", 1], ["Gammavec", 1]]);
});

test("sites are counted by country once, and the US is named even at nought", () => {
  const rows = trials.kept(P, at(all));
  assert.equal(trials.sitesIn(rows), 12);
  assert.deepEqual(trials.tally(P, rows).map((c) => [c.name, c.n, c.trials]), [["China", 8, 2], ["United States", 3, 2], ["United Kingdom", 1, 1]]);
  assert.deepEqual(trials.byCountry(P, rows).map((c) => c.code), ["US", "CN", "GB"]);
  assert.deepEqual(trials.byCountry(P, [row("BETA-2")])[0], {code: "US", name: "United States", n: 0, share: 0, trials: 0});
});

test("a town is one dot however many trials use it, and a place with no position has none", () => {
  const rows = trials.kept(P, at()), dots = trials.dots(P, rows);
  assert.deepEqual(dots.map((d) => [d.name, d.n, d.trials]), [["Shanghai", 4, 2], ["Beijing", 3, 1], ["Columbus", 1, 1], ["Boston", 1, 1]]);
  assert.equal(trials.unplaced(P, rows), 1);
  assert.equal(dots.reduce((n, d) => n + d.n, 0) + trials.unplaced(P, rows), trials.sitesIn(rows));
  // With one trial being read the others' towns stay, faint and underneath.
  const read = trials.dots(P, rows, [row("BETA-2")]);
  assert.deepEqual(read.map((d) => [d.name, d.lit, d.n]), [["Columbus", false, 1], ["Boston", false, 1], ["Beijing", true, 3], ["Shanghai", true, 1]]);
});

test("a dot's area follows its sites, and few towns are drawn larger", () => {
  const few = trials.sizer([{n: 100}]), many = trials.sizer(Array.from({length: 61}, () => ({n: 100})));
  assert.equal(few(100), many(100));
  assert.ok(few(1) > many(1));
  assert.ok(trials.sizer([{n: 3}])(3) < few(100), "a company with few sites is not drawn as large as one with many");
  assert.equal(trials.sizer([{n: 100}], 0.5)(100), few(100) / 2);
});

test("a country's name stands among its towns with its share, or its count where there are few", () => {
  const rows = trials.kept(P, at(all)), marks = trials.landmarks(P, rows, trials.dots(P, rows));
  assert.deepEqual(marks.map(({site, mark}) => [site.country_name, mark.figure, mark.n]), [["China", "8 sites", 8], ["United States", "3 sites", 3], ["United Kingdom", "1 site", 1]]);
  assert.ok(marks[0].site.lat > 31.2 && marks[0].site.lat < 39.9);
  const many = [{...row("BETA-2"), id: "BIG", sites: 40, mix: {CN: 40}, at: "2x40"}];
  assert.equal(trials.landmarks(P, many, trials.dots(P, many))[0].mark.figure, "100%");
});

test("a country's panel counts the trials under the switch and names those that rest on it", () => {
  const china = trials.inCountry(P, at(), "CN");
  assert.deepEqual([china.n, china.all, china.of, ids(china.trials), ids(china.resting)], [8, 10, 2, ["BETA-2", "ALPHA-1"], ["BETA-2", "ALPHA-1"]]);
  const uk = trials.inCountry(P, at(), "GB");
  assert.deepEqual([uk.n, uk.share, uk.trials], [0, 0, []]);
});

test("readouts still ahead come soonest first", () => {
  assert.deepEqual(ids(trials.ahead(P, P.trials.rows)), ["GAMMA", "ALPHA-1"]);
  assert.deepEqual(ids(trials.ahead({...P, as_of: "2027-03-01"}, P.trials.rows)), ["ALPHA-1"]);
});

test("the table holds what the map reads, with a blank last whichever way it is sorted", () => {
  const order = (by, down) => trials.table(P, at(all), {by, down}).map((r) => r.id);
  assert.deepEqual(order("patients", true), ["ALPHA-1", "BETA-2", "GAMMA", "NCT00000004"]);
  assert.equal(order("patients", false).at(-1), "NCT00000004");
  assert.deepEqual(order("phase", false).slice(0, 2), ["ALPHA-1", "BETA-2"]);
  const [first] = trials.table(P, at(), null);
  assert.deepEqual([first.name, first.medicine, first.us, first.top, first.reads], ["ALPHA-1 study", "Alphamab", 2 / 6, {name: "China", share: 4 / 6}, "H1 2027"]);
  // With one trial open the table still lists the rest.
  assert.equal(trials.table(P, at({at: {kind: "trial", id: "ALPHA-1"}}), null).length, 2);
});
