// Tests for the right-hand column of the footprint page: panels.js, card.js and evidence.js. The
// invented page is drawn on paper (paper.js), so what is tested is what a reader is told.
import test from "node:test";
import assert from "node:assert/strict";

import {acting, all, blank, byClass, press, unfold, words} from "./paper.js";
import * as core from "../../components/footprint/core.js";
import {renderRight} from "../../components/footprint/panels.js";
import {page} from "./page.js";

const P = page();
/** The column for some state: its panels by key, each as words, and what a press of anything in it asked. */
function draw(more, p = P, opens) {
  const host = blank(), act = acting(opens);
  renderRight(host, p, {...core.start(p), ...more}, act);
  const panels = Object.fromEntries(byClass(host, "p").map((x) => [x.dataset.key, words(x)]));
  return {host, act, asked: act.asked, panels, keys: Object.keys(panels), rows: (name) => byClass(host, name).map((x) => words(x))};
}
const at = (kind, more) => ({at: {kind, ...more}});
const plant = (id, more = {}) => at("site", {id, ...more});

test("each view's column answers its question in panels, and each opens the plant or medicine it names", () => {
  const keys = Object.fromEntries(P.views.map((view) => [view, draw({view}).keys]));
  assert.deepEqual(keys, {plants: ["most", "chain", "gaps"], chain: ["weak", "places"], fda: ["results", "bad", "since"], supply: ["deal", "rates", "us"],
    capacity: ["ahead", "done", "chain"], china: ["rests", "only", "rules"], trials: ["where", "each"], people: ["sales", "staff", "own"]});
  const {host, asked} = draw({});
  press(byClass(host, "rest")[1]);
  press(byClass(host, "medline")[1]);                                // the first line is the heading
  assert.deepEqual(asked, [["pick", {kind: "site", id: "river"}, true], ["product", "1", true]]);
});

test("the plants most sales rest on, and the fewest plants any step of a medicine has", () => {
  const {rows, panels} = draw({});
  assert.deepEqual(rows("rest"), ["Northtown own US 63%", "Rivermouth Makewell IE 13%"]);
  assert.deepEqual(rows("medline").slice(1), ["Alphamab 50% US US Only plant", "Betazol 13% US IE \u2013 2 or more", "Gammavec \u2013 US \u2013 Lined up"]);
  assert.ok(panels.gaps.endsWith("No source read names the plant that packs Alphamab."));
});

test("a figure outside the year's own total has a star that says what it is", () => {
  const p = page();
  p.products[1].revenue = {...p.products[1].revenue, value: 3e8, by: "Otherco"};
  Object.assign(p.products[1], {inside: false, share: 0});
  const {host} = draw({}, p), [star] = byClass(host, "star").filter((x) => x.dataset.what);
  assert.ok(star.dataset.what.includes("Otherco"), star.dataset.what);
  assert.ok(byClass(host, "medline").some((x) => words(x).startsWith("Betazol $300m *")));
});

test("no inspection on file is never called a clean record", () => {
  const {panels, rows} = draw({view: "fda"});
  assert.ok(panels.results.endsWith("1 Serious findings 1 Some findings 0 No findings 1 No record"));
  assert.deepEqual(rows("bad"), ["Makewell, Rivermouth 13% of sales W 22 Jun 2026 Warning letter 20 Jan 2026 Serious findings (official action indicated)"]);
  assert.ok(panels.since.includes("Rivermouth Fillwell none listed") && panels.since.endsWith("so no record is not a clean record."));
  const card = draw(plant("river2")).panels;
  assert.ok(card.top.includes("FDA, last look None no record") && card.record.endsWith("so this is not a clean record."));
});

