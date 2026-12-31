/**
 * panels.js: the right-hand column. With nothing picked it answers the view's question in two or
 * three panels. With a plant or a medicine picked it is that plant's or medicine's card
 * (card.js). One trial, one country, one region and a few sites close together have a fact sheet
 * (sheet.js).
 */
import * as core from "./core.js";
import * as t from "./trials.js";
import {h, add, chip, icon, shapeMark} from "./dom.js";
import {digest, VERDICT, SHORT, placeOf} from "./digest.js";
import {trials, peoplePanels} from "./evidence.js";
import {rightPanels} from "./chain_view.js";
import {badge, proof, read, tariffOn} from "./pieces.js";
import {renderSheet, refit} from "./sheet.js";
import {siteCard, medicineCard, stepsPanel} from "./card.js";
import {strip} from "./peers.js";
import {chinaSites, chinaTrials} from "./views.js";

const {percent, tight, money, count, dateText, list, resultOf} = core;
let open = ""; // the panel a reader has asked for in full

/** A panel of the column: its heading, a word beside it, and either a body or rows that show as
 * many as fit, with a button for the rest. ``grow`` is its share of the height. One with ``shut``
 * may close to its heading where the column has no room for all of them, the lowest rank first,
 * and then says its answer beside its title. */
export function panel(
  key,
  title,
  note,
  body,
  {grow = 1, rows = null, foot = null, tone = null, cls = "", least = 0, shut = null} = {},
) {
  const box = h(
    "section",
    {
      class: `p ${cls} ${open === key ? "is-open" : ""}`.trim(),
      "data-key": key,
      "data-tone": tone,
      "data-least": rows && Math.min(Math.max(1, least), rows.length),
      "data-shut": shut && shut[0],
      style: grow ? `flex:${grow} ${grow} 0` : rows && rows.length > 1 ? "flex:0 1 auto" : "flex:none",
    },
    title &&
      h(
        "h2",
        null,
        h("span", null, title),
        note && h("small", null, note),
        shut && h("small", {class: "brief"}, shut[1]),
        rows && h("button", {class: "all", type: "button", hidden: true, "aria-expanded": String(open === key)}),
      ),
    body,
    rows && h("div", {class: "fit"}, rows),
    foot,
  );
  return box;
}
/** The star is explained only where a row that shows carries one, in fewer words where the heading that
 * says it is short of room, and then without the heading's own. */
function explain(host) {
  for (const says of host.querySelectorAll(".star-says")) {
    const stars = [...says.closest(".p").querySelectorAll(".fit > :not([hidden]) .star")],
      one = new Set(stars.map((x) => x.dataset.what)).size < 2,
      note = says.closest("small");
    says.parentNode.hidden = !stars.length;
    says.textContent = !stars.length ? "" : one ? stars[0].dataset.what : "not reported for this year";
    if (!stars.length || !note) continue;
    note.classList.remove("is-brief");
    const over = () => note.scrollWidth > note.clientWidth + 1;
    if (over()) says.textContent = one ? stars[0].dataset.brief : "another year";
    note.classList.toggle("is-brief", over());
  }
}
/** Show as many rows as each panel has room for, and offer the rest. */
export function fit(host) {
  const free = getComputedStyle(host).getPropertyValue("--stacked").trim() === "1",
    boxes = [...host.querySelectorAll(".p")],
    alone = Boolean(open) && boxes.some((box) => box.dataset.key === open);
  host.classList.toggle("has-open", alone);
  host.classList.remove("is-tight");
  boxes.forEach(whole);
  explain(host); // a key takes room too, so before the rows are counted and again after
  if (!free && !alone && host.clientHeight) hold(host, boxes);
  for (const box of boxes) if (box.offsetHeight) trim(host, box, free);
  explain(host);
  const sheet = host.querySelector(".sheet");
  if (sheet) refit(sheet);
  // A heading's note is there whole or not at all.
  for (const q of host.querySelectorAll(".p > h2 > small:not(.brief)")) {
    q.style.visibility = "";
    if (q.scrollWidth > q.clientWidth + 1) q.style.visibility = "hidden";
  }
  // A medicine sold under two names goes by the first where there is no room for both.
  for (const q of host.querySelectorAll(".medline-name[title*=' / ']")) {
    q.textContent = q.title;
    if (q.scrollWidth > q.clientWidth + 1) q.textContent = q.title.split(" / ")[0];
  }
  if (!free) level(host);
  spread(host);
}
const rectOf = (x) => x.getBoundingClientRect();
/** Keep the words of the two charts off each other. A plant's name stands on the side of its dot where
 * it touches nothing, the most sales first, and leaves where neither side is free. The years over the
 * building chart are every one, or every second, or fewer. */
function spread(host) {
  for (const box of host.querySelectorAll(".plot")) {
    const edge = rectOf(box),
      dots = [...box.querySelectorAll(".blob")],
      kept = [...box.querySelectorAll(".ax")];
    const free = (name) => {
      const r = rectOf(name),
        others = [...kept, ...dots.filter((x) => x.dataset.id !== name.dataset.id)].map(rectOf);
      return (
        r.left >= edge.left &&
        r.right <= edge.right + 1 &&
        !others.some((q) => q.left < r.right && q.right > r.left && q.top < r.bottom - 2 && q.bottom > r.top + 2)
      );
    };
    for (const name of box.querySelectorAll(".blob-name")) {
      name.hidden = false;
      const left = "left" in name.dataset;
      const side = [left, !left].find((flip) => {
        name.classList.toggle("is-flip", flip);
        return free(name);
      });
      if (side === undefined) name.hidden = true;
      else kept.push(name);
    }
  }
  for (const head of host.querySelectorAll(".is-head .gantt")) {
    const years = [...head.children];
    [1, 2, 3, years.length].some((every) => {
      years.forEach((x, i) => (x.hidden = i % every > 0));
      const on = years.filter((x) => !x.hidden).map(rectOf);
      return on.every((r, i) => !i || r.left > on[i - 1].right + 3);
    });
  }
}
const rowsOf = (box) => box.querySelector(":scope > .fit"),
  wordsOf = (row) => (row.matches("p") ? row : row.querySelector(":scope > p")),
  lineOf = (text) => parseFloat(getComputedStyle(text).lineHeight);
