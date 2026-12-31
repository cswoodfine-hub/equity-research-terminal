// Tests for frontend/components/footprint/reads.js: what stands out about a company, worst first.
import test from "node:test";
import assert from "node:assert/strict";

import {blank, byClass, press, words} from "./paper.js";
import * as core from "../../components/footprint/core.js";
import {num, reads, renderReads} from "../../components/footprint/reads.js";
import {page} from "./page.js";

const P = page();
const site = (p, id) => core.siteOf(p, id);
/** The line about FDA's serious findings at one plant, once the page has been changed. */
function found(change) {
  const p = page(), x = site(p, "river");
  change(x, p);
  const {tone, title, line, to} = reads(p).find((r) => r.title.startsWith("Rivermouth: "));
  assert.deepEqual([title, to], ["Rivermouth: FDA warning letter", {view: "fda", at: {kind: "site", id: "river"}}]);
  assert.ok(line.startsWith("Jun 2026. "), line);
  return [tone, line.slice(10)];
}

test("the worst comes first, and each line opens what it is about", () => {
  assert.deepEqual(reads(P).map((r) => [r.tone, r.title, r.line, r.to.view, r.to.product || (r.to.at && r.to.at.id) || ""]), [
    ["down", "Rivermouth: FDA warning letter", "Jun 2026. Betazol, 13% of sales, uses it and has another plant on file.", "fda", "river"],
    ["down", "Northtown is Testco's only plant for 50% of sales", "Alphamab, by its own account.", "plants", "north"],
    ["pipe", "China is 80% of late-stage trial sites", "1 late-stage trial runs nowhere else.", "china", ""],
    ["fda", "FDA decision due 28 Feb 2027", "Betazol. Plant on file: Rivermouth.", "chain", "2"],
    ["up", "Gammavec: 3 US centres named that can give it", "In 1 state and DC.", "chain", "3"],
    ["up", "No US tariff until 20 Jan 2029", "By its own agreement. 2 of its 3 plants are abroad.", "supply", ""]]);
});

test("a warning newer than FDA's last visit is what is said, and a newer visit is said instead of it", () => {
  const p = page();
  Object.assign(site(p, "river").fda, {ended: "2026-08-04"});
  const [first] = reads(p);
  assert.deepEqual([first.title, first.line.slice(0, 9)], ["Rivermouth: serious FDA findings", "Aug 2026."]);
});

test("plants in China are told with all they make, and with which of it a US record names", () => {
  const p = page();
  p.china.bars[0].share = 0.05;
  for (const id of ["north", "river"]) site(p, id).country = "CN";
  const told = (...us) => {
    p.china.to_us = us;
    const {title, line} = reads(p).find((r) => r.title.includes(" in China"));
    assert.equal(title, "2 plants in China for Alphamab and Betazol");
    return line.split(". ").pop();
  };
  assert.deepEqual([told("Betazol"), told("Alphamab", "Betazol"), told()], [
    "Only Betazol is on a US record.", "Named on a US record.", "None is known to supply the US."]);
});

test("a failed plant that makes nothing on sale says what it is on the record for", () => {
  const only = {stage: "planned", sole: "only", counted: false}, off = (x) => x.links.filter((l) => !l.mine);
  const use = (x, p, step, more) => {
    const [l] = site(p, "next").links;
    x.links = [...off(x), {...l, id: `river.${step}`, step, ...more}];
    x.makes = [];
    p.products[1].sites = p.products[1].sites.filter((q) => q.site !== "river");
    p.due = p.due.filter((q) => q.kind !== "decision");
  };
  // FDA has not decided yet, and the company calls it the only plant: what FDA asks for comes after.
  assert.deepEqual(found((x, p) => {
    use(x, p, "vector", only);
    p.due.push({date: "2027-06-24", title: "Gammavec decision", kind: "decision", product: "Gammavec", key: "3", sites: ["river"], from: "calendar"});
  }), ["down", "Gammavec's only plant so far for the vector, by the company's own account. FDA decides by 24 Jun 2027."]);
  assert.deepEqual(found((x, p) => use(x, p, "fill", {stage: "planned"})), ["flag", "Lined up for Gammavec (finished dose)."]);
  // What it only checks or packs is not made there on any record.
  assert.deepEqual(found((x, p) => use(x, p, "release", {stage: "commercial"})), ["flag", "It releases Gammavec. No source says it is made there."]);
  assert.deepEqual(found((x, p) => use(x, p, "fill", {stage: "unstated"})), ["flag", "Named for Gammavec, with no source that it is in use."]);
  assert.deepEqual(found((x, p) => { use(x, p, "fill"); x.links = off(x); }), ["flag", "It makes Deltacin for other companies, and none of Testco's own on file."]);
  assert.deepEqual(found((x, p) => { use(x, p, "fill"); x.links = []; }), ["flag", "No medicine is tied to it on file."]);
});