test("a plant in trouble with nothing on sale says what it is for beside its findings", () => {
  const says = (change) => { const p = page(), x = core.siteOf(p, "river"); change(x); x.revenue = {...x.revenue, share: 0, size: 0};
    p.products[1].sites = p.products[1].sites.filter((q) => q.site !== "river"); return words(byClass(draw({view: "fda"}, p).host, "bad-top")); };
  assert.equal(says((x) => { Object.assign(x.links[0], {stage: "planned", counted: false}); }), "Makewell, Rivermouth lined up for Betazol");
  assert.equal(says((x) => { x.links = x.links.slice(1); }), "Makewell, Rivermouth makes others' medicines");
  assert.equal(says((x) => { x.links = []; }), "Makewell, Rivermouth no medicine tied to it");
});

test("a tariff is a country's rate and never a cost in the terminal's value", () => {
  const {panels, rows, host, asked} = draw({view: "supply"});
  assert.ok(panels.deal.startsWith("No tariff for now today 31 Jul 2026 tariffs began 20 Jan 2029 agreement ends"));
  assert.ok(panels.rates.startsWith("What would apply without it") && panels.rates.endsWith("No value in the terminal includes it."));
  assert.deepEqual(rows("usrow").slice(1), ["Alphamab $2.00bn Northtown US", "Betazol $500m Northtown US"]);
  press(byClass(host, "rate2")[0]);
  assert.deepEqual(asked, [["pick", {kind: "site", id: "north"}, true]]);
  const none = page();
  none.tariff.status = "none";
  assert.ok(draw({view: "supply"}, none).panels.rates.startsWith("What its plants face"));
});

test("on a day before the tariff the page says so, and gives no country a rate", () => {
  const p = page();
  Object.assign(p.tariff, {status: "before", summary: "It came later.", until: "", rating: null, countries: {}, from: "2026-09-29"});
  p.products[0].us_named = ["dock"];
  const {panels, rows} = draw({view: "supply"}, p);
  assert.deepEqual([panels.deal.trim(), panels.rates], ["Not in force yet It came later.", undefined]);
  assert.deepEqual(rows("usrow"), ["Medicine 2025 sales Plant", "Alphamab $2.00bn Dockside NL", "Betazol $500m Northtown US"]);
  assert.ok(draw({view: "supply", at: {kind: "site", id: "river"}}, p).panels.top.includes("US tariff \u2013 not in force yet"));
});

test("what is being built is told in full where there are few, and what closed is not counted as ahead", () => {
  const {panels} = draw({view: "capacity"});
  assert.deepEqual([panels.ahead, panels.done], ["Not open yet 1 project Vector plant 2028 Being built \u00b7 $300m", "Opened or dropped Oldtown closed Closed"]);
  const many = page(), [one] = many.projects;
  many.projects = [0, 1, 2, 3].map((i) => ({...one, id: `p${i}`, name: `Line ${i}`, due: i ? "2028" : null, due_text: i ? "2028" : ""}));
  const {rows} = draw({view: "capacity"}, many);
  assert.deepEqual(rows("build").slice(1, 3), ["Line 0 $300m no date", "Line 1 $300m 2028"]);
});

test("what other companies build at the plants it uses stands apart, and never under its own", () => {
  const p = page(), river = p.sites.find((x) => x.id === "river");
  p.projects = [];
  for (const x of p.sites) x.projects = [];
  assert.equal(draw({view: "capacity"}, p).panels.theirs, undefined);
  river.projects = [{id: "p3", name: "Fill line", site: "river", status: "construction", status_text: "Being built", whose: "Otherco", amount: 3e9, currency: "USD", due: "2029", due_text: "2029", ahead: true}];
  const {panels} = draw({view: "capacity"}, p);
  assert.equal(panels.ahead, "Not open yet No project is on file that has not opened.");
  assert.ok(panels.theirs.startsWith("Other companies\u2019 projects at plants it uses"));
  assert.ok(panels.theirs.endsWith("Fill line Otherco's \u00b7 Being built \u00b7 $3.00bn \u00b7 2029"));
});