/** Undo the last fit: one panel still cut from it would leave the others too much room. */
function whole(box) {
  if (box.dataset.flex) box.style.flex = box.dataset.flex;
  delete box.dataset.flex;
  box.style.removeProperty("min-height");
  box.style.removeProperty("max-height");
  if ("spare" in box.dataset) box.hidden = false;
  box.classList.remove("is-shut");
  for (const k of box.querySelectorAll(":scope > .fit > *")) k.hidden = false;
  for (const k of box.querySelectorAll(".is-short-of")) k.classList.remove("is-short-of");
  for (const k of box.querySelectorAll("p > .is-more, p > .one-of")) k.hidden = false;
  for (const k of box.querySelectorAll("p > .plus")) k.remove();
  for (const k of box.querySelectorAll("[data-whole]")) {
    k.textContent = k.dataset.whole;
    delete k.dataset.whole;
  }
}
/** Give each panel of a column the least and the most height it can use, so that none shows part
 * of a row. Where the least of them all is too much, a panel that is only welcome leaves, then
 * the others come down to one row each, then those that may close to a heading do, and after that
 * the column scrolls. */
function hold(host, boxes) {
  const flex = boxes.map((box) => box.style.flex),
    offer = (box) => box.querySelector(":scope > h2 > .all");
  for (const box of boxes) {
    box.style.flex = "none";
    if (offer(box)) offer(box).hidden = false;
  }
  const all = boxes.map((box, i) => {
    const rows = rowsOf(box),
      tall = box.offsetHeight;
    if (!rows) return {box, flex: flex[i], tall, least: 1, need: () => tall};
    const kids = [...rows.children],
      inside = rows.offsetHeight,
      ends = kids.map((_, n) => (n + 1 < kids.length ? kids[n + 1].offsetTop - kids[0].offsetTop : inside)),
      text = wordsOf(kids[0]);
    if (text) ends[0] -= Math.max(0, text.offsetHeight - 2 * lineOf(text));
    const {paddingTop, paddingBottom} = getComputedStyle(box),
      head =
        "shut" in box.dataset
          ? box.firstChild.offsetHeight + parseFloat(paddingTop) + parseFloat(paddingBottom) + 2
          : 0;
    const need = (n) => Math.ceil(n ? tall - inside + ends[n - 1] : head);
    return {box, flex: flex[i], tall, least: Number(box.dataset.least), need};
  });
  const gap = parseFloat(getComputedStyle(host).rowGap) || 0,
    others = [...host.children].filter((x) => x.offsetHeight && !boxes.includes(x)),
    rest = others.reduce((sum, x) => sum + x.offsetHeight + gap, 0);
  const over = () => {
    const shown = all.filter((q) => !q.box.hidden);
    return shown.reduce((sum, q) => sum + q.need(q.least) + gap, rest - gap) > host.clientHeight + 1;
  };
  for (const q of all.slice().reverse()) if (over() && "spare" in q.box.dataset) q.box.hidden = true;
  for (const q of all.slice().reverse()) while (q.least > 1 && over()) q.least -= 1;
  const mayShut = all.filter((q) => "shut" in q.box.dataset).sort((a, b) => a.box.dataset.shut - b.box.dataset.shut);
  for (const q of mayShut) if (over()) q.box.classList.toggle("is-shut", !(q.least = 0));
  host.classList.toggle("is-tight", over());
  for (const q of all) {
    q.box.style.flex = q.flex;
    q.box.style.minHeight = `${q.need(q.least)}px`;
    if (rowsOf(q.box)) q.box.style.maxHeight = `${q.least ? q.tall : q.need(0)}px`;
  }
}
/** Hide the rows a panel has no room for, and put a button for them in its heading. */
function trim(host, box, free) {
  const rows = rowsOf(box),
    all = box.querySelector(":scope > h2 > .all");
  if (!rows || !all) return;
  const kids = [...rows.children],
    full = box.classList.contains("is-open"),
    shut = box.classList.contains("is-shut"),
    over = () => !shut && rows.scrollHeight > rows.clientHeight + 1;
  let n = kids.length;
  all.textContent = full ? "Fewer" : n > 1 ? `All ${n}` : "More";
  all.append(icon("down"));
  all.hidden = !full;
  if (!full && free) n = Math.min(n, 7);
  // The button makes its heading a little taller, so it is there before the rows are counted.
  else if (!full && over()) {
    all.hidden = false;
    while (n > 1 && over()) kids[(n -= 1)].hidden = true;
  }
  kids.forEach((k, i) => {
    k.hidden = !full && i >= n;
  });
  const cut = !full && !free && over() && shorten(kids[0], rows.clientHeight);
  all.hidden = !full && !shut && n === kids.length && !cut;
  all.onclick = () => {
    open = full ? "" : box.dataset.key;
    for (const p of host.querySelectorAll(".p")) p.classList.toggle("is-open", p.dataset.key === open);
    fit(host);
  };
}
/** Cut the words of a row that is taller than its panel. What is said beside the fact goes first, then the
 * last names of a list or the last sentences, and only then is a sentence cut to whole lines. */
function shorten(row, room) {
  const text = wordsOf(row),
    fits = () => row.offsetHeight <= room + 1;
  if (!text) return false;
  const aside = text.querySelector(":scope > .is-more"),
    each = [...text.querySelectorAll(":scope > .one-of")];
  if (aside) aside.hidden = true;
  if (aside && fits()) return true;
  if (each.length > 1) {
    const rest = h("span", {class: "plus"});
    text.append(rest);
    for (let n = each.length - 1; n; n -= 1) {
      each[n].hidden = true;
      rest.textContent = ` +${each.length - n}`;
      if (fits()) return true;
    }
  }
  const said = text.childElementCount ? [] : core.sentences(text.textContent);
  if (said.length > 1) text.dataset.whole = text.textContent;
  while (said.length > 1) {
    said.pop();
    text.textContent = said.join("").trim();
    if (fits()) return true;
  }
  const lines = Math.max(
    1,
    Math.floor((room - (text === row ? 0 : row.offsetHeight - text.offsetHeight)) / lineOf(text)),
  );
  for (const x of new Set([text, row.firstElementChild || text])) {
    x.style.setProperty("--lines", String(lines));
    x.classList.add("is-short-of");
  }
  return true;
}
/** End a column level with its neighbours where only a sliver is left under its last panel. */
export function level(host, most = 64) {
  const boxes = [...host.children].filter((x) => x.offsetHeight),
    last = boxes[boxes.length - 1];
  if (!last || !last.classList.contains("p")) return;
  const left = host.getBoundingClientRect().bottom - last.getBoundingClientRect().bottom;
  if (left <= 1 || left >= most) return;
  // It is held at its new height, because one left free to grow would take room back from the rows above it.
  const tall = last.offsetHeight + Math.floor(left);
  last.dataset.flex = last.style.flex || "0 1 auto";
  Object.assign(last.style, {maxHeight: "none", flex: "none", minHeight: `${tall}px`});
}

