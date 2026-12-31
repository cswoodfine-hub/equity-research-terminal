/**
 * globe.js: the map. One view, {lon, lat, k, mode}, drawn as a globe or flat: land, borders and
 * the towns with trial sites on a canvas, and the company's own sites as marks above it that a
 * keyboard can reach. d3-geo and topojson-client are globals from ./vendor.
 *
 * The outlines are Natural Earth's at two sizes: the coarse one while the map moves and the
 * fine one once it rests, cut to what is in sight so that a close view stays quick.
 */

import * as chain from "./chain.js";
import * as core from "./core.js";
import {h, fill, outline, GLYPHS} from "./dom.js";
import {anchor} from "./people.js";
import {sizer} from "./trials.js";

const RAD = Math.PI / 180;
const NEAREST = 40;                 // the closest zoom: about a town
const PARTING = 14;                 // as close as a click goes to pull a group apart
const REST_MS = 140;                // still for this long is at rest
const NAMED = 0.22;                 // how far round from the rim a place must stand to be named
const WAY_UP = 80;                  // the poles stay off centre, so north is always up
const TOWNS = 2.6;                  // from this close, towns with trial sites go by name
const REACH = 8;                    // how near a pointer has to be to a small dot
const PLAIN = 40;                   // up to this many towns, a country's name stands clear of every one
const CENTRES = 4;                  // from this close, treatment centres go by name
const RUN_MS = 3600;                // how long a dot takes to run along a line of the chain

/** Two colours mixed, as #rrggbb. */
function mix(a, b, t) {
  const parts = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const x = parts(a), y = parts(b);
  return `#${x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("")}`;
}
/** Draws a shape into a path. The browser measures the whole path again each time a ring is closed,
 * which over 1,400 islands was most of the time a redraw took, so a line back to the start closes it. */
function trace(projection, shape) {
  const path = new Path2D();
  let x0 = 0, y0 = 0;
  d3.geoPath(projection, {moveTo(x, y) { x0 = x; y0 = y; path.moveTo(x, y); }, lineTo(x, y) { path.lineTo(x, y); }, closePath() { path.lineTo(x0, y0); }})(shape);
  return path;
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - ((-2 * t + 2) ** 3) / 2);
const near = (lon) => ((lon + 540) % 360) - 180;
/** A country's number in the outlines, as the payload writes it. */
const number = (shape) => (shape.id === undefined ? "" : String(shape.id).padStart(3, "0"));

