import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../../components/financials/core.js";
import {lead, biz, products, profit, landed, year, cashDebt, group} from "../../components/financials/panels.js";

const Q = [["Q3 25", "2025-09-30", 3], ["Q4 25", "2025-12-31", 3], ["Q1 26", "2026-03-31", 3],
  ["Q2 26", "2026-06-30", 3], ["Q3 26", "2026-09-30", 3]];
const none = [0, 0, 0, 0, 0];
const row = (key, name, values, role = "") => [key, name, "USD", role, values, none, ""];
const bn = (a) => a.map((v) => v === null ? null : v * 1e9);
const rev = bn([10, 11, 12, 13, 15]), net = bn([2, 2, 3, 3, 4]);

function company(over = {}) {
  const st = {
    income: {p: Q, base: rev, l: [row("Revenues", "Revenue", rev), row("NetIncomeLoss", "Net income", net)]},
    balance: {p: Q, base: bn([50, 50, 50, 50, 50]), l: [row("CashAndEquivalents", "Cash", bn([1, 1, 2, 2, 3])),
      row("LongTermInvestments", "Long-term investments", bn([2, 2, 2, 2, 2])), row("TotalDebt", "Total debt", bn([8, 8, 8, 8, 8])),
      row("NetDebt", "Net debt", bn([7, 7, 6, 6, 5]))]},
    cashflow: {p: Q, base: rev, l: []},
  };
  const s = Q.map((p, i) => ({period_end: p[1], revenue: rev[i], cogs: rev[i] * 0.2, gross: rev[i] * 0.8, rd: 1e9, sga: 1e9,
    pretax_other: 1e9 + i * 1e8, other: rev[i] * 0.8 - 3e9 - i * 1e8 - net[i], net: net[i]}));
  return {t: "AAA", n: "Alpha <b>", e: "pharma", ccy: "USD", clin: false,
    Q: {st, s, f: {"2026-09-30": ["10-Q", "2026-11-04", "https://sec.example/q?a=1&b=2"]}}, A: null,
    prod: {}, ytd: null, rep: {report: null, day: null, history: [], verdict: null, sentence: []}, guid: [], gpath: [],
    eps: [], run: {}, group: {n: 0, m: {}}, failed: [],
    cash: {inputs: {cash: 5e9, balance_sheet_as_of: "2026-09-30", cash_lines: ["CashAndEquivalents", "MarketableSecuritiesNoncurrent"]}}, ...over};
}
const S = {basis: "Q", view: "income", stmt: "income", lens: "abs"};
const text = (html) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const sold = (rows, over = {}) => ({Q: {end: "2026-09-30", label: "Q3 26", prev: "Q3 25", cols: ["Q3 25", "Q3 26"],
  rows: rows.map(([n, v, was]) => ({n, v, was, u: "USD", run: [was, v], src: "earnings_exhibit", note: ""})), ...over}});

test("a loss widens, narrows or turns, and is never given a growth rate", () => {
  assert.equal(C.change(-30, -10).t, "loss 3.0× last year's");
  assert.equal(C.change(-15, -10).t, "loss 50% wider");
  assert.equal(C.change(-5, -10).t, "loss 50% smaller");
  assert.equal(C.change(5, -10).t, "from a loss");
  assert.equal(C.change(-5, 10).t, "from a profit");
  assert.equal(C.change(5, null), null);
  assert.equal(C.change(5, 0), null);
});

test("a figure not on file prints as a dash and never as nought", () => {
  assert.equal(C.fix(null, 1), C.DASH);
  assert.equal(C.cash(undefined, "USD"), C.DASH);
  assert.equal(C.cash(-2.5e9, "EUR"), "−€2.5bn");
  assert.equal(C.cash(0, "USD"), "$0");
});

test("net debt counts the investments the terminal counts as cash", () => {
  const ax = C.axisOf(company(), "Q");
  assert.deepEqual(ax.liquid, bn([3, 3, 4, 4, 5]));
  assert.deepEqual(ax.nd, bn([5, 5, 4, 4, 3]));
  assert.deepEqual(ax.lines.balance.find((l) => l.k === "NetDebt").v, ax.nd);
});

test("where the balance sheet cannot rebuild the terminal's cash only the latest point is kept", () => {
  const d = company();
  d.cash.inputs.cash = 9e9;
  assert.deepEqual(C.axisOf(d, "Q").liquid, [null, null, null, null, 9e9]);
});

