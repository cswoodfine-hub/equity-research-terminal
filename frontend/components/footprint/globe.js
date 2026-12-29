/**
 * globe.js: the map. One view, {lon, lat, k, mode}, drawn as a globe or flat: land, borders and
 * the towns with trial sites on a canvas, and the company's own sites as marks above it that a
 * keyboard can reach. d3-geo and topojson-client are globals from ./vendor.
 *
 * The outlines are Natural Earth's at two sizes: the coarse one while the map moves and the
 * fine one once it rests, cut to what is in sight so that a close view stays quick.
 */

import * as core from "./core.js";
import {h, fill, outline, GLYPHS} from "./dom.js";
import {sizer} from "./trials.js";

const RAD = Math.PI / 180;
const NEAREST = 40;                 // the closest zoom: about a town
const PARTING = 14;                 // as close as a click goes to pull a group apart
const REST_MS = 140;                // still for this long is at rest
const WAY_UP = 80;                  // the poles stay off centre, so north is always up
const TOWNS = 2.6;                  // from this close, towns with trial sites go by name
const REACH = 8;                    // how near a pointer has to be to a small dot
const PLAIN = 40;                   // up to this many towns, a country's name stands clear of every one

/** Two colours mixed, as #rrggbb. */
function mix(a, b, t) {
  const parts = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const x = parts(a), y = parts(b);
  return `#${x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("")}`;
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - ((-2 * t + 2) ** 3) / 2);
const near = (lon) => ((lon + 540) % 360) - 180;

