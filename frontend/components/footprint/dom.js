/**
 * dom.js: the few helpers every part of the frame builds its elements with. Text only ever
 * goes in as text, so nothing in a register or a source title can become markup.
 */

const SVG = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "g", "path", "circle", "rect", "text", "tspan", "line", "defs",
  "linearGradient", "stop"]);

/** An element from a tag, its attributes and its children. A function under "on..." listens,
 * and null, undefined or false leave an attribute or a child out. */
export function h(tag, attrs, ...kids) {
  const el = SVG_TAGS.has(tag) ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.setAttribute("class", v);
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  add(el, kids);
  return el;
}
export function add(el, kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false || kid === "") continue;
    el.appendChild(typeof kid === "object" ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
export function fill(el, ...kids) { el.textContent = ""; return add(el, kids); }

// The mark shapes, drawn for a radius about the origin. Each covers about the area of the
// circle, so the shapes compare fairly at one figure.
const round = (n) => Math.round(n * 100) / 100;
const poly = (points) => `M${points.map((p) => p.map(round).join(" ")).join("L")}Z`;
export function outline(shape, r) {
  if (shape === "diamond") { const a = r * 1.25; return poly([[0, -a], [a, 0], [0, a], [-a, 0]]); }
  if (shape === "triangle") { const a = r * 1.35; return poly([[0, -a], [a * 0.95, a * 0.72], [-a * 0.95, a * 0.72]]); }
  if (shape === "square") { const a = r * 0.89; return poly([[-a, -a], [a, -a], [a, a], [-a, a]]); }
  if (shape === "bar") { const a = r * 1.2, b = r * 0.6; return poly([[-a, -b], [a, -b], [a, b], [-a, b]]); }
  if (shape === "plus") { const a = r * 1.1, b = r * 0.4; return poly([[-b, -a], [b, -a], [b, -b], [a, -b], [a, b], [b, b], [b, a], [-b, a], [-b, b], [-a, b], [-a, -b], [-b, -b]]); }
  const a = round(r);
  return `M${-a} 0A${a} ${a} 0 1 1 ${a} 0A${a} ${a} 0 1 1 ${-a} 0Z`;
}
export const GLYPHS = {
  check: "M-3.4 0.2L-1 2.7L3.6-2.6", dash: "M-3.2 0H3.2", bang: "M0-3.9V0.9M0 3.4V3.6",
  query: "M-2-1.8C-2-4.4 2.2-4.4 2.2-1.8C2.2-0.2 0-0.2 0 1.2M0 3.5V3.7",
};

/** A result as the map draws it, small enough to sit in a line of text. */
export function chip(state, size) {
  const px = size || 16;
  return h("svg", {class: "chip", width: px, height: px, viewBox: "-8 -8 16 16", "aria-hidden": "true", "data-tone": state.tone},
    h("path", {class: state.tone === "muted" ? "chip-body is-hollow" : "chip-body", d: outline("circle", 7)}),
    h("path", {class: state.tone === "muted" ? "chip-glyph is-hollow" : "chip-glyph", d: GLYPHS[state.glyph]}));
}
/** A site's shape, for a legend or a list. */
export function shapeMark(shape, tone, filled) {
  return h("svg", {class: "shape", width: 14, height: 14, viewBox: "-7 -7 14 14", "aria-hidden": "true", "data-tone": tone},
    h("path", {class: filled ? "shape-body" : "shape-body is-hollow", d: outline(shape, 5)}));
}
const ICONS = {
  close: "M3 3L11 11M11 3L3 11", plus: "M7 2.5V11.5M2.5 7H11.5", minus: "M2.5 7H11.5",
  home: "M2.5 7L7 2.8L11.5 7M4 6.2V11.2H10V6.2", out: "M5 3H11V9M11 3L3.5 10.5", back: "M8.5 3L4.5 7L8.5 11",
  down: "M3.5 5.5L7 9L10.5 5.5", filter: "M1.5 3.5H12.5M3.7 7H10.3M5.8 10.5H8.2",
};
export function icon(name) {
  return h("svg", {class: "icon", width: 14, height: 14, viewBox: "0 0 14 14", "aria-hidden": "true"},
    h("path", {d: ICONS[name]}));
}