test("trials that lean on China are named, and the one that runs nowhere else is counted", () => {
  const {panels, rows, host, asked} = draw({view: "china"});
  assert.ok(panels.only.startsWith("Late trials that lean on China 1 runs nowhere else"));
  assert.deepEqual(rows("leanline"), ["BETA-2 study Betazol 100%", "ALPHA-1 study Alphamab 67%"]);
  press(byClass(host, "leanline")[0]);
  assert.deepEqual(asked, [["trial", "BETA-2"]]);
  const none = page();
  none.china = {...none.china, resting: [], only: []};
  assert.ok(draw({view: "china"}, none).panels.none.includes("in mainland China"));
});

test("a plant's card says what a stop would touch, by what each medicine has elsewhere", () => {
  const stop = (id, p) => draw(plant(id), p).panels.stop;
  assert.equal(stop("north"), "If this plant stopped what it would touch, not a forecast 50% of sales, Alphamab: no other plant, by the company's own account. "
    + "13% of sales, Betazol: another plant on file does the same.");
  assert.equal(stop("river"), "If this plant stopped what it would touch, not a forecast 13% of sales use it: Betazol. It has another plant on file that does the same.");
  const quiet = page();
  Object.assign(core.siteOf(quiet, "north").revenue, {only: 0, only_share: 0});
  quiet.products[0].sites[0].sole = "";
  assert.ok(stop("north", quiet).includes("Alphamab: no second plant on file that does the same."));
  assert.deepEqual([stop("next"), stop("lab")], [undefined, undefined], "nothing on sale would stop");
});

test("a plant that makes one of several ingredients is no second for another, and its card says which", () => {
  const several = (north, river) => {                                   // what each plant makes of Betazol's two ingredients
    const p = page();
    for (const [id, names] of [["north", north], ["river", river]]) {
      const said = {part: names && {names, of: 2}, jobs: names ? (names.length ? names.map((n) => `api:${n}`) : [`api?${id}`]) : ["api:", "api:salt", "api?river"]};
      Object.assign(p.products[1].sites.find((x) => x.site === id), said);
      Object.assign(core.siteOf(p, id).links.find((l) => l.product === "Betazol"), {part: said.part});
    }
    return p;
  };
  const uses = (id, p) => byClass(draw(plant(id), p).host, "uses-step").map((q) => words(q)).pop();
  const steps = (p) => byClass(draw({product: "2"}, p).host, "is-part").map((q) => words(q));
  const apart = several(["salt"], ["base"]);
  assert.equal(uses("north", apart), "1 of 2 ingredients");
  assert.deepEqual(steps(apart), ["salt", "base"]);
  assert.ok(draw(plant("river"), apart).panels.stop.includes("Betazol: no second plant on file that does the same."));
  const unsure = several(null, []);
  assert.deepEqual(steps(unsure), ["all of them", "not said which"]);
  assert.ok(uses("river", unsure).endsWith("not said which"));
});

test("a plant's card says what each letter was about, with what is ahead of it first", () => {
  const p = page(), x = core.siteOf(p, "river");
  x.events = [{...x.events[0], detail: "FDA says sterile filling was not controlled."},
    {kind: "decision", date: "2027-02-28", title: "Betazol decision", ahead: true, ticker: "TEST", detail: "FDA wants the letter closed first."}];
  const {host, panels} = draw(plant("river"), p);
  assert.deepEqual(byClass(host, "when").map((q) => words(q)), ["28 Feb 2027 D Betazol decision FDA wants the letter closed first.",
    "22 Jun 2026 W Warning letter FDA says sterile filling was not controlled.", "20 Jan 2026 Inspection: serious findings"]);
  assert.ok(panels.top.includes("FDA, last look Jan 2026 warning letter Jun 2026"));
});

test("a mark that stood for several sites leads to each of them", () => {
  const {host, asked} = draw(plant("next", {near: ["north", "river"]}));
  const [near] = byClass(host, "nearby");
  assert.equal(words(near), "2 more sites close by: Northtown , Makewell, Rivermouth");
  press(byClass(near, "link")[1]);
  assert.deepEqual(asked, [["pick", {kind: "site", id: "river"}, true]]);
});

