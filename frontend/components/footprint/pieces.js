/**
 * pieces.js: what every panel of the fact sheet is built from: its heading, a labelled fact, a
 * dated line, a row to click, and the rating that opens the sources behind any of them.
 */

import * as core from "./core.js";
import {h, add, shapeMark, icon} from "./dom.js";

const {dateText, money, count, tight} = core;

export const cap = (text, note) => h("h3", {class: "cap"}, text, note && h("span", {class: "cap-note"}, note));
export const quiet = (...text) => h("p", {class: "quiet"}, text);
export function section(title, ...kids) {
  const body = kids.flat(Infinity).filter(Boolean);
  return body.length ? h("section", {class: "part"}, typeof title === "string" ? cap(title) : title, body) : null;
}
/** The heading of a panel about one thing: its name, where it is and its rating. ``act`` gives it
 * a way out: back to what the reader came from, or closed, which is the view's own panels. */
export function head(title, line, act, grade) {
  const back = act && act.hasTrail(), way = back ? "Back" : "Close";
  return h("header", {class: "head"},
    act && h("button", {class: "icon-btn", type: "button", title: way, "aria-label": way, onclick: back ? act.back : act.close}, icon(back ? "back" : "close")),
    h("div", null, h("h1", {tabindex: -1}, title), line && h("p", null, line)), grade);
}
/** One figure in a box, with what it is and what it is of. */
export const mini = (tone, name, figure, line) => h("div", {class: "mini", "data-tone": tone},
  h("span", null, name), h("b", {class: String(figure).length > 6 ? "is-long" : null}, figure), h("small", null, line));

let page_ = null;                   // the payload being drawn, for the sources every fact reads
export const read = (page) => { page_ = page; };
let serial = 0;
/** A button and the box it opens over the page, so that opening one moves nothing else. A click
 * elsewhere or Escape shuts it. ``kids`` is called the first time, so a box nobody opens costs
 * nothing. */
export function opens(attrs, label, kids) {
  serial += 1;
  const id = `over-${serial}`;
  const box = h("div", {class: "sources", id, popover: "auto"});
  const button = h("button", {...attrs, type: "button", popovertarget: id, "aria-expanded": "false"}, label);
  box.addEventListener("beforetoggle", (e) => {
    const open = e.newState === "open";
    button.setAttribute("aria-expanded", String(open));
    if (!open) return;
    if (!box.childNodes.length) add(box, kids());
    beside(box, button.getBoundingClientRect());
  });
  return [button, box];
}
const EDGE = 8, WIDE = 380;
/** Put a box under a button, or over it where there is more room there, and inside the frame. */
function beside(box, at) {
  const W = window.innerWidth, H = window.innerHeight, wide = Math.min(WIDE, W - 2 * EDGE), under = H - at.bottom >= Math.min(260, at.top);
  box.style.cssText = [`width:${wide}px`, `left:${Math.round(Math.max(EDGE, Math.min(W - wide - EDGE, at.right - wide)))}px`,
    under ? `top:${Math.round(at.bottom + 4)}px` : `bottom:${Math.round(H - at.top + 4)}px`,
    `max-height:${Math.round((under ? H - at.bottom : at.top) - 4 - EDGE)}px`].join(";");
}
/** A fact's rating as a button, and the sources it opens. */
export function proof(item) {
  if (!item || !item.rating) return [null, null];
  const n = count(item.evidence.length, "source");
  return opens({class: `grade is-${item.rating}`, "aria-label": `Rated ${item.rating}. ${n}`, title: `${item.rating}: ${page_.ratings[item.rating]}. ${n}`},
    item.rating, () => [h("p", {class: "source-top"}, h("b", null, item.rating), page_.ratings[item.rating]), item.evidence.map(source)]);
}
/** A link that leaves the terminal. */
export const outside = (url, text) => h("a", {class: "outside", href: url, target: "_blank", rel: "noopener noreferrer"}, text, icon("out"));
function source(e) {
  const from = page_.sources[e.source];
  return h("div", {class: "source"},
    h("div", {class: "source-line"}, h("span", {class: `kind is-${e.mark}`}, core.MARKS[e.mark]),
      outside(from.url, from.title)),
    h("div", {class: "source-by"}, [from.publisher, from.standing === "living" ? `kept up to date, read ${dateText(from.retrieved)}` : dateText(from.dated),
      from.standing !== "living" && `read ${dateText(from.retrieved)}`].filter(Boolean).join(" \u00b7 ")),
    e.quote && h("blockquote", null, `\u201c${e.quote}\u201d`),
    e.note && h("div", {class: "source-by"}, e.note));
}
/** A labelled fact with its rating at the end of the line. */
export function fact(label, value, item) {
  const [button, box] = proof(item);
  return h("div", {class: "fact"}, h("div", {class: "fact-row"}, h("span", {class: "fact-label"}, label), h("span", {class: "fact-value"}, value), button), box);
}
/** Something that happened or is due: its day, what it was, and its rating. */
export function dated(when, title, detail, item, mark, go) {
  const [button, box] = proof(item);
  const text = go ? h("button", {class: "link", type: "button", onclick: go}, title) : title;
  return h("div", {class: "dated"}, h("div", {class: "dated-row"}, h("span", {class: "dated-when"}, when), h("span", {class: "dated-what"}, mark, h("span", null, text, detail && h("span", {class: "dated-more"}, detail))), button), box);
}
export const badge = (kind) => h("span", {class: "badge-tag", "data-tone": core.BADGES[kind].tone}, core.BADGES[kind].letter);
/** A site as a line to click, with the mark it has on the key plants map. */
export function siteRow(x, figure, act, note) {
  const mark = core.markOf(page_, x, core.start(), core.largest(page_));
  return h("button", {class: "row", type: "button", onclick: () => act.pick({kind: "site", id: x.id}, true)},
    shapeMark(mark.shape, mark.tone, mark.fill === "solid"),
    h("span", {class: "row-main"}, h("span", {class: "row-name"}, x.name), h("span", {class: "row-sub"}, note || x.place)),
    h("span", {class: "row-figure"}, figure));
}
/** The terminal's own value for a product, where the last valuation holds one. */
export function worth(id) {
  const v = page_.values.rows[String(id)];
  return v ? money(v.value, page_.values.unit) : null;
}
/** Which tariff a medicine made in one country meets, and whether the company is let off it. */
export function tariffOn(code, place) {
  const r = page_.tariff.countries[code], deal = page_.tariff.status === "agreement";
  if (!r) return null;
  return fact("US tariff", [code === "US" ? "Made in the US, so none" : `${r.rate}% on a patented medicine made in ${place}`,
    deal && code !== "US" && h("span", {class: "dated-more"}, `${core.whose(page_.name)} own agreement sets it to nothing until ${dateText(page_.tariff.until)}`)], r);
}
/** A share of a whole on one line: what, how much of it, the figure and the percent. ``full``
 * is the share that fills the bar. A line that opens something is a button. */
export function shareRow(name, share, figure, full, go, cls = "") {
  const as = `share ${cls}`.trim(), kids = [h("span", {class: "share-name"}, name), h("span", {class: "share-bar", "aria-hidden": "true"}, share > 0 && h("i", {style: `width:${Math.max(1, 100 * share / (full || 1)).toFixed(1)}%`})),
    h("span", {class: "share-n num"}, figure), h("span", {class: "share-p num"}, tight(share))];
  return go ? h("button", {class: as, type: "button", onclick: go}, kids) : h("div", {class: as}, kids);
}
