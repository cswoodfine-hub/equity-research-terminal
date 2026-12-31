/**
 * notes.js: what stands under every view and opens over it: what the company has said since its
 * records were read, what is not known, and how to read the tab.
 */
import * as core from "./core.js";
import {h} from "./dom.js";
import {dated, fact, opens, outside, quiet} from "./pieces.js";

const {count, dateText} = core;
// Three registers ask for these words beside their facts.
const LICENSED = {
  "tfda-licences": [
    "Open Government Data License, version 1.0",
    "https://data.gov.tw/en/license",
    (on) => `Taiwan Food and Drug Administration, list of medicine licences, read ${on}, under the `,
  ],
  "hsa-products": [
    "Singapore Open Data Licence version 1.0",
    "https://data.gov.sg/open-data-licence",
    (on) =>
      `Contains information from the listing of registered therapeutic products accessed on ${on} from the Health Sciences Authority, made available under the terms of the `,
  ],
  "medsafe-products": [
    "Medsafe site's terms",
    "https://www.medsafe.govt.nz/other/siteinfo.asp",
    (on) => `Medsafe, New Zealand (medsafe.govt.nz), product details read ${on}. Crown copyright, credited under the `,
  ],
};
const ask = (label, title, kids) => opens({class: "ask", title}, label, () => [h("h3", {class: "cap"}, title), kids()]);
const points = (some) =>
  h(
    "ul",
    {class: "gaps"},
    some.filter(Boolean).map((text) => h("li", null, text)),
  );

function newer({since, count: n, rows, more}) {
  return ask(count(n, "newer item"), "Newer than these records", () => [
    quiet(`Said or due since they were read on ${dateText(since)}, and not in them yet.`),
    rows.map((r) =>
      dated(dateText(r.date), [
        r.url ? outside(r.url, r.title) : r.title,
        r.said.map((text) => h("span", {class: "dated-more"}, text)),
      ]),
    ),
    more > 0 && quiet(`And ${more} more.`),
  ]);
}
const licences = (page) =>
  Object.entries(LICENSED)
    .filter(([id]) => page.sources[id])
    .map(([id, [name, href, says]]) => [says(dateText(page.sources[id].retrieved)), outside(href, name), "."]);
function how(page) {
  const {on, note} = page.researched || {};
  return ask("How to read this", "How to read this tab", () => [
    points([
      ...page.limits,
      `Ratings. ${Object.entries(page.ratings)
        .map(([k, v]) => `${k}: ${v}.`)
        .join(" ")}`,
      on && `Researched ${dateText(on)}. ${note}.`,
      ...licences(page),
    ]),
    page.counts.map((c) => {
      const more = [c.as_of && `At ${dateText(c.as_of)}.`, c.note].filter(Boolean).join(" ");
      return fact(c.what, [c.stated, more && h("span", {class: "dated-more"}, more)], c);
    }),
  ]);
}

/** The buttons, each with the box it opens. */
export const notes = (page) => [
  page.newer && newer(page.newer),
  page.gaps.length > 0 && ask(`${page.gaps.length} not known`, "Not known", () => points(page.gaps)),
  how(page),
];