export function renderRight(host, page, s, act) {
  const now = JSON.stringify([page.ticker, s.view, s.at, s.product]);
  if (host.dataset.now !== now) open = "";
  host.dataset.now = now;
  host.textContent = "";
  read(page);
  const at = s.at || (s.product && core.ofSites(s.view) ? {kind: "product", key: s.product} : {});
  const own =
    {
      site: () => siteCard(page, core.siteOf(page, at.id), at.near || [], act),
      product: () => medicineCard(page, core.productOf(page, at.key), act),
    }[at.kind] ||
    (s.view === "chain" &&
      ["step", "clinic", "state", undefined].includes(at.kind) &&
      (() => rightPanels(page, s, act))) ||
    (!at.kind &&
      {
        trials: () => trials(page, s, act),
        people: () => peoplePanels(page, s, act),
      }[s.view]) ||
    (!at.kind &&
      page.researched &&
      {
        plants: () => plants(page, s, act),
        fda: () => fda(page, act),
        supply: () => supply(page, act),
        capacity: () => capacity(page, act),
        china: () => china(page, act),
      }[s.view]);
  if (own) add(host, [own()]);
  else {
    const sheet = h("div", {class: "sheet"});
    host.append(sheet);
    renderSheet(sheet, page, s, act);
  }
  fit(host);
}

/** A fact on its own line: what it is, what is said of it, and its rating. */
export function told(name, text, item) {
  const [grade, src] = proof(item);
  return h("div", {class: "what"}, h("span", null, name), h("p", null, text), grade || h("span"), src);
}

// ---- Plants

const pick = (act, x) => () => act.pick({kind: "site", id: x.id}, true);
/** A plant as two letters of its country: filled where the company runs it, outlined where
 * another does, red where FDA's last word was serious, ringed where a source calls it the only one. */
export function dot(page, id, act, m = null) {
  const d = digest(page),
    x = core.siteOf(page, id),
    only = m && m.sites.some((q) => q.site === id && q.counted && (q.sole === "only" || q.sole === "own_only"));
  const press = m && d.press(m, id);
  return h(
    "button",
    {
      class: `at is-${x.group || "other"}${only ? " is-only" : ""}${press ? " is-press" : ""}`,
      type: "button",
      "data-tone": d.serious.has(id) ? "down" : "up",
      title: `${x.name}, ${x.country_name}. ${x.group === "own" ? "Its own plant" : `Run by ${x.operator}`}${d.serious.has(id) ? ". Serious FDA findings" : ""}${only ? ". Only plant, by a source" : ""}${press ? ". Trade press only" : ""}`,
      onclick: (e) => {
        e.stopPropagation();
        act.pick({kind: "site", id}, true);
      },
    },
    x.country,
  );
}
export function spots(page, ids, act, m, most = 3) {
  if (!ids.length) return h("span", {class: "ats"}, h("span", {class: "none"}, core.MISSING));
  const show = ids.slice(0, most);
  return h(
    "span",
    {class: "ats"},
    show.map((id) => dot(page, id, act, m)),
    ids.length > show.length && h("span", {class: "more-n"}, `+${ids.length - show.length}`),
  );
}
/** One mark of a key with its words, kept on one line. */
const pair = (mark, text) => h("span", {class: "kv"}, mark, text);
/** Which sales a figure is, where it is not a share of the company's own total for the year. */
export const aside = (page, r) => (page.revenue.total && r && r.value ? core.apart(page, r) : "");
/** The same in the few characters a table has for it. */
export const asideShort = (page, r) =>
  aside(page, r) ? (r.basis === "pace" ? `${r.year} pace` : r.by || String(r.year)) : "";
/** The mark on a figure like that. The panel's heading says what it means, in fewer words where it is short of room. */
export function star(page, r) {
  const what = aside(page, r);
  if (!what) return null;
  const brief = r.basis === "pace" ? `${r.year} pace` : r.by ? `per ${r.by}` : `${r.year} sales`;
  return h("sup", {class: "star", title: what, "data-what": what, "data-brief": brief}, "*");
}
export const starKey = () =>
  h("span", {class: "kv is-star", hidden: true}, h("i", {class: "k-star"}, "*"), h("span", {class: "star-says"}));
export function restRow(page, x, most, act) {
  const site = x.site,
    mark = core.markOf(page, site, core.start(), core.largest(page)),
    res = resultOf(site);
  const size = x.share
    ? tight(x.share)
    : x.size
      ? money(x.size, site.revenue.unit || (site.revenue.others[0] || {}).unit)
      : core.MISSING;
  return h(
    "button",
    {class: "rest", type: "button", onclick: pick(act, site)},
    shapeMark(mark.shape, mark.tone, mark.fill === "solid"),
    h(
      "span",
      {class: "rest-name"},
      h("b", null, placeOf(page, site)),
      h("small", null, runBy(site), x.press && ", by trade press"),
    ),
    h("span", {class: "rest-code"}, site.country),
    h(
      "span",
      {class: "bar2", "aria-hidden": "true"},
      h("i", {class: "all-of", style: `width:${((100 * x.share) / (most || 1)).toFixed(1)}%`}),
      h("i", {class: "alone", style: `width:${((100 * x.aloneShare) / (most || 1)).toFixed(1)}%`}),
    ),
    h("span", {class: "num"}, size, !x.share && star(page, site.revenue.others[0])),
    h("span", {class: "rest-fda", title: `FDA: ${res.label}`}, chip(res, 14)),
  );
}
/** Who runs a plant, in the few characters a list has for it. */
export const runBy = (x) =>
  x.group === "own"
    ? "own"
    : (x.operator || "")
        .split(" (")[0]
        .replace("Johnson & Johnson", "J&J")
        .replace("Boehringer Ingelheim", "Boehringer");
/** The fewest plants on file at any step of a medicine, and which step that is, or that it is one of the
 * medicine's several active ingredients. */