test("a shared plant names who else uses it, and links only a company the terminal covers", () => {
  const p = page(), x = core.siteOf(p, "river");
  x.users = [{ticker: "TEST", name: "Testco"}, {ticker: "OTHR", name: "Otherco"}];
  const told = (opens) => { const d = draw(plant("river"), p, opens); return [d.panels.facts.includes("Also used by Otherco (Deltacin)"), byClass(d.host, "link").filter((q) => words(q) === "Otherco").length]; };
  assert.deepEqual([told(() => true), told(() => false)], [[true, 1], [true, 0]]);
});

test("a medicine's card counts the plants in use for it, or the ones lined up where it is not on sale", () => {
  const one = draw(at("product", {key: "1"})), two = draw({product: "2"}), next = draw({product: "3"});
  assert.equal(one.panels.top, "Alphamab Sold by Testco 2025 sales $2.00bn 50% of the total FDA record 0 of 1 plant, serious findings Plants a step Only plant 1 plant on file");
  assert.ok(two.panels.top.endsWith("FDA record 1 of 2 plants, serious findings Plants a step Two or more 2 plants on file"));
  assert.ok(next.panels.top.endsWith("Sales \u2013 none on file FDA record 0 of 1 plant, serious findings Plants a step Lined up 1 plant on file"));
  assert.ok(two.panels.steps.includes("Rivermouth Fillwell allowed only"));
  assert.deepEqual([one.panels.forus, next.panels.forus], ["For the US A US source names Northtown.", "For the US No source read names the plant behind the US supply."]);
  for (const x of byClass(one.host, "btn")) press(x);
  assert.deepEqual(one.asked, [["chain", "1"], ["goto", "Portfolio", 1], ["goto", "Forecast", 1]]);
});

test("a medicine with no sales on file is still told whose record names its plant", () => {
  const p = page();
  const says = (more) => { Object.assign(p.products[0], {revenue: null, us_named: [], eu_only: [], ...more}); return draw({product: "1"}, p).panels.forus; };
  assert.equal(says({us_named: ["north"]}), "For the US A US source names Northtown.");
  assert.ok(says({eu_only: ["river"]}).startsWith("For the US No US source names a plant. The EU record names Rivermouth. From abroad the rate would be 15%."));
  assert.equal(says({}), "For the US No source read names the plant behind the US supply.");
});

test("one trial, one country and a few sites close together have a sheet of their own", () => {
  const says = (more) => words(byClass(draw(more).host, "sheet"));
  assert.ok(says({view: "trials", ...at("trial", {id: "ALPHA-1"})}).includes("6 sites in 2 countries sites, not patients United States 2 33% China 4 67%"));
  assert.ok(says(at("group", {ids: ["river", "river2"]})).startsWith("2 sites close together Ireland"));
  assert.ok(says({view: "supply", ...at("country", {code: "IE"})}).includes("15% on a patented medicine made in Ireland"));
  assert.ok(says({view: "supply", ...at("country", {code: "NL"})}).includes("made in the Netherlands"));
});

test("nothing the column draws holds a value that is missing, whatever is picked and opened", () => {
  const odd = /undefined|NaN|null|\[object|Infinity/;
  const states = [...P.views.map((view) => ({view})), ...P.sites.map((x) => plant(x.id)), ...P.products.map((p) => ({product: p.key})),
    ...P.trials.rows.map((r) => ({view: "trials", all: true, ...at("trial", {id: r.id})})), ...["US", "IE", "CN", "DE", "BR"].map((code) => at("country", {code})),
    ...["sales-eu", "sales-row", "sales-roy"].map((id) => ({view: "people", ...at("region", {id})}))];
  for (const s of states) {
    const {host} = draw(s);
    unfold(host);
    assert.ok(!odd.test(words(host)), `${JSON.stringify(s)}: ${words(host)}`);
    for (const x of all(host)) for (const said of [x.attrs.title, x.attrs["aria-label"], x.attrs.class, x.style.cssText]) assert.ok(!odd.test(said || ""), `${JSON.stringify(s)}: ${said}`);
  }
});
