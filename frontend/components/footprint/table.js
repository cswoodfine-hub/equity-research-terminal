/**
 * table.js: every site, trial or place in the view as rows, in the space the map holds. The same
 * choices apply, a heading sorts, and a row opens its fact sheet.
 */

import * as core from "./core.js";
import * as people from "./people.js";
import * as trials from "./trials.js";
import {chainTable} from "./chain_view.js";
import {placeOf} from "./digest.js";
import {h, fill, chip, icon, shapeMark} from "./dom.js";
import {asideShort} from "./panels.js";

/** How the width is shared, because the names want most of it and a rating wants none. */
const WIDTHS = ["22.5%", "10%", "18.5%", "12.5%", "11%", "9%", "11.5%", "5%"];

export function renderTable(host, page, s, sort, act) {
  const top = host.scrollTop;
  if (s.view === "chain") { fill(host, chainTable(page, s, act)); host.scrollTop = top; return; }
  const places = s.view === "people" ? people.table(page, sort) : null;
  const of = s.view === "trials"
    ? {columns: trials.COLUMNS, rows: trials.table(page, s, sort), line: test, all: trials.under(page, s).length, noun: "trial"}
    : places ? {columns: people.columns(page), rows: places, line: (r) => place(page, r, s, act), all: places.length, noun: "place"}
    : {columns: core.COLUMNS, rows: core.table(page, s, sort), line: (r) => site(page, r, s, act), all: page.sites.length, noun: "site"};
  const named = (c) => (c.id === "rate" && page.tariff.status === "agreement" ? "No-deal rate" : c.label);
  const by = (c) => h("button", {type: "button", class: sort && sort.by === c.id ? "is-on" : null, onclick: () => act.sort(next(c, sort))},
    named(c), sort && sort.by === c.id && h("span", {class: sort.down ? "sort is-down" : "sort"}, icon("down")));
  const heading = (c) => h("th", {scope: "col", class: c.num ? "is-num" : null, "aria-sort": sort && [c, c.then].some((x) => x && x.id === sort.by) ? (sort.down ? "descending" : "ascending") : null},
    by(c), c.then && h("div", null, by(c.then)));
  fill(host, h("table", {class: of.noun === "site" ? "sites is-dense" : `sites is-${of.noun}s`},
    h("caption", null, `${core.count(of.rows.length, of.noun)}${of.rows.length < of.all ? ` of ${of.all.toLocaleString("en-GB")}` : ""}`),
    of.noun === "site" && h("colgroup", null, WIDTHS.map((w) => h("col", {style: `width:${w}`}))),
    h("thead", null, h("tr", null, of.columns.map(heading))),
    h("tbody", null, of.rows.map((r) => of.line(r, s, act)))));
  host.scrollTop = top;
}

/** A first click sorts figures from the top and words from A, and a second turns it round. */
const TOP_FIRST = new Set(["fda", "products", "top"]);
function next(column, sort) {
  const first = Boolean(column.num) || TOP_FIRST.has(column.id);
  return {by: column.id, down: sort && sort.by === column.id ? !sort.down : first};
}
const none = () => h("span", {class: "none"}, core.MISSING);
const two = (first, second) => [h("div", null, first), second && h("div", {class: "soft"}, second)];
const figure = (n) => h("td", {class: "is-num"}, n === null || n === undefined ? none() : n.toLocaleString("en-GB"));

function test(r, s, act) {
  const on = Boolean(s.at && s.at.kind === "trial" && s.at.id === r.id);
  return h("tr", {class: on ? "is-on" : null, "data-id": r.id, title: r.title, onclick: () => act.trial(r.id, false)},
    h("th", {scope: "row"}, h("button", {type: "button", class: "is-line", "aria-pressed": String(on)}, r.name),
      h("div", {class: "soft is-line"}, [r.medicine, r.partner && `run by ${r.partner}`].filter(Boolean).join(", ") || core.MISSING)),
    h("td", null, two(r.phase, trials.stateLabel(r.state))), figure(r.patients), figure(r.sites),
    h("td", {class: "is-num"}, r.us === null ? none() : r.us ? core.tight(r.us) : "None"),
    h("td", null, r.top ? `${r.top.name} ${core.tight(r.top.share)}` : none()), h("td", null, r.reads === core.MISSING ? none() : r.reads));
}

/** A country or a region on one line, with its share beside each figure. */
function place(page, r, s, act) {
  const on = Boolean(s.at) && s.at.kind === r.at.kind && (s.at.code || s.at.id) === (r.at.code || r.at.id);
  const cell = (row) => h("td", {class: "is-num"}, !row ? none() : [(row.what === "sales" ? Math.round(row.value / 1e6) : row.value).toLocaleString("en-GB"), h("span", {class: "of"}, core.tight(row.share))]);
  return h("tr", {class: on ? "is-on" : null, "data-id": r.id, onclick: () => act.pick(r.at)},
    h("th", {scope: "row"}, h("button", {type: "button", "aria-pressed": String(on)}, r.name), r.more && h("span", {class: "soft more"}, r.more)),
    people.split(page).map((m) => cell(r.figures[m.key])), figure(r.sites), figure(r.trials));
}

/** A site on one line: what it is, what uses it as a share of sales, and what is known of it. */
function site(page, r, s, act) {
  const x = core.siteOf(page, r.id), on = s.at && s.at.kind === "site" && s.at.id === r.id, p = r.project;
  const type = core.TYPES.find((t) => t.id === r.types[0]), share = core.stakeOf(x, s.sure).share, made = r.products;
  const who = x.group === "own" ? "own" : x.group ? x.operator : core.typeText(x).toLowerCase().replace("r&d", "R&D");
  const line = (words, title) => h("td", {class: "is-cut", title: title || null}, words);
  const sold = share ? [h("span", {class: "bar1"}, h("i", {style: `width:${Math.max(2, share * 100)}%`})), h("b", {class: "num"}, core.tight(share))]
    : r.sales && [h("small", null, asideShort(page, x.revenue.others[0])), h("b", {class: "num"}, core.money(r.sales, page.revenue.total ? page.revenue.total.unit : "USD"))];
  return h("tr", {class: on ? "is-on" : null, "data-id": r.id, onclick: () => act.pick({kind: "site", id: r.id})},
    h("th", {scope: "row", title: r.name}, h("div", {class: "one-line"}, type && shapeMark(type.shape, core.serious(page, x) ? "down" : r.sales ? "up" : "muted", Boolean(r.sales)),
      h("button", {type: "button", "aria-pressed": String(Boolean(on))}, x.group ? placeOf(page, x) : r.name), h("small", null, who))),
    line(r.country), line(made.length ? core.list(made.length > 3 ? [...made.slice(0, 2), `${made.length - 2} more`] : made) : none(), made.join(", ")),
    h("td", null, sold ? h("div", {class: "share-cell"}, sold) : none()),
    h("td", null, r.fda ? h("div", {class: "one-line"}, chip(r.fda, 13), h("span", null, r.fda.when ? core.dateText(r.fda.when) : r.fda.label)) : none()),
    h("td", {class: "is-num"}, r.rate === null ? none() : h("span", {class: "rate", "data-tone": core.rateTone(r.rate)}, `${r.rate}%`)),
    line(p ? [p.whose ? core.whose(p.whose) : p.amount ? core.money(p.amount, p.currency) : p.status, (p.due || "").slice(0, 4)].filter(Boolean).join(", ") : none(),
      p ? `${p.whose ? `${core.whose(p.whose)} project. ` : ""}${p.name}: ${p.status}` : null),
    h("td", null, h("span", {class: `grade is-${r.rating} is-still`}, r.rating)));
}