function fewest(m) {
  const word = (x) => SHORT[x.step].toLowerCase().replace("finished ", "");
  const thin = [
    ...new Set(
      m.by
        .filter((x) => x.at.length === 1 && !core.unsaid(x.job))
        .map((x) => (x.job === x.step ? "" : "an ") + word(x)),
    ),
  ];
  return m.verdict === "one" && thin.length
    ? `1 for ${thin.length === 1 ? thin[0] : `${thin.length} steps`}`
    : m.verdict === "more"
      ? "2 or more"
      : VERDICT[m.verdict].label;
}
function medRow(page, m, most, act) {
  const v = VERDICT[m.verdict],
    r = m.revenue;
  const what = m.share ? "" : aside(page, r);
  return h(
    "div",
    {
      class: "medline",
      role: "button",
      tabindex: 0,
      onclick: () => act.product(m.key, true),
      onkeydown: (e) => {
        if (e.key === "Enter") act.product(m.key, true);
      },
    },
    h("span", {class: "medline-name", title: m.name}, m.name),
    h(
      "span",
      {class: "bar1", "aria-hidden": "true"},
      !what && h("i", {style: `width:${((100 * m.value) / (most || 1)).toFixed(1)}%`}),
    ),
    h(
      "span",
      {class: "num", title: what ? `${what}, so it has no share of ${page.revenue.total.year} sales` : null},
      m.share ? tight(m.share) : m.value ? [money(m.value, r.unit), star(page, r)] : core.MISSING,
    ),
    spots(page, m.ingredient, act, m),
    spots(page, m.dose, act, m),
    h(
      "span",
      {class: "verdict", "data-tone": v.tone, title: v.says},
      m.verdict === "only" ? h("span", {class: "ring-key"}) : null,
      fewest(m),
    ),
  );
}
export function chainPanel(page, act, grow) {
  const d = digest(page),
    meds = d.medicines.filter((m) => m.value > 0 || m.verdict !== "none"),
    most = Math.max(0, ...meds.map((m) => m.value));
  const vector =
    meds.length > 0 &&
    meds.every((m) => !m.by.some((x) => x.step === "api" || x.step === "biologic")) &&
    meds.some((m) => m.by.some((x) => x.step === "cells"));
  return panel(
    "chain",
    "Where each medicine is made",
    starKey(),
    h(
      "div",
      {class: "medline is-head"},
      h("span", null, "Medicine"),
      h("span", {class: "over2"}, d.sells ? "Of sales" : ""),
      h("span", null, vector ? "Vector" : "Ingredient"),
      h("span", null, vector ? "Cells" : "Finished dose"),
      h("span", null, "Fewest plants"),
    ),
    {
      grow,
      rows: meds.map((m) => medRow(page, m, most, act)),
      foot: h(
        "p",
        {class: "keys"},
        pair(h("span", {class: "at is-own is-key", "data-tone": "up"}, "US"), "its own plant"),
        pair(h("span", {class: "at is-contract is-key", "data-tone": "up"}, "US"), "contract or partner"),
        meds.some((m) => m.trouble) &&
          pair(h("span", {class: "at is-contract is-key", "data-tone": "down"}, "US"), "serious FDA findings"),
        meds.some((m) => [...m.ingredient, ...m.dose].some((id) => d.press(m, id))) &&
          pair(h("span", {class: "at is-contract is-press is-key", "data-tone": "up"}, "US"), "trade press only"),
        pair(h("i", {class: "k-none"}, "\u2013"), "none on file"),
      ),
    },
  );
}
/** One or two medicines, each with its steps. Nothing for a company with more, or with no plant named for any. */
function made(page, act) {
  const few = digest(page).medicines.filter((m) => m.verdict !== "none");
  return few.length > 0 && few.length <= 2
    ? few.map((m) => stepsPanel(page, core.productOf(page, m.key), act, `How ${m.name} is made`))
    : null;
}
/** Panels that are welcome where there is room and leave where there is not. */
const spare = (some) =>
  (some || []).map((p) => {
    p.dataset.spare = "1";
    return p;
  });
/** What rests on a plant by the evidence the reader has asked for. */
function resting(x, sure) {
  const r = core.stakeOf(x.site, sure),
    share = r.share || 0;
  return {...x, share, size: r.size, aloneShare: Math.min(x.aloneShare, share)};
}
function plants(page, s, act) {
  const d = digest(page),
    some = core.filtersOn(s) > 0,
    left = new Set(core.shown(page, {...s, view: "plants"}).map((x) => x.id)),
    held = d.plants
      .filter((x) => left.has(x.id))
      .map((x) => resting(x, s.sure))
      .sort((a, b) => b.share - a.share || b.size - a.size);
  const top = held.filter((x) => x.share > 0 || x.size > 0),
    most = Math.max(0, ...top.map((x) => x.share));
  const year = page.revenue.total ? page.revenue.total.year : "",
    meds = d.medicines.filter((m) => m.value > 0 || m.verdict !== "none").length;
  const grow = Math.max(3, Math.min(9, meds)) + 1.6;
  // One or two medicines: how each is made says more than a list of plants with the same sales.
  const few = !some && made(page, act);
  if (few) return [...few, gaps(page)];
  if (!top.length) {
    const lined = held.filter((x) => x.site.links.some((l) => l.mine));
    const row = (x) => {
      const does = core.doing(x.site);
      return h(
        "button",
        {class: "rest is-plain", type: "button", onclick: pick(act, x.site)},
        shapeMark(core.markOf(page, x.site, core.start(), 0).shape, "up", x.uses.length > 0),
        h("span", {class: "rest-name"}, h("b", null, core.town(x.site)), h("small", null, x.site.operator)),
        h("span", {class: "rest-does"}, does ? `${does.does} ${list(does.names)}` : x.site.status_text),
        h("span", {class: "rest-fda"}, chip(resultOf(x.site), 14)),
      );
    };
    return [
      held.length
        ? panel(
            "most",
            some ? "What your options leave" : d.sells ? "Plants on file" : "Plants lined up",
            count(held.length, "plant"),
            null,
            {
              grow: Math.max(3, Math.min(8, held.length)),
              rows: (lined.length ? lined : held).map(row),
            },
          )
        : panel(
            "most",
            "Plants",
            null,
            h(
              "p",
              {class: "say"},
              some
                ? "No plant on file fits the options you picked."
                : "No source read names a plant for this company's medicines.",
            ),
            {grow: 0},
          ),
      meds > 0 && chainPanel(page, act, grow),
      gaps(page),
    ];
  }
  return [
    panel(
      "most",
      "Most sales rest on",
      [
        h(
          "span",
          {class: "note-text"},
          some ? `of ${count(held.length, "plant")} your options leave` : year ? `share of ${year} sales` : "",
        ),
        starKey(),
      ],
      null,
      {
        grow: Math.max(3, Math.min(7, top.length)) + 1.6,
        rows: top.map((x) => restRow(page, x, most, act)),
        foot:
          top.some((x) => x.aloneShare > 0) &&
          h(
            "p",
            {class: "keys"},
            pair(h("i", {class: "k-alone"}), "no second plant on file"),
            pair(h("i", {class: "k-all"}), "another plant does the same"),
          ),
      },
    ),
    chainPanel(page, act, grow),
    top.length < 4 && gaps(page),
  ];
}
function gaps(page) {
  return (
    page.gaps.length > 0 &&
    panel("gaps", "Not known", null, null, {grow: 2, rows: page.gaps.map((g) => h("p", {class: "gap"}, g))})
  );
}

