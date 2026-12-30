// Tests for frontend/components/footprint/people.js and middles.js: where a company earns and
// employs, split no further than the company splits it.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

import * as core from "../../components/footprint/core.js";
import {MIDDLES} from "../../components/footprint/middles.js";
import * as people from "../../components/footprint/people.js";
import * as views from "../../components/footprint/views.js";
import {page} from "./page.js";

const P = page();
const [SALES, STAFF] = P.people.measures;
const at = (more = {}) => ({...core.start(P), view: "people", ...more});
const labels = (list) => list.map((p) => p.row.label);
const row = (id) => people.rowOf(P, id);

test("the middles are the ones the outlines give", () => {
  const vendor = new URL("../../components/footprint/vendor/", import.meta.url), ctx = {};
  ctx.self = ctx; ctx.globalThis = ctx; vm.createContext(ctx);
  for (const name of ["d3-array.min.js", "d3-geo.min.js", "topojson-client.min.js"]) vm.runInContext(fs.readFileSync(new URL(name, vendor), "utf8"), ctx);
  const {d3, topojson} = ctx, topo = JSON.parse(fs.readFileSync(new URL("countries-50m.json", vendor), "utf8")), largest = {};
  for (const f of topojson.feature(topo, topo.objects.countries).features) {
    const id = String(f.id).padStart(3, "0"), {type, coordinates} = f.geometry;
    if (!MIDDLES[id]) continue;
    for (const ring of type === "Polygon" ? [coordinates] : coordinates) {
      const piece = {type: "Polygon", coordinates: ring}, size = d3.geoArea(piece) * 1e4;
      if (!largest[id] || size > largest[id][2]) { const [lon, lat] = d3.geoCentroid(piece); largest[id] = [lat, lon, size]; }
    }
  }
  assert.deepEqual(Object.keys(largest).sort(), Object.keys(MIDDLES).sort());
  for (const [id, [lat, lon, size]] of Object.entries(MIDDLES)) {
    assert.ok(Math.abs(largest[id][0] - lat) < 0.06 && Math.abs(largest[id][1] - lon) < 0.06, `${id} is at ${largest[id]}`);
    assert.ok(Math.abs(largest[id][2] / size - 1) < 0.06, `${id} is ${largest[id][2]} large`);
  }
});

test("a total's parts run from the largest, with the rest of the world last", () => {
  assert.deepEqual(labels(people.parts(P, SALES)), ["United States", "Europe", "Royalties", "Rest of the world"]);
  assert.deepEqual(labels(people.parts(P, STAFF)), ["United States", "Ireland"]);
  assert.deepEqual(people.parts(P, null), []);
  assert.equal(people.partOf(P, "staff-ie").m, STAFF);
  assert.equal(people.partOf(P, "nothing"), null);
});

test("what no country is shaded for is said, and never spread over the ones that are", () => {
  const sales = people.off(people.parts(P, SALES)), staff = people.off(people.parts(P, STAFF));
  assert.ok(Math.abs(sales.nowhere - 0.02) < 1e-9 && Math.abs(sales.unsplit - 0.1) < 1e-9);
  assert.ok(staff.nowhere === 0 && Math.abs(staff.unsplit - 0.2766) < 1e-9);
  assert.deepEqual(people.off([]), {nowhere: 0, unsplit: 0});
});

test("a shade follows the percent the page prints", () => {
  const of = (share) => people.SHADES.indexOf(people.shade(share));
  assert.deepEqual([0.004, 0.0149, 0.015, 0.0449, 0.0451, 0.144, 0.1451, 0.39, 0.3951, 1].map(of), [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]);
  for (let n = 1; n <= 1000; n += 1) {
    const share = n / 1000, printed = core.percent(share).startsWith("under") ? 0 : parseInt(core.percent(share), 10);
    assert.equal(of(share), people.BREAKS.filter((b) => printed >= b).length, `${share} is printed ${printed}%`);
  }
  assert.equal(people.shade(0), 0);
});

test("a figure keeps its source's own words, and a gap stays a gap", () => {
  assert.equal(people.figureOf(row("sales-us")), "$2.40bn");
  assert.equal(people.figureOf(row("staff-ie")), "1,234");
  assert.equal(people.figureOf(row("staff-us")), ">6,000");
  assert.equal(people.figureOf(row("staff-cn")), core.MISSING);
  assert.equal(people.figureOf({...row("sales-us"), unit: "DKK"}, true), "2.40bn");
  assert.equal(people.figureOf({...row("staff-us"), stated: "60%"}), "6,000");      // the share is in the next column
  assert.deepEqual([people.totalOf(row("sales-all")), people.totalOf(row("staff-all"))], ["$4.00bn", "about 10,000 people"]);
});

test("a country inside a region is counted there and given no figure of its own", () => {
  assert.deepEqual(people.within(P, "DE").map(({m, part}) => [m.key, part.id]), [["sales", "sales-eu"]]);
  assert.deepEqual(people.within(P, "IE").map(({part}) => part.id), ["sales-eu"]);      // its staff figure is its own
  assert.deepEqual(people.within(P, "US"), []);
  const place = (id, more) => { const p = people.placeOf(P, at(more), id); return p && [p.name, p.part && p.part.id, p.own]; };
  assert.deepEqual(place("276"), ["Germany", "sales-eu", false]);
  assert.deepEqual(place("840"), ["United States", "sales-us", true]);
  assert.deepEqual(place("276", {measure: "staff"}), ["Germany", null, false]);
  assert.equal(place("392"), null);                       // no figure counts Japan
});

