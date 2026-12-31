import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import * as K from "../../components/forecasttab/core.js";
import {absent, coming, DROPS, fitting} from "../../components/forecasttab/panels.js";
import {fit} from "../../components/forecasttab/frame.js";

// The payloads come from the Python builders: test_forecast_tab_view.py writes them.
const dir = process.env.ER_FORECAST_DIR;
const skip = dir && existsSync(`${dir}/board.json`) ? false : "run by backend/tests/test_forecast_tab_view.py";
const load = (name) => JSON.parse(readFileSync(`${dir}/${name}.json`, "utf8"));
const BAD = /NaN|undefined|Infinity|\[object|\bnull\b|\u2014/;
globalThis.document ??= {documentElement: null};
globalThis.innerWidth ??= 1440;
globalThis.innerHeight ??= 900;
globalThis.getComputedStyle ??= () => ({fontSize: "12px"});
const near = (a, b, by = 0.01) => assert.ok(Math.abs(a - b) < by, `${a} against ${b}`);

test("a figure not on file prints as nothing and never as a zero", () => {
  assert.deepEqual([K.px(null), K.mm(null), K.pc(undefined), K.signed(null)], ["", "", "", ""]);
  assert.equal(K.px(-3.5), "\u2212$3.50");
  assert.equal(K.mm(999.6, "$"), "$1.0bn");
  assert.equal(K.mm(1.3e6, "kr "), "kr 1.30tn");
  assert.equal(K.signed(-0.001), "$0.00");
});

test("a date is read at the precision it was given", () => {
  assert.deepEqual([K.when("2027"), K.when("2027-02"), K.when("2027-02-04")], ["2027", "Feb 2027", "4 Feb 2027"]);
  assert.equal(K.past("2026-12", "2026-12-29"), false);          // this month is not behind us
  assert.equal(K.past("2026-11", "2026-12-29"), true);
});

test("a window too small for the page gets a smaller page, and only a phone's panels stack", () => {
  assert.deepEqual([fit(1407, 705, 790).k, fit(1407, 705, 790).upright], [1, false]);
  assert.ok(fit(1146, 619, 690).px >= 11);                        // an iPad on its side reads at full size
  const low = fit(1407, 473, 560), narrow = fit(991, 616, 700);
  assert.ok(low.k < 1 && low.px < 11 && narrow.k < 1 && narrow.px < 11);
  assert.equal(low.px / 11, low.k);
  assert.deepEqual([fit(787, 979, 1106).upright, fit(787, 500, 600).upright, fit(358, 700, 800).upright], [true, false, false]);
});

test("the range drops its least useful rows when the window is short, never the price's own", () => {
  const list = ["sotp_wacc", "sotp_launch_record", "ev_sales", "targets", "range"].map((k) => ({k}));
  assert.deepEqual(fitting(list, 9), list);
  assert.deepEqual(fitting(list, 4).map((q) => q.k), ["sotp_wacc", "ev_sales", "targets", "range"]);
  assert.deepEqual(fitting(list, 0).map((q) => q.k), ["sotp_wacc", "targets", "range"]);
});

test("a blank sorts last whichever way the column runs", () => {
  const list = [{v: 1}, {v: null}, {v: 3}];
  assert.deepEqual(K.sorted(list, (a) => a.v, -1).map((a) => a.v), [3, 1, null]);
  assert.deepEqual(K.sorted(list, (a) => a.v, 1).map((a) => a.v), [1, 3, null]);
});

test("the table's rows fill the room and leave neither kind out", () => {
  assert.deepEqual(K.shares([13, 30], 11), [7, 4]);
  assert.deepEqual(K.shares([2, 30], 11), [2, 9]);
  assert.deepEqual(K.shares([13, 1], 11), [10, 1]);
  assert.deepEqual(K.shares([5], 11), [5]);
});

test("a source's trial, filing and paper become links and its own marks stay marks", () => {
  const out = K.linked('see NCT07282600 and 0000059478-26-000012 <b>"x"</b>', 59478);
  assert.match(out, /clinicaltrials\.gov\/study\/NCT07282600/);
  assert.match(out, /edgar\/data\/59478\/000005947826000012/);
  assert.ok(!out.includes("<b>"));
  assert.ok(!K.linked("0000059478-26-000012", null).includes("href"));
});

test("the next event is a name, a short title or its kind", () => {
  assert.equal(coming({who: "Casgevy", title: "Phase 3, x"}), "Casgevy");
  assert.equal(coming({who: null, title: "Phase 3, Rinvoq"}), "Rinvoq");
  assert.equal(coming({who: null, title: "A Study to Evaluate the Effect of a Drug", catalyst_type: "data readout"}), "data readout");
});

test("the forecast is told from the company's own figures", {skip}, () => {
  K.use(load("board"));
  const words = K.path();
  assert.ok(!BAD.test(words), words);
  const {lab, bands, first, late} = K.figure();
  assert.equal(lab[first], 2026);
  assert.deepEqual([lab[late[0]], late[1]], [2026, 12]);
  bands.forEach((b) => assert.equal(b.v.length, lab.length));
});

test("the running total starts with the forecast", {skip}, () => {
  K.use(load("board"));
  const each = K.figure(K.D, {...K.S, m: "free_cash_flow"}), run = K.figure(K.D, {...K.S, m: "free_cash_flow", cum: 1});
  assert.equal(run.lab[0], 2026);
  const last = (f) => f.bands.reduce((s, b) => s + (b.v.at(-1) || 0), 0);
  near(last(run), each.bands.reduce((s, b) => s + b.v.slice(each.first).reduce((p, v) => p + (v || 0), 0), 0), 0.5);
});

test("the steps of the value run from one to the next and end on it", {skip}, () => {
  K.use(load("board"));
  const rows = K.steps(K.D.value.source, true);
  assert.ok(rows.at(-1).strong);
  assert.equal(rows.at(-1).v, K.D.strip.value);
});

test("a read still running is never said to be missing", {skip}, () => {
  K.use(load("late"));
  assert.match(absent("breaks", "Nothing on file."), /Still being worked out/);
  K.use(load("board"));
  assert.match(absent("breaks", "Nothing on file."), /Nothing on file/);
});

test("every list that drops down draws on what came and on what did not", {skip}, () => {
  for (const name of ["board", "late"]) {
    K.use(load(name));
    K.S.yr = K.openYear();
    for (const [key, make] of Object.entries(DROPS)) {
      const unasked = {need: !K.D.need?.rows.length, remarks: !K.D.remarks.length, others: !K.D.others.length};
      if (unasked[key]) continue;                                    // its button is not drawn
      const {title, html} = make();
      assert.ok(title && html.length, `${name} ${key}`);
      assert.ok(!BAD.test(html.replace(/data-tip="[^"]*"/g, "")), `${name} ${key}: ${html.slice(0, 600)}`);
    }
  }
});

test("a card's steps end on the value the page shows for it", {skip}, () => {
  const x = load("card"), a = {id: 3, k: "marketed", ps: 9.41};
  const steps = K.cashSteps(a, x);
  near(steps.reduce((s, q) => s + q[1], 0), a.ps);
  assert.ok(steps.some(([label]) => /^Partner keeps/.test(label)));
  assert.deepEqual(K.cashSteps(a, {...x, shares: null}), []);
});

test("every input has a name and a figure a reader can say", {skip}, () => {
  for (const q of load("card").inputs) {
    assert.ok(!/_/.test(K.inputName(q)), K.inputName(q));
    assert.ok(K.inputValue(q) && !BAD.test(K.inputValue(q)), q.k);
  }
});