// ---- FDA

/** What a plant with none of the company's medicines on sale is for, in the few words a row has. */
function purpose(site) {
  const use = core.doing(site);
  return use
    ? `${use.does.toLowerCase()} ${use.names[0]}${use.names.length > 1 ? ` and ${use.names.length - 1} more` : ""}`
    : site.links.some((l) => l.stage === "commercial")
      ? "makes others' medicines"
      : "no medicine tied to it";
}
function fda(page, act) {
  const d = digest(page),
    n = {OAI: [], VAI: [], NAI: [], none: []};
  for (const x of d.built) n[core.FDA[x.site.fda.state] ? x.site.fda.state : "none"].push(x);
  const unlisted = "FDA's list leaves out visits before approval and by states, so no record is not a clean record.";
  const all = d.built.length;
  const bad = d.built
    .filter((x) => x.serious || x.site.events.some((e) => e.kind === "rejection"))
    .sort((a, b) => b.serious - a.serious || b.share - a.share);
  return [
    panel(
      "results",
      "Latest result, by plant",
      count(all, "built plant"),
      h(
        "div",
        {class: "results"},
        h(
          "div",
          {class: "split2", "aria-hidden": "true"},
          Object.entries(n)
            .filter(([, x]) => x.length)
            .map(([k, x]) => h("i", {"data-tone": core.FDA[k].tone, style: `flex:${x.length}`})),
        ),
        h(
          "div",
          {class: "four"},
          Object.entries(n).map(([k, x]) =>
            h(
              "div",
              {"data-tone": core.FDA[k].tone, title: core.FDA[k].full},
              h("b", null, String(x.length)),
              h("span", null, chip(core.FDA[k], 13), core.FDA[k].label),
            ),
          ),
        ),
      ),
      {grow: 0},
    ),
    bad.length > 0 &&
      panel("bad", "Needs attention", null, null, {
        grow: 0,
        least: Math.min(2, bad.length),
        rows: bad.map((x) => {
          const rows = [
            x.site.fda.state === "OAI" && [
              x.site.fda.ended,
              "Serious findings (official action indicated)",
              chip(core.FDA.OAI, 13),
            ],
            ...x.site.events
              .filter((e) => e.kind === "warning_letter" || e.kind === "rejection")
              .map((e) => [e.date, e.title, badge(e.kind)]),
          ]
            .filter(Boolean)
            .sort((a, b) => (a[0] < b[0] ? 1 : -1));
          return h(
            "button",
            {class: "bad", type: "button", "data-tone": x.serious ? "down" : "flag", onclick: pick(act, x.site)},
            h(
              "span",
              {class: "bad-top"},
              h("b", null, x.site.name),
              h(
                "em",
                null,
                x.share ? `${percent(x.share)} of sales` : x.uses.length ? "no sales on file" : purpose(x.site),
              ),
            ),
            rows
              .slice(0, 2)
              .map(([when, what, mark]) => h("span", {class: "bad-line"}, mark, h("i", null, dateText(when)), what)),
          );
        }),
      }),
    d.built.filter((x) => x.site.fda.ended && x.share > 0).length >= 3
      ? panel("since", "When FDA last looked", "height: share of sales using the plant", looked(page, d, act), {
          grow: 6,
          cls: "is-chart",
          foot: h("p", {class: "keys"}, unlisted),
        })
      : all > 0 &&
        panel("since", "When FDA last looked", "newest first", null, {
          grow: 6,
          foot: h("p", {class: "keys"}, unlisted),
          rows: d.built
            .slice()
            .sort((a, b) => ((a.site.fda.ended || "") < (b.site.fda.ended || "") ? 1 : -1))
            .map((x) =>
              h(
                "button",
                {class: "rest is-made", type: "button", onclick: pick(act, x.site)},
                h(
                  "span",
                  {class: `at is-${x.site.group || "other"}`, "data-tone": x.serious ? "down" : "up"},
                  x.site.country,
                ),
                h("span", {class: "rest-name"}, h("b", null, placeOf(page, x.site)), h("small", null, runBy(x.site))),
                h(
                  "span",
                  {class: "rest-does"},
                  x.site.fda.ended
                    ? `${dateText(x.site.fda.ended)}, ${resultOf(x.site).label.toLowerCase()}`
                    : "none listed",
                ),
                h("span", {class: "rest-fda"}, chip(resultOf(x.site), 14)),
              ),
            ),
        }),
  ];
}
/** Each inspected plant by the day of its last inspection and the sales that use it: high and to
 * the left is much resting on a plant nobody has looked at for years. */