test("a region is shaded as one whole and named once, and the rest of the world is not named", () => {
  const scene = views.scene(P, at());
  assert.deepEqual(scene.parts.map((p) => [p.at.join(" "), p.rest, p.much]),
    [["630 840", false, 1], ["250 276 372", false, 0.8], ["076 124 156", true, 0]]);
  assert.deepEqual(scene.points.map(({site, mark}) => [site.country_name, mark.figure]), [["United States", "60%"], ["Europe", "20%"]]);
  assert.equal(scene.countries.size, 0);
  assert.deepEqual(views.scene(P, at({measure: "staff"})).points.map(({mark}) => mark.figure), ["60%", "12%"]);
  assert.deepEqual(views.scene(P, at({at: {kind: "region", id: "sales-eu"}})).outlined, ["250", "276", "372"]);
  assert.deepEqual(views.scene(P, at({at: {kind: "country", code: "DE"}})).outlined, ["276"]);
});

test("a region's name stands on the country nearest its middle, or where it can be seen", () => {
  const europe = people.anchor(["250", "276", "372"]);
  assert.deepEqual([europe.id, europe.loose], ["250", false]);
  // Brazil and China are half the world apart: the name goes to the one in view.
  const from = (lon) => people.anchor(["076", "156"], {lat: 0, lon});
  assert.deepEqual([from(-50).id, from(110).id, from(110).loose], ["076", "156", true]);
  assert.equal(people.anchor([]), null);
});

test("the sites are the company's own, staff on file first, and none for sales until one is picked", () => {
  const twin = page();
  Object.assign(core.siteOf(twin, "dock"), {facts: {staff: {text: "About 200"}}});
  assert.deepEqual(core.ownSites(twin).map((x) => x.id), ["dock", "lab", "north"]);
  assert.deepEqual(core.shown(twin, at()).map((x) => x.id), []);
  assert.deepEqual(core.shown(twin, at({at: {kind: "site", id: "dock"}})).map((x) => x.id), ["dock"]);
  const marks = core.marks(twin, at({measure: "staff"}));
  assert.deepEqual(marks.map(({site, mark}) => [site.id, mark.fill, mark.figure]), [["dock", "solid", "About 200"], ["north", "none", ""], ["lab", "none", ""]]);
  assert.equal(core.spoken({lead: marks[0], members: [1]}, "people"), "Dockside, Dockside, Ohio, staff: About 200");
});

test("the table gives each country or region one row, with what else stands there", () => {
  const rows = people.table(P, {by: "sales", down: true});
  assert.deepEqual(people.columns(P).map((c) => c.label), ["Country or region", "Sales, $m", "Staff", "Own sites", "Trial sites"]);
  assert.deepEqual(rows.map((r) => [r.name, r.figures.sales ? r.figures.sales.share : null, r.figures.staff ? r.figures.staff.share : null, r.sites, r.trials]), [
    ["United States", 0.6, 0.6, 1, 3], ["Europe", 0.2, null, null, null], ["Rest of the world", 0.08, null, null, 8], ["Royalties", 0.02, null, null, null],
    ["Ireland", null, 0.1234, null, null], ["Netherlands", null, null, 1, null], ["Switzerland", null, null, 1, null]]);
  assert.deepEqual(rows[1].at, {kind: "region", id: "sales-eu"});
  assert.deepEqual([rows[1].more, rows[3].more], ["3 countries and territories", "Not a place"]);
  // Staff given in one number are in the panel. Here they would be a column of blanks.
  const whole = {...page(), people: {...P.people, measures: [SALES, {...STAFF, rows: []}]}};
  assert.deepEqual(people.columns(whole).map((c) => c.id), ["name", "sales", "sites", "trials"]);
});

test("countries left blank the same way are said together", () => {
  const twin = page(), row = twin.by_country.find((r) => r.id === "staff-cn");
  assert.deepEqual(people.blanks(twin, STAFF), ["China: not reported. It says it has staff there."]);
  twin.by_country.push({...row, id: "staff-in", label: "India"}, {...row, id: "staff-br", label: "Brazil", note: "Closed in 2025."});
  assert.deepEqual(people.blanks(twin, {...STAFF, unsaid: ["staff-cn", "staff-br", "staff-in"]}), [
    "China and India: not reported. It says it has staff there.", "Brazil: not reported. Closed in 2025."]);
});

test("a saved measure is kept only where this company gives it", () => {
  assert.equal(views.restore({view: "people", measure: "staff"}, P).measure, "staff");
  assert.equal(views.restore({view: "people", measure: "tax"}, P).measure, null);
  assert.equal(core.measureOf(P, at({measure: "tax"})).key, "sales");
  const bare = {...page(), people: {measures: [], first: "sales", names: {}}};
  assert.equal(core.measureOf(bare, at()), null);
  assert.deepEqual(views.scene(bare, at()).parts, []);
  assert.deepEqual(people.table(bare, null).map((r) => r.name), ["Netherlands", "Switzerland", "United States"]);
});