export function mountMap(host, hooks) {
  const canvas = h("canvas", {class: "map-land", "aria-hidden": "true"}), above = h("canvas", {class: "map-land is-above", "aria-hidden": "true"});
  const layer = h("svg", {class: "map-marks"});
  const names = h("g", {class: "map-names", "aria-hidden": "true"});
  const spots = h("g", {class: "map-spots"});
  layer.append(h("defs", null, ...["up", "muted"].map((tone) => h("linearGradient", {id: `half-${tone}`, x1: 0, y1: 1, x2: 0, y2: 0},
    h("stop", {offset: "50%", style: `stop-color:var(--${tone})`}), h("stop", {offset: "50%", style: "stop-color:var(--ground)"})))), names, spots);
  host.append(canvas, above, layer);
  const ctx = canvas.getContext("2d"), run = above.getContext("2d");

  let W = 0, H = 0, ratio = 1;
  let at = {lon: -30, lat: 25, k: 1, mode: "globe"};
  let model = null, sets = [], sides = new Map(), corners = new Map(), nodes = new Map();
  let coarse = null, fine = null, states = null, colours = null, hatch = null;
  let early = false;                // opened before the outlines came, on the marks alone
  let moving = false, resting = 0, frame = 0, flight = 0;
  let stood = null;                 // where a view last put the map by itself, until the reader moves it
  let lights = [], over = null;     // the lit towns in sight and where they stand, and the one under the pointer
  let tracks = [], running = 0;     // the lines things move along, on the screen, and the frame that moves them

  // ---- Outlines

  function shapes(topo) {
    const all = topo.objects.countries, lines = (keep) => topojson.mesh(topo, all, keep);
    return {land: topojson.merge(topo, all.geometries), borders: lines((a, b) => a !== b), countries: topojson.feature(topo, all).features,
      lines, whole: (has) => topojson.merge(topo, all.geometries.filter(has))};
  }
  /** What is shaded as one whole: a shape for each part with no line inside it, the lines between
   * the parts, and fainter ones between the countries of one. Worked out once for each stage. */
  function wholes(set) {
    if (set.stage !== model.stage) {
      const of = new Map(model.parts.flatMap((p, i) => p.at.map((id) => [id, i]))), part = (g) => (of.has(number(g)) ? of.get(number(g)) : number(g));
      Object.assign(set, {stage: model.stage, shades: model.parts.map((p, i) => ({...p, shape: set.whole((g) => of.get(number(g)) === i)})),
        between: set.lines((a, b) => a !== b && part(a) !== part(b)), inside: set.lines((a, b) => a !== b && part(a) === part(b))});
    }
    return set;
  }
  /** The line about what is being read, a country or a whole region. */
  function about(set) {
    const key = model.outlined.join(" "), has = (g) => model.outlined.includes(number(g));
    if (set.read !== key) Object.assign(set, {read: key, edge: set.lines((a, b) => (a === b ? has(a) : has(a) !== has(b)))});
    return set.edge;
  }
  const read = (name) => fetch(`./vendor/${name}.json`).then((r) => { if (!r.ok) throw new Error(name); return r.json(); });
  read("countries-110m").then((t) => { coarse = shapes(t); if (early) { early = false; stood = opens(); Object.assign(at, stood); } draw(); }).catch(() => hooks.failed());
  read("countries-50m").then((t) => { fine = shapes(t); draw(); }).catch(() => {});
  read("states-10m").then((t) => { states = topojson.mesh(t, t.objects.states, (a, b) => a !== b); draw(); }).catch(() => {});

  function readColours() {
    const css = getComputedStyle(document.documentElement);
    const t = (name) => css.getPropertyValue(`--${name}`).trim();
    const [ground, panel, faint, rule, strong, muted] = ["ground", "panel", "rule-faint", "rule", "rule-strong", "muted"].map(t);
    colours = {ground, panel, sea: mix(ground, panel, 0.9), grid: mix(ground, faint, 0.9), land: mix(panel, strong, 0.45),
      lit: mix(rule, strong, 1), border: mix(ground, panel, 0.55), coast: mix(strong, muted, 0.18), rim: strong, state: mix(strong, muted, 0.22),
      up: t("up"), flag: t("flag"), down: t("down"), fda: t("fda"), text: t("text"), muted};
    const tile = document.createElement("canvas");
    tile.width = tile.height = 6 * ratio;
    const pen = tile.getContext("2d");
    pen.scale(ratio, ratio); pen.strokeStyle = colours.muted; pen.lineWidth = 0.8;
    pen.beginPath(); pen.moveTo(-1, 7); pen.lineTo(7, -1); pen.stroke();
    hatch = ctx.createPattern(tile, "repeat");
    hatch.setTransform(new DOMMatrix().scale(1 / ratio));
  }

  // ---- Projection

  const globeR = () => Math.max(60, Math.min(W, H) / 2 - 10);
  /** The map's size against the one the dots are drawn for, at most one. */
  const room = () => (W && H ? Math.max(0.5, Math.min(1, at.mode === "globe" ? globeR() / 280 : W / 900)) : 1);
  const FOOT = 4, HEAD = 4;       // room under and over the flat map
  // The flat map runs from the south of Chile to the north of Greenland: nobody makes or tests a
  // medicine on the ice, and without it the rest is a quarter larger.
  const rise = (lat) => d3.geoEqualEarthRaw(0, lat * RAD)[1], SOUTH = -56, NORTH = 79;
  const EXTENT = [2 * d3.geoEqualEarthRaw(Math.PI, 0)[0], rise(NORTH) - rise(SOUTH)], LEVEL = d3.geoEqualEarthRaw.invert(0, (rise(NORTH) + rise(SOUTH)) / 2)[1] / RAD;
  const midY = () => (at.mode === "flat" ? (HEAD + H - FOOT) / 2 : H / 2);
  function projection(cut) {
    if (at.mode === "globe") {
      const reach = Math.hypot(W, H) / 2 / (globeR() * at.k);
      return d3.geoOrthographic().translate([W / 2, H / 2]).scale(globeR() * at.k).rotate([-at.lon, -at.lat])
        .clipAngle(cut && reach < 1 ? Math.min(90, Math.asin(reach) / RAD + 4) : 90).precision(moving ? 0.8 : 0.3);
    }
    const p = d3.geoEqualEarth(), [wide, tall] = EXTENT;
    p.scale(Math.min((W - 20) / wide, (H - HEAD - FOOT) / tall) * at.k).translate([W / 2, midY()]).rotate([-at.lon, 0]).center([0, at.lat]).precision(moving ? 0.8 : 0.3);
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
    const drawn = (shape, p) => (shape instanceof Path2D ? shape : trace(p || cut, shape));
    const line = (shape, colour, width, p) => { ctx.strokeStyle = colour; ctx.lineWidth = width; ctx.stroke(drawn(shape, p)); };
    const area = (shape, colour, p) => { ctx.fillStyle = colour; ctx.fill(drawn(shape, p)); };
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
      const ground = trace(cut, set.land);
      area(ground, colours.land);
      const chosen = model ? model.countries : new Map(), parts = model && model.parts.length ? wholes(set) : null;
      for (const {shape, much, rest} of parts ? parts.shades : []) {
        if (rest) { ctx.globalAlpha = 0.34; area(shape, hatch); ctx.globalAlpha = 1; } else if (much) area(shape, mix(colours.land, colours.fda, much));
      }
      for (const f of set.countries) {
        const c = chosen.get(number(f));
        if (!c) continue;
        area(f, c.tone ? mix(colours.land, colours[c.tone], c.quiet ? 0.2 : 0.42) : c.sites ? colours.lit : colours.land);
        if (c.stated) { ctx.globalAlpha = 0.34; area(f, hatch); ctx.globalAlpha = 1; }
      }
      line(parts ? parts.between : set.borders, colours.border, 0.7);
      if (parts) { ctx.globalAlpha = 0.4; line(parts.inside, colours.border, 0.7); ctx.globalAlpha = 1; }
      line(ground, colours.coast, 0.7);
      if (states && at.k > (model && model.view === "chain" ? 1.3 : 2.2) && !moving) line(states, colours.border, 0.6);
    }
    if (model && model.outlined.length && set) line(about(set), colours.text, 1.2);
    line(ball, colours.rim, 1, whole);
    lines(whole);
    towns(whole);
  }

  /** A line from one place to another as points on the screen. On the globe it stands a little off
   * the surface, more over a long way, so that it is not taken for a border. Points behind the
   * globe are left out, so a line may come in more than one piece. */
  function arc([a, b], p) {
    if (at.mode === "flat") {
      const [x1, y1] = p(a), [x2, y2] = p(b), long = Math.hypot(x2 - x1, y2 - y1), n = Math.max(6, Math.min(40, Math.round(long / 12)));
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2 - long * 0.18;
      return [Array.from({length: n + 1}, (_, i) => { const t = i / n, u = 1 - t; return [u * u * x1 + 2 * u * t * mx + t * t * x2, u * u * y1 + 2 * u * t * my + t * t * y2]; })];
    }
    const from = core.unit({lon: a[0], lat: a[1]}), to = core.unit({lon: b[0], lat: b[1]}), far = Math.acos(Math.max(-1, Math.min(1, from[0] * to[0] + from[1] * to[1] + from[2] * to[2])));
    if (far < 1e-4) return [];
    const n = Math.max(6, Math.min(48, Math.round(far * 40))), r = globeR() * at.k, lift = Math.min(0.22, 0.24 * far), out = [];
    const [sl, cl, sp, cp] = [Math.sin(at.lon * RAD), Math.cos(at.lon * RAD), Math.sin(at.lat * RAD), Math.cos(at.lat * RAD)];
    let piece = null;
    for (let i = 0; i <= n; i += 1) {
      const t = i / n, f = Math.sin((1 - t) * far) / Math.sin(far), g = Math.sin(t * far) / Math.sin(far), up = 1 + lift * Math.sin(Math.PI * t);
      const [x, y, z] = [0, 1, 2].map((j) => f * from[j] + g * to[j]), across = -x * sl + y * cl, near_ = x * cl + y * sl, high = z * cp - near_ * sp, front = z * sp + near_ * cp;
      if (front < 0 && (across * across + high * high) * up * up < 1) { piece = null; continue; }
      if (!piece) out.push(piece = []);
      piece.push([W / 2 + across * r * up, H / 2 - high * r * up]);
    }
    return out.filter((q) => q.length > 1);
  }
  /** The order of a medicine's steps: strong between its plants, faint out to the centres. */
  function lines(p) {
    tracks = [];
    if (!model || !model.arcs || !model.arcs.length) return;
    const flow = new Set(model.flow ? model.flow.arcs : []), many = model.arcs.filter((x) => !x.strong).length;
    ctx.lineCap = "round";
    for (const strong of [false, true]) {
      ctx.beginPath();
      for (const q of model.arcs) {
        if (q.strong !== strong) continue;
        for (const piece of arc(q.at, p)) {
          piece.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
          if (flow.has(q)) tracks.push({piece, strong});
        }
      }
      ctx.strokeStyle = strong ? colours.up : colours.fda; ctx.lineWidth = strong ? 1.5 : 0.7; ctx.globalAlpha = strong ? 0.85 : many > 60 ? 0.2 : 0.34; ctx.stroke();
    }
    ctx.globalAlpha = 1; ctx.lineCap = "butt";
  }
  /** Small dots that run along the lines, the way the step sends things. */
  function runs(now) {
    running = 0;
    run.setTransform(ratio, 0, 0, ratio, 0, 0);
    run.clearRect(0, 0, W, H);
    if (!tracks.length || moving || hooks.still() || !host.offsetParent) return;
    const back = model.flow.way < 0;
    for (const strong of [false, true]) {
      run.fillStyle = strong ? colours.text : colours.fda; run.globalAlpha = strong ? 0.95 : 0.9;
      tracks.forEach(({piece, strong: own}, i) => {
        if (own !== strong) return;
        const t = (now / RUN_MS + i * 0.381966) % 1, along = (back ? 1 - t : t) * (piece.length - 1), j = Math.min(piece.length - 2, Math.floor(along)), f = along - j;
        const x = piece[j][0] + (piece[j + 1][0] - piece[j][0]) * f, y = piece[j][1] + (piece[j + 1][1] - piece[j][1]) * f;
        run.beginPath(); run.arc(x, y, strong ? 2.2 : 1.3, 0, 2 * Math.PI); run.fill();
      });
    }
    run.globalAlpha = 1;
    running = requestAnimationFrame(runs);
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
      if (d.clinic) { centre(d, x, y, front, grow); continue; }
      const r = d.lit ? size(d.n) * grow : 1.2;
      ctx.globalAlpha = (d.lit ? (model.tone === "up" ? 0.75 : 0.55) : 0.3) * Math.min(1, front * 6);
      ctx.fillStyle = d.lit ? colours[model.tone] : colours.muted;
      ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill();
      if (d.lit) lights.push({dot: d, x, y, r, facing: front});
    }
    ctx.globalAlpha = 1;
  }

  /** A treatment centre: every one the same size, because no list says how many each has treated.
   * Solid where it can give the medicine and hollow where it only collects, operates or trains. */
  function centre(d, x, y, front, grow) {
    const r = (d.on ? 4.4 : 2.7) * grow;
    ctx.globalAlpha = (d.lit ? 0.95 : 0.28) * Math.min(1, front * 6);
    ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI);
    if (d.hollow) { ctx.fillStyle = colours.land; ctx.fill(); ctx.strokeStyle = colours.fda; ctx.lineWidth = 1.2; ctx.stroke(); }
    else { ctx.fillStyle = colours.fda; ctx.fill(); ctx.strokeStyle = colours.ground; ctx.lineWidth = 0.7; ctx.stroke(); }
    if (d.on) { ctx.globalAlpha = 1; ctx.beginPath(); ctx.arc(x, y, r + 4, 0, 2 * Math.PI); ctx.strokeStyle = colours.text; ctx.lineWidth = 1.4; ctx.stroke(); }
    if (d.lit || d.on) lights.push({dot: d, x, y, r, facing: front});
  }

  function marks() {
    const p = projection();
    // The site being read always stands for its group, whatever else is close to it.
    const items = model.items.slice().sort((a, b) => (b.site.id === model.site) - (a.site.id === model.site));
    sets = core.groups(items, apart(p), model.view, model.page);
    if (model.view === "chain") sets = sets.map(chain.merged);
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
    if (!moving) hooks.rested(core.hidden(model.points.length ? named() : model.items, model.parts.length ? legible : inSight));
    label(model.view === "chain" ? [...points, ...naming(p)] : [...naming(p), ...points]);
    if (tracks.length && !running) running = requestAnimationFrame(runs);
    else if (!tracks.length && !running) { run.setTransform(1, 0, 0, 1, 0, 0); run.clearRect(0, 0, above.width, above.height); }
  }

  /** The points names stand at. A region spread about the globe is named on the country of it that
   * is most in view, and its name holds still while the map turns. */
  const stands = new Map();
  function named() {
    return model.points.map((q) => {
      if (!q.loose) return q;
      const {id} = q.site, was = stands.get(id);
      if (!was || !moving || (at.mode === "globe" && depth(was) < 0.1)) { const {lat, lon} = anchor(q.at, at); stands.set(id, {lat, lon}); }
      return {...q, site: {...q.site, ...stands.get(id)}};
    });
  }
  /** What the dots go by: from afar the countries they stand in, and up close their towns. A
   * shaded country goes by its own name however close it is. */
  function naming(p) {
    if (model.view === "chain") {
      return at.k < CENTRES ? [] : lights.filter((q) => q.x > 0 && q.y > 0 && q.x < W && q.y < H).sort((a, b) => b.dot.on - a.dot.on).slice(0, 70)
        .map((q) => ({id: q.dot.id, x: q.x, y: q.y, r: q.r + (q.dot.on ? 4 : 0), facing: q.facing, title: q.dot.name.length > 34 ? `${q.dot.name.slice(0, 32).trim()}\u2026` : q.dot.name, figure: "", worded: true}));
    }
    if (!model.points.length) return [];
    if (at.k >= TOWNS && model.dots.length) {
      return lights.filter((q) => q.x > 0 && q.y > 0 && q.x < W && q.y < H).slice(0, 60)
        .map((q) => ({id: `town-${q.dot.id}`, x: q.x, y: q.y, r: q.r, facing: q.facing, title: q.dot.name, figure: q.dot.n.toLocaleString("en-GB")}));
    }
    return named().map(({site, mark}) => {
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
    const order = points.filter((q) => q.facing > NAMED), only = (q, i) => i > 3 && Boolean(q.mark && q.mark.ring);
    const wanted = [...order.slice(0, 4), ...order.filter(only), ...order.slice(4).filter((q) => !only(q, 4))].map((q, i) => {
      const text = q.set ? core.labelFor(q.set, model.view, model.page, seen) : q;
      const chosen = q.id === model.site, more = q.set ? q.set.members.length - 1 : 0;
      const tail = more ? wide(` +${more}`, "figure") : 0, as = text.worded ? "words" : "figure";
      return {...q, title: text.title, figure: text.figure, as, more, short: tail, w: i < most || chosen ? Math.max(wide(text.title) + tail, text.figure ? wide(text.figure, as) : 0) + 8 : 0, h: text.figure ? 30 : 16};
    });
    // A mark at the rim is too far round to name, and a name must not run across it.
    const rim = points.filter((q) => q.facing > 0 && q.facing <= NAMED).map((q) => ({x: q.x - q.r, y: q.y - q.r, w: 2 * q.r, h: 2 * q.r}));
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
    node.classList.toggle("is-faint", Boolean(mark.faint));
    node.setAttribute("aria-label", core.spoken(set, model.view));
    node.setAttribute("aria-pressed", String(on));
    const r = mark.r, far = core.reach(mark), d = outline(mark.shape, r);
    fill(node,
      h("circle", {class: "mark-hit", r: Math.max(13, r + 4)}),
      mark.ring && h("circle", {class: "mark-ring", r: far}),
      mark.fill === "solid" && !mark.dim && ["plants", "fda", "capacity", "china", "patients"].includes(model.view) && h("circle", {class: "mark-glow", r: far * 1.75, "data-tone": mark.tone}),
      h("path", {class: "mark-halo", d}),
      mark.rough && h("path", {class: "mark-rough", d, "data-tone": mark.tone}),
      h("path", {class: `mark-body is-${mark.fill}`, d: mark.rough ? outline(mark.shape, Math.max(2.5, r - 3)) : d, "data-tone": mark.tone}),
      mark.fill === "cross" && h("path", {class: "mark-cross", d: `M${-r * 0.5} ${-r * 0.5}L${r * 0.5} ${r * 0.5}M${r * 0.5} ${-r * 0.5}L${-r * 0.5} ${r * 0.5}`}),
      mark.glyph && h("path", {class: mark.fill === "none" ? "mark-glyph is-hollow" : "mark-glyph", d: GLYPHS[mark.glyph]}),
      mark.digits && h("text", {class: `mark-digits${mark.fill === "none" ? " is-hollow" : ""}`, y: 3.8, "text-anchor": "middle", "data-tone": mark.tone}, mark.digits),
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
    if (!e.target.closest("button, a")) {
      for (const q of lights) {
        const away = Math.hypot(q.x - x, q.y - y);
        if (away <= Math.max(REACH, q.r) && away < least) { least = away; near = q; }
      }
    }
    if (!near && model.parts.length && !e.target.closest("button, a")) {
      const id = countryAt(x, y);                       // its note goes with the pointer
      over = id || null;
      hooks.tip(id && {place: id}, {x, y: y - 4, r: 18}, {w: W, h: H});
      return;
    }
    if ((near && near.dot) === over) return;
    over = near && near.dot;
    host.classList.toggle("is-near", Boolean(near && near.dot.clinic));
    hooks.tip(near && {dot: near.dot}, near && {x: near.x, y: near.y - near.r, r: 2 * near.r}, {w: W, h: H});
  }
  /** The treatment centre nearest a point of the screen, within a finger's reach or a pointer's. */
  function centreAt(x, y, reach) {
    let near = null, least = reach;
    for (const q of lights) { const away = Math.hypot(q.x - x, q.y - y); if (q.dot.clinic && away <= Math.max(least, near ? 0 : q.r) && (!near || away < least)) { least = away; near = q; } }
    return near && near.dot.clinic;
  }
  /** The country at a point of the screen, by its number, or nothing at sea and off the globe. */
  function countryAt(x, y) {
    const set = fine || coarse, to = projection().invert([x, y]);
    if (!set || !to || !Number.isFinite(to[0]) || (at.mode === "globe" && Math.hypot(x - W / 2, y - H / 2) > globeR() * at.k)) return "";
    const by = ([w, s, e, n]) => to[0] > w && to[0] < e && to[1] > s && to[1] < n;
    const f = set.countries.find((c) => c.id !== undefined && by(boxOf(c)) && d3.geoContains(c, to));
    return f ? number(f) : "";
  }
  /** The box about a country and a little over, so that only the few near a point are looked at
   * closely. The outlines are cut where the days change, so no box runs across that line. */
  function boxOf(f) {
    if (!f.box) {
      const {type, coordinates} = f.geometry, points = (type === "Polygon" ? coordinates : coordinates.flat()).flat();
      const ends = (i) => points.reduce(([a, b], q) => [Math.min(a, q[i]), Math.max(b, q[i])], [Infinity, -Infinity]);
      const [w, e] = ends(0), [s, n] = ends(1);
      f.box = [w - 2, s - 2, e + 2, n + 2];
    }
    return f.box;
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
    if (at.mode === "flat" && at.k < 1.02) at.lat = LEVEL;
    touch(); draw();
  }
  function halt() { cancelAnimationFrame(flight); flight = 0; }
  /** Turn and zoom to a place. A long way at a close zoom rises on the way, so the reader
   * sees where the map has gone. */
  function fly(to) {
    halt(); stood = null;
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
    if (e.button || e.target.closest("button, a")) return;
    halt();
    held.set(e.pointerId, [e.clientX, e.clientY]);
    dragged = false; speed = [0, 0]; last = performance.now(); pinch = 0;
  });
  window.addEventListener("pointermove", (e) => {
    const was = held.get(e.pointerId);
    if (!was) return;
    const dx = e.clientX - was[0], dy = e.clientY - was[1];
    if (!dragging && Math.hypot(dx, dy) < 4 && held.size === 1) return;
    if (!dragging) { dragging = dragged = true; stood = null; hover(null); host.classList.add("is-held"); }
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
    if (!e.ctrlKey && !e.metaKey && hooks.scrolls()) { hooks.hint(); return; }
    e.preventDefault(); halt(); stood = null; hover(null);
    const box = host.getBoundingClientRect();
    zoomAt(Math.exp(-Math.max(-60, Math.min(60, e.deltaY * (e.deltaMode ? 20 : 1))) * (e.ctrlKey ? 0.012 : 0.0045)), e.clientX - box.left, e.clientY - box.top);
  }, {passive: false});
  host.addEventListener("dblclick", (e) => {
    if (e.target.closest("button, .mark")) return;
    const box = host.getBoundingClientRect(), to = projection().invert([e.clientX - box.left, e.clientY - box.top]);
    if (to && Number.isFinite(to[0])) fly({lon: to[0], lat: to[1], k: at.k * 2});
  });
  host.addEventListener("click", (e) => {
    if (dragged || e.target.closest("button, .mark")) return;
    const box = host.getBoundingClientRect();
    if (model.view === "chain") {
      const c = centreAt(e.clientX - box.left, e.clientY - box.top, e.pointerType === "touch" ? 18 : REACH);
      hooks.pick(c ? {kind: "clinic", i: c.i} : null);
      return;
    }
    const code = model.known.get(countryAt(e.clientX - box.left, e.clientY - box.top));
    hooks.pick(code ? {kind: "country", code} : null);
  });
  host.addEventListener("keydown", (e) => {
    const turn = 14 / Math.sqrt(at.k) / Math.max(1, at.k / 4);
    const ways = {ArrowLeft: {lon: at.lon - turn}, ArrowRight: {lon: at.lon + turn}, ArrowUp: {lat: at.lat + turn}, ArrowDown: {lat: at.lat - turn}};
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (ways[e.key]) { halt(); stood = null; put(ways[e.key]); }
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
  const FLAT = {lon: 10, lat: LEVEL, k: 1};
  /** Where a view opens: on a side of its own, or the middle of what it draws, with the
   * countries it asks to be taken in (``wide``) as marks at theirs. Shaded countries are seen
   * whole, so they are never opened on from close by. */
  function opens() {
    if (at.mode === "flat") {
      // The same place at the same size on the screen, where the globe would look at it closely.
      const flat = model.facing && model.view === "chain" && model.facing.k >= 1.6 ? projection().scale() / at.k : 0;
      return flat ? {lon: model.facing.lon, lat: model.facing.lat, k: model.facing.k * globeR() / flat} : FLAT;
    }
    if (model.facing) return model.facing;
    const more = (coarse ? coarse.countries : []).filter((f) => model.wide.has(number(f)))
      .map((f) => { const [lon, lat] = d3.geoCentroid(f); return {site: {lon, lat}, mark: {dim: false, rank: 4}}; });
    const firm = model.points.filter((q) => !q.loose), lead = firm.length ? firm : model.items.length ? model.items : model.points;
    const to = core.opening([...lead, ...more], {front: more.length > 0, lean: firm.length ? 32 : 50});
    return model.parts.length ? {...to, k: 1} : to;
  }
  /** In sight, and far enough round to be named: a shaded country has only its name to go by. */
  const legible = (site) => inSight(site) && (at.mode === "flat" || depth(site) > NAMED);
  /** In sight, and not so near the rim that it is hard to make out. */
  const plain = (site) => inSight(site) && (at.mode === "flat" || depth(site) > 0.3);
  /** Turn to the trial sites being read, where most of them are out of sight. */
  function frameUp() {
    const all = (some) => some.reduce((n, {mark}) => n + mark.n, 0);
    if (all(model.points.filter(({site}) => plain(site))) < 0.6 * all(model.points)) home();
  }
  function home() { const to = opens(); fly(to); stood = to; }
  /** Whether a view newly turned to should go to its own place: always where the reader has left the
   * map as the last view put it, unless it is as good as there, and else only where the reader
   * would see none of what weighs most. */
  function strayed(next) {
    if (!stood) return core.lost(next.points.length ? named() : next.items, plain, next.parts.length ? 1 : 3);
    const to = opens();
    return core.angle(stood, to) > 12 * RAD || Math.abs(Math.log(to.k / stood.k)) > 0.2;
  }

  // ---- What the frame calls

  const watch = new ResizeObserver(() => {
    const box = host.getBoundingClientRect();
    if (!box.width || !box.height) return;
    W = Math.round(box.width); H = Math.round(box.height); ratio = Math.min(2, window.devicePixelRatio || 1);
    for (const c of [canvas, above]) { c.width = W * ratio; c.height = H * ratio; c.style.width = `${W}px`; c.style.height = `${H}px`; }
    layer.setAttribute("viewBox", `0 0 ${W} ${H}`);
    colours = null; draw();
  });
  watch.observe(host);

  return {
    /** Draw a view: its sites with their marks, its trial sites, its countries, and what is
     * being read. A view with a side of the globe of its own turns to it, and leaving that view
     * turns back. So does a view whose heaviest places are all round the other side. ``stage`` is
     * what the view draws and not how it is filtered. */
    show(next) {
      const first = !model || model.ticker !== next.ticker || at.mode !== next.mode, was = model, fresh = first || was.stage !== next.stage;
      model = next;
      if (fresh) sides = new Map();                 // names are placed anew for what is newly drawn
      if (first) { halt(); at.mode = next.mode; early = !coarse; stood = opens(); Object.assign(at, stood); }
      else if (was.facing !== next.facing && (at.mode === "globe" || next.view === "chain")) home();
      else if (fresh && strayed(next)) home();
      hover(null); draw();
    },
    fly, home, see, frameUp, room,
    zoom(factor) { fly({k: at.k * factor}); },
    repaint() { colours = null; draw(); },
    where: () => ({...at}),
  };
}
