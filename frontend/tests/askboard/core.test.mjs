import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import * as K from "../../components/askboard/core.js";
import {KINDS, at, pic} from "../../components/askboard/pics.js";

// The payloads come from the back end: backend/tests/test_ask_page.py writes them.
const dir = process.env.ER_BOARD_DIR;
const skip = dir && existsSync(`${dir}/board.json`) ? false : "run by backend/tests/test_ask_page.py";
const load = (name) => JSON.parse(readFileSync(`${dir}/${name}.json`, "utf8"));
const BAD = /NaN|undefined|Infinity|\bnull\b|\[object|—/;
const plain = (html) => html.replace(/<[^>]*>/g, "");

test("every opening question is on the screen with its figure and picture", {skip}, () => {
  const {cards} = load("board"), html = K.opening(cards);
  assert.doesNotMatch(html, BAD);
  cards.forEach((c) => assert.ok(html.includes(`data-id="${c.id}"`), c.id));
  cards.filter((c) => c.ex).forEach((c) => {
    assert.ok(KINDS.includes ? KINDS.includes(c.ex.kind) : c.ex.kind in KINDS, c.ex.kind);
    for (const [w, h, tiny] of [[260, 70, true], [120, 40, true], [560, 210, false]]) {
      const svg = pic(c.ex, w, h, 1, tiny);
      assert.match(svg, /<svg/);
      assert.doesNotMatch(svg, BAD, `${c.ex.kind} at ${w}`);
    }
  });
});

test("an answer keeps its words, its figures and what was missing", {skip}, () => {
  const turn = load("turn"), {cards} = load("board");
  const html = K.answer(turn, cards, [turn], null), words = plain(html);
  assert.doesNotMatch(html, BAD);
  for (const said of ["$1,134m", "24.1 months", "99%", "21 Jan 2027", "its own guidance"]) assert.ok(words.includes(said), said);
  assert.ok(html.includes('id="big"'));
});

test("the right-hand side counts the figures found and names the one that was not", {skip}, () => {
  const turn = load("turn"), html = K.sources(turn, load("board"), 0, null), v = K.laid(turn);
  assert.equal(v.stated - v.matched, 1);
  assert.ok(plain(html).includes(`${v.matched} of ${v.stated} figures found`));
  assert.ok(plain(html).includes("Not found in any read"));
  assert.doesNotMatch(html, BAD);
});

test("a question with no answer says why, and shows the reads it did make", {skip}, () => {
  const {view, answer, ...turn} = load("turn");
  const html = K.answer({...turn, ok: false, no_provider: true}, load("board").cards, [turn], null);
  assert.match(plain(html), /Set a model key/);
  assert.ok(html.includes('id="big"'));
  assert.doesNotMatch(K.sources({...turn, ok: false}, load("board"), 0, null), BAD);
});

test("typing finds the opening questions and marks nothing it was not given", {skip}, () => {
  const {cards} = load("board");
  assert.ok(K.hits(cards, "cash", "DYN").some((c) => c.id === "funded"));
  assert.deepEqual(K.hits(cards, "zzzz", "DYN"), []);
});

test("words from a model or a filing are never markup", () => {
  const evil = '<img src=x onerror=alert(1)>';
  const turn = {q: evil, ok: true, answer: evil, steps: [{tool: "t", title: evil, ok: true, said: evil}],
    view: {lead: [{s: evil}], body: [{t: "p", r: [{s: evil}]}], gap: evil, figures: [], matched: 0, stated: 0}};
  for (const html of [K.answer(turn, [], [turn], null), K.sources(turn, null, 0, null), K.asked([turn], [], 0, null)]) assert.ok(!html.includes("<img"), html);
});

test("the slider reads a value between two built points", () => {
  assert.equal(at([[0, 10], [.5, 20], [1, 40]], .25), 15);
  assert.equal(at([[0, 10], [.5, 20], [1, 40]], 1), 40);
});