function looked(page, d, act) {
  const W = 440,
    H = 200,
    L = 34,
    R = 10,
    T = 12,
    B = 22,
    seen = d.built.filter((x) => x.site.fda.ended && x.uses.length),
    never = d.built.filter((x) => !x.site.fda.ended && x.share > 0);
  if (!seen.length) return h("p", {class: "say"}, "FDA lists no inspection of a plant that makes a medicine on sale.");
  const year = (iso) => {
    const [y, m, dd] = iso.split("-").map(Number);
    return y + (m - 1) / 12 + (dd || 15) / 365;
  };
  const end = year(page.as_of) + 0.15,
    from = Math.floor(Math.min(...seen.map((x) => year(x.site.fda.ended)), end - 5)),
    top = Math.max(0.1, ...seen.map((x) => x.share)) * 1.12;
  const x = (v) => L + ((W - L - R) * (v - from)) / (end - from),
    y = (v) => T + (H - T - B) * (1 - Math.sqrt(v / top));
  const step = top > 0.5 ? [0.1, 0.25, 0.5, 0.75, 1] : top > 0.2 ? [0.05, 0.1, 0.2, 0.3, 0.4] : [0.02, 0.05, 0.1];
  const svg = h("svg", {
    class: "looked",
    viewBox: `0 0 ${W} ${H}`,
    preserveAspectRatio: "none",
    role: "img",
    "aria-label": "Last FDA inspection of each plant against the sales that use it",
  });
  const box = h("div", {class: "plot"});
  const put = (cls, left, up, ...kids) =>
    box.append(
      h(
        "span",
        {class: cls, style: `left:${((100 * left) / W).toFixed(2)}%;top:${((100 * up) / H).toFixed(2)}%`},
        kids,
      ),
    );
  for (const v of step.filter((q) => q <= top)) {
    svg.append(h("line", {class: "grid", x1: L, x2: W - R, y1: y(v), y2: y(v)}));
    put("ax is-y", L - 5, y(v), percent(v));
  }
  for (let q = from; q <= end; q += Math.ceil((end - from) / 8)) {
    svg.append(h("line", {class: "grid is-v", x1: x(q), x2: x(q), y1: T, y2: H - B}));
    put("ax is-x", x(q), H - B + 4, String(q));
  }
  box.append(svg);
  for (const p of seen.slice().sort((a, b) => a.share - b.share)) {
    const res = resultOf(p.site),
      left = x(year(p.site.fda.ended)),
      up = y(p.share);
    box.append(
      h("button", {
        class: `blob${p.site.group === "own" ? "" : " is-contract"}`,
        type: "button",
        "data-tone": p.serious ? "down" : res.tone,
        "data-id": p.site.id,
        title: `${p.site.name}: ${res.label.toLowerCase()}, ${dateText(p.site.fda.ended)}. ${percent(p.share)} of sales use it`,
        onclick: pick(act, p.site),
        style: `left:${((100 * left) / W).toFixed(2)}%;top:${((100 * up) / H).toFixed(2)}%`,
      }),
    );
  }
  const most = seen
    .slice()
    .sort((a, b) => b.share - a.share)
    .slice(0, 5);
  for (const p of most) {
    const left = x(year(p.site.fda.ended));
    box.append(
      h(
        "span",
        {
          class: "blob-name",
          "data-id": p.site.id,
          "data-left": left > W * 0.7 ? "1" : null,
          style: `left:${((100 * left) / W).toFixed(2)}%;top:${((100 * y(p.share)) / H).toFixed(2)}%`,
        },
        placeOf(page, p.site).replace(/, .*$/, ""),
      ),
    );
  }
  return h(
    "div",
    {class: "looked-box"},
    box,
    never.length > 0 &&
      h(
        "p",
        {class: "keys"},
        `None listed for ${core.list(never.slice(0, 3).map((q) => core.town(q.site)))}${never.length > 3 ? ` and ${never.length - 3} more` : ""}.`,
      ),
  );
}

// ---- US tariffs

function supply(page, act) {
  const tf = page.tariff,
    d = digest(page),
    deal = tf.status === "agreement",
    rows = core.supply(page),
    [grade, src] = proof(tf);
  const by = new Map();
  for (const x of d.built) {
    const rate = x.site.country === "US" ? -1 : (tf.countries[x.site.country] || {}).rate;
    if (rate === undefined) continue;
    const g = by.get(rate) || {rate, n: 0, at: new Map()};
    g.n += 1;
    g.at.set(x.site.country_name, (g.at.get(x.site.country_name) || 0) + 1);
    by.set(rate, g);
  }
  const groups = [...by.values()].sort((a, b) => a.rate - b.rate),
    most = Math.max(1, ...groups.map((g) => g.n));
  const faces = (rate) => (rate === undefined ? "" : `${rate}%`); // none on a day before the tariff
  const chip2 = (q) =>
    h(
      "button",
      {
        class: "rate2",
        type: "button",
        "data-tone": q.country === "US" ? "up" : core.rateTone(q.rate),
        onclick: (e) => {
          e.stopPropagation();
          act.pick(q.ids.length > 1 ? {kind: "group", ids: q.ids} : {kind: "site", id: q.ids[0]}, true);
        },
      },
      q.town,
      h("b", null, q.country === "US" ? "US" : faces(q.rate) || q.country),
    );
  const long = rows.some((p) => money(p.revenue.value, p.revenue.unit).length > 8) ? " is-long" : ""; // kroner
  const line = (p) => {
    const [named, how] = p.named.length
        ? [p.named, ""]
        : p.eu.length
          ? [p.eu, "EU record"]
          : p.asia.length
            ? [p.asia, "Asia or NZ"]
            : p.origin.length
              ? [[], ""]
              : [p.allowed, "allowed only"],
      most = how ? 1 : 2;
    return h(
      "div",
      {class: `usrow${long}`, role: "button", tabindex: 0, onclick: () => act.product(p.key, true)},
      h("span", {class: "medline-name", title: p.name}, p.name),
      h("span", {class: "num"}, money(p.revenue.value, p.revenue.unit), star(page, p.revenue)),
      h(
        "span",
        {class: "usrow-at"},
        named.slice(0, most).map(chip2),
        named.length > most && h("span", {class: "more-n"}, `+${named.length - most}`),
        !named.length &&
          p.origin.map((o) =>
            h(
              "span",
              {class: "rate2 is-flat", "data-tone": core.rateTone(o.rate)},
              o.name,
              h("b", null, faces(o.rate)),
            ),
          ),
        how && h("em", null, how),
      ),
    );
  };
  return [
    panel(
      "deal",
      {agreement: "No tariff for now", none: "No agreement found", before: "Not in force yet"}[tf.status] ||
        "Agreement not checked",
      null,
      [h("div", {class: "deal"}, deal ? term(page) : null, h("p", null, tf.summary, " ", grade), src)],
      {grow: 0, tone: deal ? "up" : "flag", cls: "is-tint"},
    ),
    tf.status !== "before" &&
      groups.length > 0 &&
      panel(
        "rates",
        deal ? "What would apply without it" : "What its plants face",
        "plants by country's rate",
        h(
          "div",
          {class: "rates"},
          groups.map((g) =>
            h(
              "div",
              {class: "ratebar", "data-tone": g.rate < 0 ? "up" : core.rateTone(g.rate)},
              h("b", null, g.rate < 0 ? "US" : `${g.rate}%`),
              h("span", {class: "bar1"}, h("i", {style: `width:${(100 * g.n) / most}%`})),
              h("span", {class: "num"}, String(g.n)),
              h(
                "small",
                null,
                g.rate < 0
                  ? "none: made in the US"
                  : [...g.at]
                      .sort((a, b) => b[1] - a[1])
                      .slice(0, 5)
                      .map(([c, n]) => (n > 1 ? `${c} ${n}` : c))
                      .join(", ") + (g.at.size > 5 ? ` +${g.at.size - 5}` : ""),
              ),
            ),
          ),
        ),
        {
          grow: 0,
          foot: h(
            "p",
            {class: "keys"},
            "The country's rate, not what a medicine pays. No value in the terminal includes it.",
          ),
        },
      ),
    rows.length > 0 &&
      panel(
        "us",
        "Where the US supply is made",
        starKey(),
        h(
          "div",
          {class: `usrow is-head${long}`},
          h("span", null, "Medicine"),
          h("span", {class: "is-end"}, `${(page.revenue.total || rows[0].revenue).year || ""} sales`),
          h("span", null, groups.some((g) => g.rate >= 0) ? "Plant, and the rate its country faces" : "Plant"),
        ),
        {
          grow: 6,
          rows: rows.map(line),
          foot:
            rows.some((p) => !p.named.length && !p.origin.length) &&
            h(
              "p",
              {class: "keys"},
              "EU, Asia or New Zealand (NZ) record, or allowed only: no US source names the plant.",
            ),
        },
      ),
    tf.rules.length > 0 &&
      panel("classes", "Other rates", "by kind of medicine or company", null, {
        grow: 2,
        shut: [1, "by kind of medicine or company"],
        rows: tf.rules
          .slice()
          .sort((a, b) => b.rate - a.rate)
          .map((r) => told(`${r.rate}%`, [r.label, r.note && h("small", null, r.note)], r)),
      }),
    ...(rows.length > 1 ? [] : spare(made(page, act))),
  ];
}
/** The agreement's life as a bar, with today on it. */
function term(page) {
  const t0 = Date.UTC(2026, 6, 31),
    t1 = Date.parse(page.tariff.until),
    now = Date.parse(page.as_of),
    at = Math.max(0, Math.min(1, (now - t0) / (t1 - t0)));
  return h(
    "div",
    {class: "term"},
    h(
      "div",
      {class: "term-bar"},
      h("i", {style: `width:${(100 * at).toFixed(1)}%`}),
      h("u", {style: `left:${(100 * at).toFixed(1)}%`}, h("span", null, "today")),
    ),
    h(
      "div",
      {class: "term-ends"},
      h("span", null, "31 Jul 2026", h("small", null, "tariffs began")),
      h("span", null, dateText(page.tariff.until), h("small", null, "agreement ends")),
    ),
  );
}