test("a period is set beside the same period a year before", () => {
  const ax = C.axisOf(company(), "Q");
  assert.deepEqual(ax.ago, [-1, -1, -1, -1, 0]);
  assert.equal(C.yoy(ax, rev), 10e9);
});

test("the bridge adds to the change in net income whatever the lines leave out", () => {
  const whole = C.bridge(C.axisOf(company(), "Q"));
  assert.equal(whole.add, 2e9);
  assert.ok(Math.abs(whole.parts.reduce((a, p) => a + p.add, 0) - 2e9) < 1);
  const d = company();
  for (const r of d.Q.s) { delete r.pretax_other; delete r.other; }
  const thin = C.bridge(C.axisOf(d, "Q"));
  assert.ok(Math.abs(thin.parts.reduce((a, p) => a + p.add, 0) - 2e9) < 1);
  assert.equal(thin.parts.at(-1).n, "Everything else");
});

test("there is no bridge without the same period a year before", () => {
  const d = company();
  d.Q.st.income.p = Q.slice(1); d.Q.s = d.Q.s.slice(1);
  for (const l of d.Q.st.income.l) { l[4] = l[4].slice(1); l[5] = l[5].slice(1); }
  assert.equal(C.bridge(C.axisOf(d, "Q")), null);
  assert.equal(profit(d, C.axisOf(d, "Q"), S), null);
});

test("products and everything else add to reported revenue", () => {
  const d = company({prod: sold([["One", 6e9, 4e9], ["Two", 5e9, null]])}), ax = C.axisOf(d, "Q");
  const said = text(products(d, ax, S, 8).html);
  assert.match(said, /Everything else 4,000/);
  assert.match(said, /Revenue 15,000 \+50\.0%/);
  assert.match(said, /Two 5,000 no Q3 25/);
});

test("products that pass reported revenue are not forced to add to it", () => {
  const d = company({prod: sold([["One", 16e9, 4e9]])});
  assert.doesNotMatch(text(products(d, C.axisOf(d, "Q"), S, 8).html), /Everything else/);
});

test("a year's products are matched to its column by name, having no end date", () => {
  const ax = {ends: ["2024-12-31", "2025-12-31"], labels: ["FY24", "FY25"]};
  assert.equal(C.periodOf({end: null, label: "FY25"}, ax), 1);
  assert.equal(C.periodOf({end: null, label: "FY23"}, ax), -1);
  assert.equal(C.periodOf({end: "2025-12-28", label: "Q4 25"}, ax), 1);
  assert.equal(C.periodOf({end: null, label: "FY25"}, null), -1);
});

test("every name from the book is escaped", () => {
  const d = company({prod: sold([["<img src=x>", 6e9, 4e9]])}), ax = C.axisOf(d, "Q");
  const page = lead(d, ax, S) + biz(d, ax, S) + products(d, ax, S, 8).html + profit(d, ax, S).html + landed(d) + year(d) + cashDebt(d, ax) + group(d);
  assert.doesNotMatch(page, /<img|Alpha <b>/);
  assert.match(page, /href="https:\/\/sec\.example\/q\?a=1&amp;b=2" target="_blank" rel="noopener"/);
  assert.doesNotMatch(page, /undefined|NaN|Infinity/);
});

test("a company with nothing on file says so in each panel", () => {
  const d = company({Q: null, cash: {}, ccy: "USD"}), ax = C.axisOf(d, "Q");
  assert.equal(ax, null);
  const page = text(lead(d, ax, S) + biz(d, ax, S) + landed(d) + year(d) + cashDebt(d, ax) + group(d));
  assert.match(page, /No statements are on file/);
  assert.match(page, /No balance sheet on file/);
  assert.doesNotMatch(page, /undefined|NaN/);
  assert.equal(products(d, ax, S, 8), null);
});

test("a read that failed is named and not passed off as nothing on file", () => {
  const d = company({failed: ["the results report"]}), said = text(lead(d, C.axisOf(d, "Q"), S));
  assert.match(said, /Did not load: the results report/);
  assert.doesNotMatch(said, /No results report is on file/);
});

test("a rank is by size, highest first, and a company with no figure is left unranked", () => {
  const d = company({group: {n: 4, m: {gm: [["BBB", 0.9], ["AAA", 0.8], ["CCC", 0.5]], rd: [["BBB", 0.3], ["CCC", 0.2], ["DDD", 0.1]]}}});
  const said = text(group(d));
  assert.match(said, /Gross margin 80\.0% 2nd of 3/);
  assert.match(said, /R&D \/ sales — not on file|R&amp;D \/ sales — not on file/);
});