test("one place with no second on file is never called the only one", () => {
  const p = page();
  Object.assign(site(p, "north").revenue, {only: 0, only_share: 0, only_products: [], only_for: ""});
  p.products[0].sites[0].sole = "";
  const line = reads(p).find((r) => r.title.startsWith("Northtown"));
  assert.deepEqual([line.tone, line.title, line.line], ["flag", "Northtown: no second plant on file, 50% of sales", "It makes the ingredient or finished dose of Alphamab. A second may exist."]);
  assert.ok(!reads(p).some((r) => /only plant/.test(r.title + r.line)));
});

test("with no agreement the plants a tariff reaches are counted, and US plants never are", () => {
  const p = page();
  p.tariff.status = "none";
  const line = reads(p).find((r) => r.to.view === "supply");
  assert.deepEqual([line.tone, line.title, line.line], ["flag", "No US tariff agreement found", "2 plants where the rate is 15%."]);
  for (const x of p.sites) Object.assign(x, {country: "US"});
  assert.ok(!reads({...p}).some((r) => r.to.view === "supply"));
});

test("a decision with no plant on file says so, and one the calendar ties to another medicine names it", () => {
  const p = page();
  Object.assign(p.due[0], {sites: ["lab"], key: ""});
  const says = () => { const r = reads({...p}).find((x) => x.tone === "fda" && x.title.startsWith("FDA decision")); return [r.line, r.to]; };
  assert.deepEqual(says(), ["Betazol. No plant that makes it is on file.", {view: "fda", at: null}]);
  Object.assign(p.due[0], {sites: ["river", "north"], title: "Betazol decision", product: "Deltacin"});
  assert.deepEqual(says(), ["Betazol. Plants on file for Deltacin: Rivermouth and Northtown.", {view: "plants", at: {kind: "site", id: "river"}}],
    "the plant FDA wrote up leads");
});

test("the next decision is one a plant on file waits on, and a period is not said as a day", () => {
  const p = page(), first = {...p.due[0], date: "2027-01-05", title: "Zetazol PDUFA, asthma", product: "Zetazol", key: "", sites: []};
  p.due.unshift(first);
  const says = () => { const r = reads({...p}).find((x) => x.title.startsWith("FDA decision")); return [r.title, r.line.split(".")[0]]; };
  assert.match(says()[1], /^Betazol/);
  Object.assign(p.due[1], {when: "H1 2027"});
  assert.equal(says()[0], "FDA decision due H1 2027");
  for (const d of p.due) if (d.kind === "decision") Object.assign(d, {sites: []});
  assert.deepEqual(says(), ["FDA decision due 5 Jan 2027", "Zetazol in asthma"], "with none on file, the first");
});

test("a company with nothing on sale leads with who makes what it has", () => {
  const p = page();
  Object.assign(p, {revenue: {total: null, placed: 0, placed_share: 0, unplaced: []}, sites: p.sites.filter((x) => ["next", "lab"].includes(x.id)),
    products: p.products.slice(2), due: [], chain: null});
  Object.assign(p.sites.find((x) => x.id === "next"), {group: "contract", operator: "Vectorwell", owner: null});
  const [first] = reads(p);
  assert.deepEqual([first.tone, first.title, first.line], ["flag", "One supplier for Gammavec", "Vectorwell, at 1 plant: Southtown."]);
  const bare = {...p, sites: [], projects: [], products: []};
  assert.ok(reads(bare).some((r) => r.title === "No plant named in any source read" && r.tone === "muted"));
});

test("no more than six stand out, and a number in words stays one", () => {
  assert.deepEqual([0, 1, 9, 10].map(num), ["none", "one", "nine", "10"]);
  const p = page();
  p.revenue = {...p.revenue, placed_share: 0.5, unplaced: [{name: "Etazol"}]};
  assert.equal(reads(p).length, 6);
});

test("the line being read is marked, and a press goes where the line points", () => {
  const host = blank(), went = [];
  renderReads(host, P, {...core.start(P), view: "fda", at: {kind: "site", id: "river"}}, (to) => went.push(to));
  const lines = byClass(host, "read");
  assert.deepEqual([lines.length, byClass(host, "is-on").map((x) => words(x.childNodes[0]))], [6, ["Rivermouth: FDA warning letter"]]);
  press(lines[1]);
  assert.deepEqual(went, [{view: "plants", at: {kind: "site", id: "north"}}]);
});
