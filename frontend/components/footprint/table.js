/**
 * table.js: every site, trial or place in the view as rows, in the space the map holds. The same
 * choices apply, a heading sorts, and a row opens its fact sheet.
 */

import * as core from "./core.js";
import * as people from "./people.js";
import * as trials from "./trials.js";
import {h, fill, chip, icon, shapeMark} from "./dom.js";

export function renderTable(host, page, s, sort, act) {
  const top = host.scrollTop;
  const places = s.view === "people" ? people.table(page, sort) : null;
  const of = s.view === "trials"
    ? {columns: trials.COLUMNS, rows: trials.table(page, s, sort), line: test, all: trials.under(page, s).length, noun: "trial"}
    : places ? {columns: people.columns(page), rows: places, line: (r) => place(page, r, s, act), all: places.length, noun: "place"}
    : {columns: core.COLUMNS, rows: core.table(page, s, sort), line: site, all: page.sites.length, noun: "site"};
  const by = (c) => h("button", {type: "button", class: sort && sort.by === c.id ? "is-on" : null, onclick: () => act.sort(next(c, sort))},
    c.label, sort && sort.by === c.id && h("span", {class: sort.down ? "sort is-down" : "sort"}, icon("down")));
  const heading = (c) => h("th", {scope: "col", class: c.num ? "is-num" : null, "aria-sort": sort && [c, c.then].some((x) => x && x.id === sort.by) ? (sort.down ? "descending" : "ascending") : null},
    by(c), c.then && h("div", null, by(c.then)));
  fill(host, h("table", {class: of.noun === "site" ? "sites" : `sites is-${of.noun}s`},
    h("caption", null, `${core.count(of.rows.length, of.noun)}${of.rows.length < of.all ? ` of ${of.all.toLocaleString("en-GB")}` : ""}`),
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

function site(r, s, act) {
  const on = s.at && s.at.kind === "site" && s.at.id === r.id;
  const p = r.project, type = core.TYPES.find((t) => t.id === r.types[0]);
  return h("tr", {class: on ? "is-on" : null, "data-id": r.id, onclick: () => act.pick({kind: "site", id: r.id})},
    h("th", {scope: "row"}, h("div", {class: "site-cell"}, type && shapeMark(type.shape, r.sales ? "up" : "muted", Boolean(r.sales)),
      h("div", null, h("button", {type: "button", "aria-pressed": String(Boolean(on))}, r.name), h("div", {class: "soft"}, r.type)))),
    h("td", null, two(r.country, r.town !== r.country && r.town)),
    h("td", {class: "is-list", title: r.products.length > 3 ? r.products.join(", ") : null}, r.products.length
      ? r.products.slice(0, 3).join(", ") + (r.products.length > 3 ? ` +${r.products.length - 3}` : "") : none()),
    h("td", {class: "is-num"}, r.sales ? Math.round(r.sales / 1e6).toLocaleString("en-GB") : none()),
    h("td", null, r.fda ? h("div", {class: "fda-cell"}, chip(r.fda, 14), h("div", null, two(r.fda.label, r.fda.when && core.dateText(r.fda.when)))) : none()),
    h("td", {class: "is-num"}, r.rate === null ? none() : h("span", {class: "rate", "data-tone": core.rateTone(r.rate)}, `${r.rate}%`)),
    h("td", null, p ? two(p.status, [p.amount ? core.money(p.amount, p.currency) : "", core.dateText(p.due)].filter(Boolean).join(", ")) : none()),
    h("td", null, h("span", {class: `grade is-${r.rating} is-still`}, r.rating)));
}