export function mountMap(host, hooks) {
  const canvas = h("canvas", {class: "map-land", "aria-hidden": "true"});
  const layer = h("svg", {class: "map-marks"});
  const names = h("g", {class: "map-names", "aria-hidden": "true"});
  const spots = h("g", {class: "map-spots"});
  layer.append(h("defs", null, ...["up", "muted"].map((tone) => h("linearGradient", {id: `half-${tone}`, x1: 0, y1: 1, x2: 0, y2: 0},
    h("stop", {offset: "50%", style: `stop-color:var(--${tone})`}), h("stop", {offset: "50%", style: "stop-color:var(--ground)"})))), names, spots);
  host.append(canvas, layer);
  const ctx = canvas.getContext("2d");

  let W = 0, H = 0, ratio = 1;
  let at = {lon: -30, lat: 25, k: 1, mode: "globe"};
  let model = null, sets = [], sides = new Map(), corners = new Map(), nodes = new Map();
  let coarse = null, fine = null, states = null, colours = null, hatch = null;
  let early = false;                // opened before the outlines came, on the marks alone
  let moving = false, resting = 0, frame = 0, flight = 0;
  let lights = [], over = null;     // the lit towns in sight and where they stand, and the one under the pointer

  // ---- Outlines

  function shapes(topo) {
    return {land: topojson.merge(topo, topo.objects.countries.geometries),
      borders: topojson.mesh(topo, topo.objects.countries, (a, b) => a !== b),
      countries: topojson.feature(topo, topo.objects.countries).features};
  }
  const read = (name) => fetch(`./vendor/${name}.json`).then((r) => { if (!r.ok) throw new Error(name); return r.json(); });
  read("countries-110m").then((t) => { coarse = shapes(t); if (early) { early = false; Object.assign(at, opens()); } draw(); }).catch(() => hooks.failed());
  read("countries-50m").then((t) => { fine = shapes(t); draw(); }).catch(() => {});
  read("states-10m").then((t) => { states = topojson.mesh(t, t.objects.states, (a, b) => a !== b); draw(); }).catch(() => {});

  function readColours() {
    const css = getComputedStyle(document.documentElement);
    const t = (name) => css.getPropertyValue(`--${name}`).trim();
    const [ground, panel, faint, rule, strong, muted] = ["ground", "panel", "rule-faint", "rule", "rule-strong", "muted"].map(t);
    colours = {ground, sea: mix(ground, panel, 0.9), grid: mix(ground, faint, 0.9), land: mix(panel, strong, 0.45),
      lit: mix(rule, strong, 1), border: mix(ground, panel, 0.55), coast: mix(strong, muted, 0.18), rim: strong, state: mix(strong, muted, 0.22),
      up: t("up"), flag: t("flag"), down: t("down"), text: t("text"), muted};
    const tile = document.createElement("canvas");
    tile.width = tile.height = 6 * ratio;
    const pen = tile.getContext("2d");
    pen.scale(ratio, ratio); pen.strokeStyle = colours.muted; pen.lineWidth = 0.8;
    pen.beginPath(); pen.moveTo(-1, 7); pen.lineTo(7, -1); pen.stroke();
    hatch = ctx.createPattern(tile, "repeat");
    hatch.setTransform(new DOMMatrix().scale(1 / ratio));
  }

  // ---- Projection

  const globeR = () => Math.max(60, Math.min(W, H) / 2 - 18);
  /** The map's size against the one the dots are drawn for, at most one. */
  const room = () => (W && H ? Math.max(0.5, Math.min(1, at.mode === "globe" ? globeR() / 280 : W / 900)) : 1);
  const FOOT = 104, HEAD = 40;      // room under the flat map for its key, and over it for the tools
  const midY = () => (at.mode === "flat" ? (HEAD + H - FOOT) / 2 : H / 2);
  function projection(cut) {
    if (at.mode === "globe") {
      const reach = Math.hypot(W, H) / 2 / (globeR() * at.k);
      return d3.geoOrthographic().translate([W / 2, H / 2]).scale(globeR() * at.k).rotate([-at.lon, -at.lat])
        .clipAngle(cut && reach < 1 ? Math.min(90, Math.asin(reach) / RAD + 4) : 90).precision(moving ? 0.8 : 0.3);
    }
    const p = d3.geoEqualEarth().fitExtent([[12, HEAD + 12], [W - 12, H - FOOT - 12]], {type: "Sphere"});
    p.scale(p.scale() * at.k).translate([W / 2, midY()]).rotate([-at.lon, 0]).center([0, at.lat]).precision(moving ? 0.8 : 0.3);
    return cut && at.k > 1.4 ? p.clipExtent([[-20, -20], [W + 20, H + 20]]) : p;
  }
  const depth = (site) => Math.cos(core.angle(at, site));
  const inSight = (site) => {
    if (at.mode === "globe" && depth(site) < 0.03) return false;
    const [x, y] = projection()([site.lon, site.lat]);
    return x > 4 && y > 4 && x < W - 4 && y < H - 4;
  };
  /** Pixels between two sites at this zoom. On the globe it is the arc and not what the eye
   * sees near the rim, so a group does not come and go as the globe turns. */
  function apart(p) {
    if (at.mode === "globe") return (a, b) => core.angle(a, b) * globeR() * at.k;
    return (a, b) => { const x = p([a.lon, a.lat]), y = p([b.lon, b.lat]); return Math.hypot(x[0] - y[0], x[1] - y[1]); };
  }

  // ---- Drawing

  function draw() { if (!frame) frame = requestAnimationFrame(() => { frame = 0; paint(); }); }

  function paint() {
    if (!W || !H) return;
    if (!colours) readColours();
    land();
    if (model) marks();
  }

  function land() {
    const cut = projection(true), whole = projection();
    const set = moving ? coarse || fine : fine || coarse;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.lineJoin = "round";
    const line = (shape, colour, width, p) => { ctx.beginPath(); d3.geoPath(p || cut, ctx)(shape); ctx.strokeStyle = colour; ctx.lineWidth = width; ctx.stroke(); };
    const area = (shape, colour, p) => { ctx.beginPath(); d3.geoPath(p || cut, ctx)(shape); ctx.fillStyle = colour; ctx.fill(); };
    const ball = {type: "Sphere"};
    let sea = colours.sea;
    if (at.mode === "globe") {
      const r = globeR() * at.k;
      sea = ctx.createRadialGradient(W / 2 - r * 0.32, H / 2 - r * 0.38, r * 0.1, W / 2, H / 2, r);
      sea.addColorStop(0, mix(colours.sea, colours.land, 0.35)); sea.addColorStop(0.62, colours.sea); sea.addColorStop(1, mix(colours.ground, colours.sea, 0.45));
    }
    area(ball, sea, whole);
    line(d3.geoGraticule10(), colours.grid, 1);
    if (set) {
      area(set.land, colours.land);
      const chosen = model ? model.countries : new Map();
      for (const f of set.countries) {
        const c = f.id !== undefined && chosen.get(String(f.id).padStart(3, "0"));
        if (!c) continue;
        area(f, c.tone ? mix(colours.land, colours[c.tone], c.quiet ? 0.2 : 0.42) : c.sites ? colours.lit : colours.land);
        if (c.stated) { ctx.globalAlpha = 0.34; area(f, hatch); ctx.globalAlpha = 1; }
      }
      line(set.borders, colours.border, 0.7);
      line(set.land, colours.coast, 0.7);
      if (states && at.k > 2.2 && !moving) line(states, colours.border, 0.6);
    }
    if (model && model.country && set) {
      const f = set.countries.find((x) => String(x.id).padStart(3, "0") === model.country);
      if (f) line(f, colours.text, 1.2);
    }
    towns(whole);
    line(ball, colours.rim, 1, whole);
  }

  /** A dot for each town with trial sites, its area by how many. They overlap where hospitals
   * crowd together, and it is the crowding that shows where the evidence comes from. */
  function towns(p) {
    lights = [];
    if (!model || !model.dots.length) return;
    const size = sizer(model.dots.filter((d) => d.lit), room()), grow = 1 + 0.2 * Math.log2(at.k);
    const facing = at.mode === "globe" ? core.unit(at) : null;
    for (const d of model.dots) {
      const v = d.at || (d.at = core.unit(d));
      const front = facing ? v[0] * facing[0] + v[1] * facing[1] + v[2] * facing[2] : 1;
      if (front < 0.03) continue;
      const [x, y] = p([d.lon, d.lat]);
      if (x < -10 || y < -10 || x > W + 10 || y > H + 10) continue;
      const r = d.lit ? size(d.n) * grow : 1.2;
      ctx.globalAlpha = (d.lit ? (model.tone === "up" ? 0.75 : 0.55) : 0.3) * Math.min(1, front * 6);
      ctx.fillStyle = d.lit ? colours[model.tone] : colours.muted;
      ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill();
      if (d.lit) lights.push({dot: d, x, y, r, facing: front});
    }
    ctx.globalAlpha = 1;
  }

  function marks() {
    const p = projection();
    // The site being read always stands for its group, whatever else is close to it.
    const items = model.items.slice().sort((a, b) => (b.site.id === model.site) - (a.site.id === model.site));
    sets = core.groups(items, apart(p), model.view, model.page);
    const ids = new Set();
    const points = [];
    for (const set of sets) {
      const {site, mark} = set.lead;
      ids.add(site.id);
      const node = nodeFor(set);
      const [x, y] = p([site.lon, site.lat]);
      const facing = at.mode === "globe" ? depth(site) : 1;
      const on = facing > 0.03 && x > -20 && y > -20 && x < W + 20 && y < H + 20;
      node.style.display = on ? "" : "none";
      if (!on) continue;
      node.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
      node.style.opacity = Math.min(1, facing * 7);
      points.push({set, id: site.id, x, y, mark, r: core.reach(mark) + (site.id === model.site ? 6 : 0), boxed: site.id === model.site, facing});
    }
    if (!moving) corners = core.badgeCorners(points);        // they hold still while the map turns
    for (const q of points.filter((x) => x.mark.badges.length)) {
      q.badges = core.badgeSpots(q.mark, corners.get(q.id));
      nodes.get(q.id).querySelectorAll(".badge").forEach((b, i) => b.setAttribute("transform", `translate(${q.badges[i].map((v) => v.toFixed(1)).join(" ")})`));
    }
    for (const {site} of model.items.filter((i) => i.mark.dim)) {
      ids.add(site.id);
      const node = dotFor(site);
      const [x, y] = p([site.lon, site.lat]);
      const on = at.mode === "flat" || depth(site) > 0.03;
      node.style.display = on ? "" : "none";
      if (on) node.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
    }
    for (const [id, node] of nodes) if (!ids.has(id)) { node.remove(); nodes.delete(id); }
    if (!moving) hooks.rested(core.hidden(model.points.length ? model.points : model.items, inSight));
    label([...naming(p), ...points]);
  }

  /** What the dots go by: from afar the countries they stand in, and up close their towns. */
  function naming(p) {
    if (!model.points.length) return [];
    if (at.k >= TOWNS) {
      return lights.filter((q) => q.x > 0 && q.y > 0 && q.x < W && q.y < H).slice(0, 60)
        .map((q) => ({id: `town-${q.dot.id}`, x: q.x, y: q.y, r: q.r, facing: q.facing, title: q.dot.name, figure: q.dot.n.toLocaleString("en-GB")}));
    }
    return model.points.map(({site, mark}) => {
      const lead = lights.length <= PLAIN && lights.find((q) => q.dot.country === site.country);      // the busiest come first
      if (lead) return {id: site.id, x: lead.x, y: lead.y, r: lead.r, facing: lead.facing, title: mark.title, figure: mark.figure};
      const [x, y] = p([site.lon, site.lat]);
      return {id: site.id, x, y, r: 0, facing: at.mode === "globe" ? depth(site) : 1, title: mark.title, figure: mark.figure, over: true};
    });
  }
  /** What a label keeps out of besides the marks: what lies over the map, and a few towns. */
  const clear = () => hooks.covers().concat(lights.length <= PLAIN ? lights.map((q) => ({x: q.x - q.r, y: q.y - q.r, w: 2 * q.r, h: 2 * q.r})) : []);

  function label(points) {
    const FONT = {title: "600 12px Archivo, sans-serif", figure: "500 12px 'IBM Plex Mono', monospace", words: "500 12px Archivo, sans-serif"};
    const wide = (text, as = "title") => { ctx.font = FONT[as]; return ctx.measureText(text).width; };
    const seen = new Set(), most = Math.round(9 + 5 * at.k);
    // The heaviest go first, and then the only plants, which are what a reader looks for.
    const order = points.filter((q) => q.facing > 0.22), only = (q, i) => i > 3 && Boolean(q.mark && q.mark.ring);
    const wanted = [...order.slice(0, 4), ...order.filter(only), ...order.slice(4).filter((q) => !only(q, 4))].map((q, i) => {
      const text = q.set ? core.labelFor(q.set, model.view, model.page, seen) : q;
      const chosen = q.id === model.site, more = q.set ? q.set.members.length - 1 : 0;
      const tail = more ? wide(` +${more}`, "figure") : 0, as = text.worded ? "words" : "figure";
      return {...q, title: text.title, figure: text.figure, as, more, short: tail, w: i < most || chosen ? Math.max(wide(text.title) + tail, text.figure ? wide(text.figure, as) : 0) + 2 : 0, h: text.figure ? 30 : 16};
    });
    // A mark at the rim is too far round to name, and a name must not run across it.
    const rim = points.filter((q) => q.facing > 0 && q.facing <= 0.22).map((q) => ({x: q.x - q.r, y: q.y - q.r, w: 2 * q.r, h: 2 * q.r}));
    if (!moving) sides = core.placeLabels(wanted, {x: 6, y: 6, w: W - 12, h: H - 12}, sides, clear().concat(rim));
    fill(names, wanted.filter((q) => sides.has(q.id)).map((q) => {
      const {side, short, far} = sides.get(q.id), across = core.sideOf(side)[1];
      const spot = core.spotOf(q, side, short ? q.short : q.w, short ? 16 : q.h, far), at_ = far && core.tie(q, spot);
      const x = across > 0 ? spot.x : across < 0 ? spot.x + spot.w : q.x;
      const line = (name, n, text) => h("tspan", {class: name, x: x.toFixed(1), y: (spot.y + n).toFixed(1)}, text);
      return h("g", null, at_ && h("line", {class: "name-tie", ...at_}), h("text", {"text-anchor": across > 0 ? "start" : across < 0 ? "end" : "middle", class: "name"},
        short ? line("name-more", 12, `+${q.more}`) : [line("name-title", 12, q.title), q.more > 0 && h("tspan", {class: "name-more"}, ` +${q.more}`), q.figure && line(`name-${q.as}`, 27, q.figure)]));
    }));
  }

  function nodeFor(set) {
    const {site, mark} = set.lead;
    const more = set.members.length - 1, on = site.id === model.site;
    const sign = JSON.stringify([mark, more, on, model.view]);
    let node = nodes.get(site.id);
    if (node && node.sign === sign) { node.set = set; return node; }
    if (!node || node.dot) {
      if (node) node.remove();
      node = h("g", {class: "mark", tabindex: 0, role: "button"});
      node.addEventListener("click", (e) => { e.stopPropagation(); if (!dragged) pick(node.set); });
      node.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); pick(node.set); } });
      for (const [name, show] of [["pointerenter", true], ["focus", true], ["pointerleave", false], ["blur", false]]) {
        node.addEventListener(name, () => hover(show ? node : null));
      }
      nodes.set(site.id, node);
      spots.appendChild(node);
    }
    node.sign = sign; node.set = set;
    node.setAttribute("aria-label", core.spoken(set, model.view));
    node.setAttribute("aria-pressed", String(on));
    const r = mark.r, far = core.reach(mark), d = outline(mark.shape, r);
    fill(node,
      h("circle", {class: "mark-hit", r: Math.max(13, r + 4)}),
      mark.ring && h("circle", {class: "mark-ring", r: far}),
      h("path", {class: "mark-halo", d}),
      mark.rough && h("path", {class: "mark-rough", d, "data-tone": mark.tone}),
      h("path", {class: `mark-body is-${mark.fill}`, d: mark.rough ? outline(mark.shape, Math.max(2.5, r - 3)) : d, "data-tone": mark.tone}),
      mark.fill === "cross" && h("path", {class: "mark-cross", d: `M${-r * 0.5} ${-r * 0.5}L${r * 0.5} ${r * 0.5}M${r * 0.5} ${-r * 0.5}L${-r * 0.5} ${r * 0.5}`}),
      mark.glyph && h("path", {class: mark.fill === "none" ? "mark-glyph is-hollow" : "mark-glyph", d: GLYPHS[mark.glyph]}),
      on && h("path", {class: "mark-on", d: reticle(far + 5)}),
      mark.badges.map((b) => h("g", {class: "badge", "data-tone": core.BADGES[b].tone},
        h("rect", {x: -7, y: -7, width: 14, height: 14}), h("text", {y: 4.2, "text-anchor": "middle"}, core.BADGES[b].letter))));
    return node;
  }
  /** Four corners about the mark being read. */
  function reticle(a) {
    const b = Math.max(4, a * 0.35);
    return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, y]) => `M${x * a} ${y * (a - b)}V${y * a}H${x * (a - b)}`).join("");
  }
  function dotFor(site) {
    let node = nodes.get(site.id);
    if (node && node.dot) return node;
    if (node) node.remove();
    node = h("circle", {class: "dot", r: 2});
    node.dot = true;
    nodes.set(site.id, node);
    spots.prepend(node);
    return node;
  }
  function hover(node) {
    over = null;
    for (const n of nodes.values()) if (n.classList) n.classList.toggle("is-over", n === node);
    if (!node) { hooks.tip(null); return; }
    if (dragging) return;
    const box = node.getBoundingClientRect(), to = host.getBoundingClientRect();
    hooks.tip(node.set, {x: box.left - to.left + box.width / 2, y: box.top - to.top, r: box.height}, {w: W, h: H});
  }
  /** The town under the pointer, which a small dot makes easy to miss: the nearest within reach. */
  function pointed(e) {
    if (held.size || dragging || e.pointerType === "touch") return;
    if (e.target.closest(".mark")) return;               // a site's own note is up
    const box = host.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    let near = null, least = Infinity;
    if (!e.target.closest("button, a, .legend")) {
      for (const q of lights) {
        const away = Math.hypot(q.x - x, q.y - y);
        if (away <= Math.max(REACH, q.r) && away < least) { least = away; near = q; }
      }
    }
    if ((near && near.dot) === over) return;
    over = near && near.dot;
    hooks.tip(near && {dot: near.dot}, near && {x: near.x, y: near.y - near.r, r: 2 * near.r}, {w: W, h: H});
  }

  // ---- Moving

  function touch() {
    moving = true;
    clearTimeout(resting);
    resting = setTimeout(() => { moving = false; draw(); }, REST_MS);
  }
  function put(next) {
    at = {...at, ...next};
    at.lon = near(at.lon);
    at.lat = Math.max(-WAY_UP, Math.min(WAY_UP, at.lat));
    at.k = Math.max(1, Math.min(NEAREST, at.k));
    if (at.mode === "flat" && at.k < 1.02) at.lat = 0;
    touch(); draw();
  }
  function halt() { cancelAnimationFrame(flight); flight = 0; }
  /** Turn and zoom to a place. A long way at a close zoom rises on the way, so the reader
   * sees where the map has gone. */
  function fly(to) {
    halt();
    const from = {...at}, end = {lon: from.lon, lat: from.lat, k: from.k, ...to};
    end.k = Math.max(1, Math.min(NEAREST, end.k));
    if (hooks.still()) { put(end); return; }
    const far = core.angle(from, end), path = d3.geoInterpolate([from.lon, from.lat], [end.lon, end.lat]);
    const rise = Math.min(0.75, (far / Math.PI) * Math.log2(Math.max(1, from.k, end.k)));
    const span = 260 + 380 * Math.min(1, far / 1.6) + 120 * Math.min(1, Math.abs(Math.log2(end.k / from.k)) / 2);
    const began = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - began) / span), e = ease(t);
      const [lon, lat] = path(e);
      put({lon, lat, k: Math.exp(Math.log(from.k) + (Math.log(end.k) - Math.log(from.k)) * e) * (1 - rise * Math.sin(Math.PI * e))});
      flight = t < 1 ? requestAnimationFrame(step) : 0;
    };
    flight = requestAnimationFrame(step);
  }
  /** Bring the place now at one point of the screen to the middle. */
  function shift(dx, dy) {
    const to = projection().invert([W / 2 - dx, midY() - dy]);
    if (to && Number.isFinite(to[0]) && Number.isFinite(to[1])) put({lon: to[0], lat: to[1]});
  }
  function zoomAt(factor, x, y) {
    const spot = projection().invert([x, y]);
    const under = spot && (at.mode === "flat" || Math.hypot(x - W / 2, y - H / 2) < globeR() * at.k * 0.95) ? spot : null;
    put({k: at.k * factor});
    if (!under || at.k <= 1) return;
    const [nx, ny] = projection()(under);
    shift(x - nx, y - ny);
  }

  // ---- Hands and keys

  const held = new Map();
  let dragging = false, dragged = false, speed = [0, 0], last = 0, pinch = 0;
  host.addEventListener("pointerdown", (e) => {
    if (e.button || e.target.closest("button, a, .legend")) return;
    halt();
    held.set(e.pointerId, [e.clientX, e.clientY]);
    dragged = false; speed = [0, 0]; last = performance.now(); pinch = 0;
  });
  window.addEventListener("pointermove", (e) => {
    const was = held.get(e.pointerId);
    if (!was) return;
    const dx = e.clientX - was[0], dy = e.clientY - was[1];
    if (!dragging && Math.hypot(dx, dy) < 4 && held.size === 1) return;
    if (!dragging) { dragging = dragged = true; hover(null); host.classList.add("is-held"); }
    held.set(e.pointerId, [e.clientX, e.clientY]);
    if (held.size === 2) {
      const [a, b] = [...held.values()], gap = Math.hypot(a[0] - b[0], a[1] - b[1]), box = host.getBoundingClientRect();
      if (pinch) zoomAt(gap / pinch, (a[0] + b[0]) / 2 - box.left, (a[1] + b[1]) / 2 - box.top);
      pinch = gap;
      return;
    }
    const now = performance.now(), ms = Math.max(1, now - last);
    speed = [0.6 * speed[0] + 0.4 * (dx / ms), 0.6 * speed[1] + 0.4 * (dy / ms)];
    last = now;
    shift(dx, dy);
  });
  function release(e) {
    if (!held.delete(e.pointerId) || held.size) return;
    host.classList.remove("is-held");
    if (!dragging) return;
    dragging = false;
    setTimeout(() => { dragged = false; }, 0);
    if (hooks.still() || performance.now() - last > 60 || Math.hypot(...speed) < 0.12) return;
    let was = performance.now();
    const coast = (now) => {
      const ms = Math.min(40, now - was); was = now;
      speed = speed.map((v) => v * Math.exp(-ms / 260));
      shift(speed[0] * ms, speed[1] * ms);
      flight = Math.hypot(...speed) > 0.02 ? requestAnimationFrame(coast) : 0;
    };
    flight = requestAnimationFrame(coast);
  }
  host.addEventListener("pointermove", pointed);
  host.addEventListener("pointerleave", () => { if (over) hover(null); });
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
  host.addEventListener("wheel", (e) => {
    if (e.target.closest(".legend")) return;
    if (!e.ctrlKey && !e.metaKey && hooks.scrolls()) { hooks.hint(); return; }
    e.preventDefault(); halt(); hover(null);
    const box = host.getBoundingClientRect();
    zoomAt(Math.exp(-Math.max(-60, Math.min(60, e.deltaY * (e.deltaMode ? 20 : 1))) * (e.ctrlKey ? 0.012 : 0.0045)), e.clientX - box.left, e.clientY - box.top);
  }, {passive: false});
  host.addEventListener("dblclick", (e) => {
    if (e.target.closest("button, .mark, .legend")) return;
    const box = host.getBoundingClientRect(), to = projection().invert([e.clientX - box.left, e.clientY - box.top]);
    if (to && Number.isFinite(to[0])) fly({lon: to[0], lat: to[1], k: at.k * 2});
  });
  host.addEventListener("click", (e) => {
    if (dragged || e.target.closest("button, .mark, .legend")) return;
    const box = host.getBoundingClientRect(), to = projection().invert([e.clientX - box.left, e.clientY - box.top]);
    const set = fine || coarse;
    const off = at.mode === "globe" && Math.hypot(e.clientX - box.left - W / 2, e.clientY - box.top - H / 2) > globeR() * at.k;
    const f = !off && set && to && set.countries.find((x) => x.id !== undefined && model.known.has(String(x.id).padStart(3, "0")) && d3.geoContains(x, to));
    hooks.pick(f ? {kind: "country", code: model.known.get(String(f.id).padStart(3, "0"))} : null);
  });
  host.addEventListener("keydown", (e) => {
    const turn = 14 / Math.sqrt(at.k) / Math.max(1, at.k / 4);
    const ways = {ArrowLeft: {lon: at.lon - turn}, ArrowRight: {lon: at.lon + turn}, ArrowUp: {lat: at.lat + turn}, ArrowDown: {lat: at.lat - turn}};
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (ways[e.key]) { halt(); put(ways[e.key]); }
    else if (e.key === "+" || e.key === "=") fly({k: at.k * 1.6});
    else if (e.key === "-") fly({k: at.k / 1.6});
    else if (e.key === "0") home();
    else return;
    e.preventDefault();
  });

  /** Read the site a mark leads with, and pull apart the ones it stands for. The zoom stops
   * where it would leave nothing on the screen to say where they are, and the fact sheet names
   * those that still share the mark. */
  function pick(set) {
    const sites = set.members.map((m) => m.site), lead = sites[0];
    const scale = at.mode === "globe" ? globeR() : projection().scale() / at.k;
    const wide = Math.max(...sites.map((a) => Math.max(...sites.map((b) => core.angle(a, b)))));
    const spread = Math.max(70, Math.min(0.45 * Math.min(W, H), 36 * sites.length));
    const parts = wide * scale * PARTING >= 30;
    const k = parts ? Math.max(at.k, Math.min(PARTING, spread / (wide * scale))) : at.k;
    const [still] = core.groups(set.members, (a, b) => core.angle(a, b) * scale * k, model.view, model.page);
    hover(null);
    hooks.pick({kind: "site", id: lead.id, near: still.members.slice(1).map((m) => m.site.id)});
    if (parts) fly({...core.middle(sites), k}); else see(lead);
  }
  /** Turn a site into plain sight where it is near the rim or behind. */
  function see(site) { if (at.mode === "globe" ? depth(site) < 0.6 : !inSight(site)) fly({lon: site.lon, lat: site.lat}); }
  const FLAT = {lon: 10, lat: 0, k: 1};
  /** Where a view opens: on a side of its own, or the middle of what it draws, with the
   * countries it asks to be taken in (``wide``) as marks at theirs. */
  function opens() {
    if (at.mode === "flat") return FLAT;
    if (model.facing) return model.facing;
    const more = (coarse ? coarse.countries : []).filter((f) => model.wide.has(String(f.id).padStart(3, "0")))
      .map((f) => { const [lon, lat] = d3.geoCentroid(f); return {site: {lon, lat}, mark: {dim: false, rank: 4}}; });
    return core.opening([...(model.points.length ? model.points : model.items), ...more], {front: more.length > 0, lean: model.points.length ? 32 : 50});
  }
  /** In sight, and not so near the rim that it is hard to make out. */
  const plain = (site) => inSight(site) && (at.mode === "flat" || depth(site) > 0.3);
  /** Turn to the trial sites being read, where most of them are out of sight. */
  function frameUp() {
    const all = (some) => some.reduce((n, {mark}) => n + mark.n, 0);
    if (all(model.points.filter(({site}) => plain(site))) < 0.6 * all(model.points)) home();
  }
  function home() { fly(opens()); }

  // ---- What the frame calls

  const watch = new ResizeObserver(() => {
    const box = host.getBoundingClientRect();
    if (!box.width || !box.height) return;
    W = Math.round(box.width); H = Math.round(box.height); ratio = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = W * ratio; canvas.height = H * ratio;
    canvas.style.width = `${W}px`; canvas.style.height = `${H}px`;
    layer.setAttribute("viewBox", `0 0 ${W} ${H}`);
    colours = null; draw();
  });
  watch.observe(host);

  return {
    /** Draw a view: its sites with their marks, its trial sites, its countries, and what is
     * being read. A view with a side of the globe of its own turns to it, and leaving that view
     * turns back. So does a view whose heaviest places are all round the other side. */
    show(next) {
      const first = !model || model.ticker !== next.ticker || at.mode !== next.mode, was = model;
      model = next;
      if (first) { halt(); at.mode = next.mode; early = !coarse; Object.assign(at, opens()); sides = new Map(); }
      else if (was.facing !== next.facing && at.mode === "globe") home();
      else if (was.view !== next.view && core.lost(next.points.length ? next.points : next.items, plain)) home();
      hover(null); draw();
    },
    fly, home, see, frameUp, room,
    zoom(factor) { fly({k: at.k * factor}); },
    repaint() { colours = null; draw(); },
    where: () => ({...at}),
  };
}
