import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import * as K from "../../components/holdingsboard/core.js";
import * as W from "../../components/holdingsboard/draw.js";

// The payload comes from the Python read: test_holdings_board.py writes it.
const dir = process.env.ER_BOARD_DIR, held = dir && existsSync(`${dir}/board.json`);
const skip = held ? false : "run by backend/tests/test_holdings_board.py";
const load = () => JSON.parse(readFileSync(`${dir}/board.json`, "utf8"));
const BAD = /NaN|undefined|Infinity|\bnull\b|—|(?:width|height|r)="-/;

function everything() {
  const out = {bar: W.bar(), trades: W.trades(2), acct: W.acctHead(), hold: W.holdHead() + W.holdRows(400, 11),
    map: W.mapHead() + W.mapPlot(500, 260, 11), cov: W.covHead() + W.covRows(260, 11), made: W.madeHead() + W.madePlot(500, 150, 11), themes: W.themes()};
  // As main.js does: a panel with no field for a picture has said why in words.
  const p = out.acct.includes('class="f"') ? W.acctPlot(600, 260, 11) : null;
  if (p) out.plot = p.html;
  if (p) for (const x of [0, 300, 600]) out[`tip${x}`] = p.tip(p.at(x)) + p.mark(p.at(x));
  K.R.forEach((r, k) => { out[`card ${r.t}`] = W.card(k)[0]; });
  K.D.tr.forEach((t, i) => { out[`trade ${i}`] = W.tradeCard(i)[0] + W.tradeSvg(t, 200, 90); });
  return out;
}
function clean(why) {
  for (const [name, html] of Object.entries(everything())) {
    const at = html.search(BAD);
    assert.ok(at < 0, `${why}, ${name}: ${html.slice(Math.max(0, at - 90), at + 60)}`);
  }
}
const reset = () => Object.assign(K.S, {amt: "gbp", ch: "i", win: "all", map: "ret", sort: "th", th: null, tp: 0});

test("a missing figure is said to be missing and is never a zero", () => {
  assert.equal(K.pc(null), "no data");
  assert.equal(K.pc(-.0504), "−5.0%");
  assert.equal(K.px(13890, "GBX"), "13,890p");
  assert.equal(K.px(5.3, "USD"), "$5.30");
  assert.equal(K.px(null, "USD"), "no data");
});

test("every panel and card draws under every switch", {skip}, () => {
  for (const amt of ["gbp", "pct"]) for (const ch of ["i", "v"]) for (const win of ["m1", "m3", "all"])
    for (const map of ["ret", "pick", "wk"]) {
      reset(); Object.assign(K.S, {amt, ch, win, map});
      K.use(load());
      clean([amt, ch, win, map].join(" "));
    }
  reset();
});

test("a holding or an account with parts missing still draws", {skip}, () => {
  const cut = {
    "no history": (d) => { d.h = null; }, "no trades": (d) => { d.tr = []; },
    "no covered": (d) => { d.rows = d.rows.filter((r) => !r.m); }, "one holding": (d) => { d.rows = d.rows.slice(0, 1); },
    "nothing held": (d) => { d.rows = []; d.acct.inv = 0; d.acct.top3 = null; },
    "no value": (d) => { d.rows[0].m.f12 = null; d.rows[0].m.tgt = null; }, "below nil": (d) => { Object.assign(d.rows[0].m, {f12: -3, lo: -8, hi: 2, now: -4}); },
    "no call": (d) => { d.rows[0].m = null; d.rows[0].g = []; }, "a far target": (d) => { d.rows[0].m.tgt = 2000; },
    "no broker split": (d) => { d.acct.split = []; d.acct.bench = []; d.acct.ret = null; },
    "no cost": (d) => { d.rows.forEach((r) => Object.assign(r, {cost: null, gain: null, ret: null, mkt: null, pick: null, fx: null, avg: null})); },
    "every holding down": (d) => { d.rows.forEach((r) => { r.ret = -.2; }); d.acct.gain = -50; },
  };
  for (const [why, change] of Object.entries(cut)) {
    reset();
    const d = load();
    change(d); K.use(d);
    clean(why);
  }
});

test("hidden amounts leave no pound sign on the page", {skip}, () => {
  reset(); K.S.amt = "pct"; K.use(load());
  for (const [name, html] of Object.entries(everything())) {
    const said = html.replace(/data-sw="amt"[\s\S]*?<\/div>/g, "");
    assert.ok(!said.includes("£"), `${name}: ${said.slice(Math.max(0, said.indexOf("£") - 80), said.indexOf("£") + 20)}`);
  }
  reset();
});

test("what a person or a source wrote is escaped", {skip}, () => {
  reset(); K.use(load());
  assert.ok(!everything()["trade 0"].includes("<reason>") && !W.trades(2).includes("<reason>"));
});

test("the trades fill the pages they are given and none is lost", {skip}, () => {
  reset();
  const d = load();
  d.tr = Array.from({length: 5}, (_, i) => ({...d.tr[i % 2], n: `trade${i}`}));
  K.use(d);
  const seen = new Set();
  for (K.S.tp = 0; K.S.tp < 3; K.S.tp++) for (const m of W.trades(2).matchAll(/data-tr="(\d)"/g)) seen.add(m[1]);
  assert.equal(seen.size, 5);
  reset();
});
