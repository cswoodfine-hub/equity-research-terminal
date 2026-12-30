// Tests for frontend/components/footprint/strip.js: what changed in the last year and what is due.
import test from "node:test";
import assert from "node:assert/strict";

import {acting, all, blank, byClass, press, words} from "./paper.js";
import {moments, renderStrip} from "../../components/footprint/strip.js";
import {page} from "./page.js";

const P = page();
const says = (some) => some.map((x) => [x.date, x.text, x.tone]);

test("a year of what changed and all that is due, each in a few words", () => {
  const {past, next} = moments(P);
  assert.deepEqual(says(past), [["22 Jun 2026", "Warning letter", "down"], ["20 Jan 2026", "Rivermouth: serious FDA findings", "down"]],
    "what opened in 2024 is older than the line");
  assert.deepEqual(says(next), [["28 Feb 2027, FDA decision", "Betazol", "fda"], ["2028", "Vector plant", "up"]]);
  assert.deepEqual([...past, ...next].map((x) => x.at), ["river", "river", "river", "next"]);
});

test("a date is as short as its source allows, and never surer", () => {
  const due = (date, when) => moments({...P, due: [{date, when, title: "Filling line due", kind: "project", sites: []}]}).next.map((x) => x.date);
  assert.deepEqual(due("2027-06-30", "mid-2027"), ["mid-2027"]);
  assert.deepEqual(due("2027-06-30", "by the middle of 2027, on the company's plan"), ["2027"]);
  assert.deepEqual(due("2027-06-30", ""), ["30 Jun 2027"]);
  assert.deepEqual(due("2026-02-01", ""), [], "a date already past is not due");
});

test("each date with a place opens it, and one without is only read", () => {
  const host = blank(), act = acting();
  assert.equal(renderStrip(host, {...P, due: [...P.due, {date: "2027-09-01", title: "Etazol decision", kind: "decision", sites: []}]}, act).n, 5);
  const labels = byClass(host, "tl-label");
  assert.deepEqual(labels.filter((x) => x.tag === "div").map(words), ["1 Sep 2027, FDA decision Etazol"]);
  press(labels.find((x) => words(x).includes("Vector plant")));
  assert.deepEqual(act.asked, [["pick", {kind: "site", id: "next"}, true]]);
});

test("a date days from today keeps its words, clear of today's line", () => {
  const host = blank(), near = (days) => new Date(Date.parse(P.as_of) + days * 864e5).toISOString().slice(0, 10);
  const got = renderStrip(host, {...P, due: [{date: near(6), title: "Etazol decision", kind: "decision", sites: []}],
    changed: [{date: near(-5), title: "Warning letter", kind: "warning letter", site: "river"}]}, acting());
  assert.equal(got.left, 0);
  const at = (x) => Number(x.style.cssText.match(/left:([\d.]+)px/)[1]), wide = (x) => Number(x.style.cssText.match(/width:([\d.]+)px/)[1]);
  const [now] = byClass(host, "tl-now").map(at), [letter, decision] = ["Warning letter", "Etazol"].map((w) => byClass(host, "tl-label").find((x) => words(x).includes(w)));
  assert.ok(at(letter) + wide(letter) < now - 12 && at(decision) > now + 12);
});

test("where the page is too narrow for a line it is a list, what is due first", () => {
  const host = blank();
  host.clientWidth = 360;
  renderStrip(host, P, acting());
  assert.ok(host.classList.contains("is-rows"));
  assert.deepEqual(all(host).filter((x) => x.classList.contains("tl-group") || x.classList.contains("tl-row")).map(words),
    ["Due", "28 Feb 2027 Betazol", "2028 Vector plant", "Changed in the last year", "22 Jun 2026 Warning letter", "20 Jan 2026 Rivermouth: serious FDA findings"]);
});

test("a company with nothing dated says so", () => {
  const host = blank();
  assert.deepEqual(renderStrip(host, {...P, due: [], changed: []}, acting()), {left: 0, n: 0});
  assert.equal(words(host), "Nothing dated is on file for the last year or ahead.");
  renderStrip(host, {...P, due: []}, acting());
  assert.ok(words(host).includes("Nothing dated ahead is on file."));
});
