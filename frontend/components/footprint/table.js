/**
 * table.js: every site in the view as rows, in the space the map holds. The same filters
 * apply, a heading sorts, and a row opens the site's fact sheet.
 */

import * as core from "./core.js";
import {h, fill, chip, icon, shapeMark} from "./dom.js";

export function renderTable(host, page, s, sort, act) {
  const rows = core.table(page, s, sort);
  const top = host.scrollTop;
  const heading = (c) => {
    const on = sort && sort.by === c.id;
    return h("th", {scope: "col", class: c.num ? "is-num" : null, "aria-sort": on ? (sort.down ? "descending" : "ascending") : null},
      h("button", {type: "button", onclick: () => act.sort(next(c, sort))}, c.label, on && h("span", {class: sort.down ? "sort is-down" : "sort"}, icon("down"))));
  };
  fill(host, h("table", {class: "sites"},
    h("caption", null, `${core.count(rows.length, "site")}${rows.length < page.sites.length ? ` of ${page.sites.length}` : ""}`),
    h("thead", null, h("tr", null, core.COLUMNS.map(heading))),
    h("tbody", null, rows.map((r) => line(r, s, act)))));
  host.scrollTop = top;
}

/** A first click sorts figures from the top and words from A, and a second turns it round. */
function next(column, sort) {
  const first = Boolean(column.num) || column.id === "fda" || column.id === "products";
  return {by: column.id, down: sort && sort.by === column.id ? !sort.down : first};
}

function line(r, s, act) {
  const on = s.at && s.at.kind === "site" && s.at.id === r.id;
  const none = () => h("span", {class: "none"}, core.MISSING);
  const p = r.project, type = core.TYPES.find((t) => t.id === r.types[0]);
  const two = (first, second) => [h("div", null, first), second && h("div", {class: "soft"}, second)];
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