// ---- Being built

/** One project in full: when, how far, how much and what for. */
export function plan(p, act, here = false) {
  const [grade, src] = proof(p),
    due = core.brief(p.due_text || ""),
    whole = p.due_text && !(p.due && due.length < 24);
  return h(
    "div",
    {class: "plan"},
    h(
      p.site && !here ? "button" : "div",
      {
        class: "plan-in",
        type: p.site && !here ? "button" : null,
        onclick: p.site && !here ? () => act.pick({kind: "site", id: p.site}, true) : null,
      },
      h(
        "span",
        {class: "plan-top"},
        h("b", null, p.name),
        p.ahead &&
          h("em", {class: p.due ? null : "is-none"}, (whole ? core.dateText(p.due || "") : due) || "no date given"),
      ),
      h(
        "small",
        null,
        [
          !here && p.place,
          p.whose && `${core.whose(p.whose)} project`,
          p.status_text,
          p.amount && `${money(p.amount, p.currency)}${p.shared_name ? `, shared with ${p.shared_name}` : ""}`,
          p.jobs && `${p.jobs.toLocaleString("en-GB")} jobs`,
        ]
          .filter(Boolean)
          .join(" \u00b7 "),
      ),
      p.purpose && h("p", null, `${p.purpose}.`),
      whole && h("p", {class: "is-soft"}, p.due_text),
    ),
    grade || h("span"),
    src,
  );
}
function capacity(page, act) {
  const ahead = page.projects.filter((p) => p.ahead),
    leaving = page.projects.filter((p) => p.leaving),
    done = page.projects.filter((p) => !p.ahead && !p.leaving),
    y0 = Number(page.as_of.slice(0, 4));
  const yr = (iso) => {
    const [y, m] = iso.split("-").map(Number);
    return y + ((m || 12) - (m ? 0.5 : 0)) / 12;
  };
  const last = Math.max(y0 + 2, ...ahead.filter((p) => p.due).map((p) => Math.ceil(yr(p.due)))),
    now = yr(page.as_of.slice(0, 7)),
    from = y0,
    x = (v) => `${((100 * (v - from)) / (last - from)).toFixed(1)}%`;
  const years = Array.from({length: last - from + 1}, (_, i) => from + i);
  const row = (p) =>
    h(
      "button",
      {
        class: "build",
        type: "button",
        onclick: p.site ? () => act.pick({kind: "site", id: p.site}, true) : null,
        title: [p.name, p.status_text, p.due_text].filter(Boolean).join(". "),
      },
      h("span", {class: "build-name"}, h("b", null, p.name), h("small", null, p.place)),
      h("span", {class: "num"}, p.amount ? money(p.amount, p.currency) : core.MISSING),
      h(
        "span",
        {class: "num is-soft"},
        p.due ? (core.brief(p.due_text).length < 12 ? core.brief(p.due_text) : p.due.slice(0, 4)) : "no date",
      ),
      h(
        "span",
        {class: "gantt"},
        h("i", {
          class: `is-${core.PROJECT_FILL[p.status]}`,
          style: p.due
            ? `left:${x(now)};right:calc(100% - ${x(Math.max(now + 0.06, yr(p.due)))})`
            : `left:${x(now)};right:0`,
          "data-open": p.due ? null : "1",
        }),
      ),
    );
  const inner = years.slice(1, -1),
    every = Math.max(1, Math.ceil(inner.length / 3));
  if (ahead.length <= 3)
    return [
      ahead.length
        ? panel("ahead", "Not open yet", count(ahead.length, "project"), null, {
            grow: 0,
            least: ahead.length,
            rows: ahead.map((p) => plan(p, act)),
          })
        : panel("ahead", "Not open yet", null, h("p", {class: "say"}, "No project is on file that has not opened."), {
            grow: 0,
          }),
      ...past(page, leaving, done, act, true),
      ...(made(page, act)
        ? spare(made(page, act))
        : digest(page).medicines.some((m) => m.verdict !== "none")
          ? [chainPanel(page, act, 6)]
          : []),
    ];
  return [
    panel(
      "ahead",
      "Not open yet",
      `${count(ahead.length, "project")}, soonest first`,
      h(
        "div",
        {class: "build is-head"},
        h("span", null, "Project"),
        h("span", {class: "num"}, "Cost"),
        h("span", {class: "num"}, "Due"),
        h(
          "span",
          {class: "gantt"},
          inner.filter((y, i) => i % every === 0).map((y) => h("em", {style: `left:${x(y)}`}, String(y))),
        ),
      ),
      {
        grow: Math.min(12, ahead.length) + 2,
        least: ahead.length,
        rows: ahead.map(row),
        foot: h(
          "p",
          {class: "keys"},
          pair(h("i", {class: "k-plan"}), "announced"),
          pair(h("i", {class: "k-half"}), "being built"),
          pair(h("i", {class: "k-solid"}), "built or approved"),
        ),
      },
    ),
    ...past(page, leaving, done, act, false),
  ];
}
/** What is on its way out and what has opened or been dropped, in full where there is room for it. Then
 * what other companies have in hand at the plants this one uses, which gives way to all of that. */
function past(page, leaving, done, act, whole) {
  const theirs = page.sites.flatMap((x) => x.projects.filter((p) => p.whose));
  const line = (p) =>
    h(
      "button",
      {
        class: "doneline",
        type: "button",
        onclick: p.site ? () => act.pick({kind: "site", id: p.site}, true) : null,
      },
      h("b", null, p.name),
      h(
        "small",
        null,
        [p.whose && core.whose(p.whose), p.status_text, p.amount && money(p.amount, p.currency), core.brief(p.due_text)]
          .filter(Boolean)
          .join(" \u00b7 "),
      ),
    );
  const group = (key, title, rows) =>
    rows.length > 0 &&
    panel(key, title, null, null, {
      grow: whole ? 0 : Math.min(5, rows.length) + 0.8,
      least: whole ? 1 : 0,
      rows: rows.map((p) => (whole ? plan(p, act) : line(p))),
    });
  return [
    group("leaving", "Closing or being sold", leaving),
    group("done", "Opened or dropped", done),
    theirs.length > 0 &&
      panel("theirs", "Other companies\u2019 projects", "at plants it uses", null, {
        grow: 0,
        least: 1,
        shut: [1, `${theirs.length} at plants it uses`],
        rows: theirs.map(line),
      }),
  ];
}

// ---- China

function china(page, act) {
  const c = page.china,
    sites = chinaSites(page),
    rows = chinaTrials(page),
    only = new Set(c.only),
    peers = page.peers ? page.peers.rows : [],
    like = {sales: peers.find((r) => r.id === "cn_sales"), trials: peers.find((r) => r.id === "cn_tests")};
  const ties = page.countries.filter((x) => x.code === core.CHINA),
    tariff = sites.some((x) => x.built) && tariffOn(core.CHINA, "China");
  const links = (x) => x.links.filter((l) => l.mine && l.counted);
  const does = (x) => {
    const made = [...new Set(links(x).map((l) => l.product))],
      to = new Set(links(x).flatMap((l) => l.market));
    if (made.length)
      return `makes ${list(made)}${to.size && !to.has("US") && !to.has("World") ? ", not for the US on record" : ""}`;
    return [
      core.typeText(x).toLowerCase().replace("r&d", "R&D"),
      x.status !== "operating" && x.status_text.toLowerCase(),
    ]
      .filter(Boolean)
      .join(", ");
  };
  const rules = [...page.rules.map((r) => told(r.title, r.text, r)), tariff].filter(Boolean),
    more = rules.length - 1;
  return [
    panel(
      "rests",
      "What rests on China",
      like.sales || like.trials ? `the mainland. Dots: other ${page.peers.kind}` : "the mainland",
      h(
        "div",
        {class: "rests"},
        c.bars.map((b) => {
          const [grade, src] = proof(b);
          return h(
            "div",
            {class: "stake2", title: b.note || null},
            h("span", null, b.label),
            h("b", null, b.share === null ? core.MISSING : [b.about && "~", tight(b.share)]),
            h("span", {class: "bar1"}, b.share > 0 && h("i", {style: `width:${(100 * b.share).toFixed(1)}%`})),
            h("em", null, b.text),
            grade || h("span"),
            h("div", {class: "stake2-like"}, like[b.key] && strip(page, like[b.key])),
            src,
          );
        }),
      ),
      {grow: 0},
    ),
    ties.length > 0 &&
      panel("ties", "Suppliers, partners and approvals", null, null, {
        grow: Math.min(4, ties.length) + 1,
        least: 1,
        rows: ties.map((x) => told(x.product || "Company", x.text, x)),
      }),
    sites.length > 0 &&
      panel("there", "Its places there", count(sites.length, "site"), null, {
        grow: Math.min(6, sites.length) + 1,
        rows: sites.map((x) =>
          h(
            "button",
            {class: "ownrow is-two", type: "button", title: does(x), onclick: pick(act, x)},
            h("b", null, x.name),
            h("small", null, does(x)),
          ),
        ),
      }),
    rows.length > 0 &&
      panel(
        "only",
        `${c.late ? "Late trials" : "Trials"} that lean on China`,
        only.size > 0 && `${only.size} run${only.size === 1 ? "s" : ""} nowhere else`,
        null,
        {
          grow: Math.min(8, rows.length) + 1,
          rows: rows.map((r) =>
            h(
              "button",
              {class: "leanline", type: "button", title: r.title, onclick: () => act.trial(r.id)},
              h("b", null, t.called(r)),
              h("small", null, t.medicineOf(page, r)),
              h("span", {class: "bar1"}, h("i", {style: `width:${100 * t.share(r, core.CHINA)}%`})),
              h("span", {class: "num"}, tight(t.share(r, core.CHINA))),
            ),
          ),
        },
      ),
    !sites.length &&
      !rows.length &&
      !ties.length &&
      panel(
        "none",
        "Nothing else on file",
        null,
        h("p", {class: "say"}, "No plant, office, supplier or trial of its own is on file in mainland China."),
        {grow: 0},
      ),
    panel("rules", "US rules", null, null, {
      grow: 2,
      rows: rules,
      shut: page.rules.length > 0 && [1, `${page.rules[0].title}${more ? ` and ${more} more` : ""}`],
    }),
  ];
}
