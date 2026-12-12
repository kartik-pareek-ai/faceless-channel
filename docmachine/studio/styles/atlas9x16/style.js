// ATLAS: history and geography on an antique map. Teal sea, parchment land, ink coastlines, a red
// pen for routes and armies, gold for names. Real coastlines from Natural Earth (public domain).
// Every view is a camera { lon, lat, span } (span = degrees of longitude across the frame).
import { clamp, lerp, seg, ease, fbm, hash, rng, mix, alpha, wrap, fit, spaced, rrect, circle, radial, linear, partialPath, smoothPts, fmtNum, rgbOf } from '/studio/core/kit.js';

export const fonts = ['600 80px DocSerif', 'italic 500 60px DocSerif', '500 30px Jost', '600 30px Jost', '300 80px Jost'];
export const crossfade = 0.8;
const C = { sea: '#16343b', sea2: '#0d242a', land: '#e6d3a6', land2: '#c9b182', ink: '#3a2c1d', paper: '#efe3c6', red: '#b8322a', gold: '#c99a3e', cream: '#f5ecd6', dim: '#8aa3a6', blue: '#2f6f8a' };
const PALETTE = ['#b8322a', '#2f6f8a', '#7a5a2b', '#4f7a3a', '#6b3f7a', '#c47a1d'];
let WORLD = null;
const shared = new Map();
function once(key, make) { if (!shared.has(key)) { if (shared.size > 30) shared.delete(shared.keys().next().value); shared.set(key, make()); } return shared.get(key); }

// era: 'ancient' (script.json top level, or one scene's show.era) hides today's borders and country names,
// so a Roman or medieval film shows only the coast, your own labels and your own regions.
let FILM_ERA = 'modern', SCENE_ERA = null;
export async function load(o = {}) { FILM_ERA = o.film?.era || 'modern';
  WORLD = await fetch('/studio/styles/atlas/world.json').then((r) => r.json());
  for (const poly of WORLD.land) poly.bb = bbox(poly[0]);
  for (const k in WORLD.countries) for (const poly of WORLD.countries[k].polys) poly.bb = bbox(poly[0]);
}
function bbox(r) { let a = 180, b = 90, c = -180, d = -90; for (const [x, y] of r) { if (x < a) a = x; if (x > c) c = x; if (y < b) b = y; if (y > d) d = y; } return [a, b, c, d]; }

// ---------------------------------------------------------------- camera and projection
const D2R = Math.PI / 180;
/** camera at time t: p.view, optionally gliding to p.to between p.moveAt and p.moveEnd (or across the scene) */
function camera(s, t, p) {
  const A = { lon: 0, lat: 20, span: 360, ...(p.view || {}) }, B = p.to ? { ...A, ...p.to } : null;
  if (!B) { const z = 1 - 0.035 * ease.sine(t / s.dur); return { ...A, span: A.span * z }; }
  const a = p.moveAt ? s.at(p.moveAt, 0, 0.6) : 0.6, b = p.moveEnd ? s.at(p.moveEnd, a, s.voice) : Math.max(a + 2.5, s.voice - 0.8), k = ease.inOut(seg(t, a, b));
  return { lon: lerp(A.lon, B.lon, k), lat: lerp(A.lat, B.lat, k), span: Math.exp(lerp(Math.log(A.span), Math.log(B.span), k)) };
}
function projector(s, cam) {
  const cl = Math.cos(clamp(cam.lat, -70, 70) * D2R), sc = s.W / (cam.span * cl);
  const P = (lon, lat) => { let d = lon - cam.lon; if (d > 180) d -= 360; if (d < -180) d += 360; return [s.W / 2 + d * sc * cl, s.H / 2 - (lat - cam.lat) * sc]; };
  P.scale = sc; P.cl = cl;
  P.visible = (bb) => { const pad = 2; const x0 = cam.lon - cam.span / 2 - pad, x1 = cam.lon + cam.span / 2 + pad, hh = s.H / sc / 2 + pad; return cam.span > 300 || (bb[2] >= x0 && bb[0] <= x1 && bb[3] >= cam.lat - hh && bb[1] <= cam.lat + hh); };
  return P;
}
function tracePoly(c, P, poly, step) {
  for (const ring of poly) { let px = -1e9, py = -1e9, first = true, lastLon = null;
    for (let i = 0; i < ring.length; i++) { const [lon, lat] = ring[i];
      const [x, y] = P(lon, lat);
      if (lastLon != null && Math.abs(lon - lastLon) > 180) first = true;   // don't draw across the date line
      lastLon = lon;
      if (first) { c.moveTo(x, y); first = false; px = x; py = y; continue; }
      if (i < ring.length - 1 && Math.abs(x - px) + Math.abs(y - py) < step) continue;
      c.lineTo(x, y); px = x; py = y; }
    c.closePath(); }
}

// ---------------------------------------------------------------- the map itself
function paperTexture(W, H) {
  return once(`paper:${W}`, () => { const w = W >> 2, h = H >> 2, cv = new OffscreenCanvas(w, h), g = cv.getContext('2d'), im = g.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = 0.5 + (fbm(x / 60, y / 60, 3, 4) - 0.5) * 0.9 + (hash(x, y) - 0.5) * 0.18, i = (y * w + x) * 4; im.data[i] = im.data[i + 1] = im.data[i + 2] = 255 * clamp(v); im.data[i + 3] = 255; }
    g.putImageData(im, 0, 0); return cv; });
}
/** draws sea, graticule, land, borders. o.highlight = [{iso:[...], color, k}] */
function drawMap(c, s, t, cam, o = {}) {
  const P = projector(s, cam), step = 1.2 * s.u, ancient = (o.era || SCENE_ERA || FILM_ERA) === 'ancient';
  if (ancient) o = { borders: false, names: false, ...o };
  c.fillStyle = radial(c, s.W / 2, s.H / 2, s.W * 0.75, [[0, C.sea], [1, C.sea2]]); c.fillRect(0, 0, s.W, s.H);
  // graticule
  const gs = cam.span > 120 ? 30 : cam.span > 40 ? 10 : cam.span > 12 ? 5 : 1;
  c.strokeStyle = alpha(C.cream, 0.08); c.lineWidth = 1 * s.u; c.beginPath();
  for (let lon = -180; lon <= 180; lon += gs) { const [x] = P(lon, 0); if (x > -10 && x < s.W + 10) { c.moveTo(x, 0); c.lineTo(x, s.H); } }
  for (let lat = -80; lat <= 80; lat += gs) { const [, y] = P(cam.lon, lat); if (y > -10 && y < s.H + 10) { c.moveTo(0, y); c.lineTo(s.W, y); } }
  c.stroke();
  // land: a soft shadow in the sea, then parchment, then the ink coast
  c.beginPath(); for (const poly of WORLD.land) if (P.visible(poly.bb)) tracePoly(c, P, poly, step);
  c.save(); c.shadowColor = 'rgba(0,0,0,.45)'; c.shadowBlur = 18 * s.u; c.fillStyle = C.land; c.fill('evenodd'); c.restore();
  c.save(); c.clip('evenodd'); c.fillStyle = C.land; c.fillRect(0, 0, s.W, s.H);
  c.globalCompositeOperation = 'multiply'; c.globalAlpha = 0.32; c.drawImage(paperTexture(s.W, s.H), 0, 0, s.W, s.H); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
  // highlighted countries (inside the land clip)
  for (const h of o.highlight || []) { if (h.k <= 0) continue; c.beginPath(); for (const iso of h.iso) { const ct = WORLD.countries[iso]; if (!ct) continue; for (const poly of ct.polys) if (P.visible(poly.bb)) tracePoly(c, P, poly, step); }
    c.fillStyle = alpha(h.color || C.red, 0.68 * h.k); c.fill('evenodd'); }
  // borders
  if (o.borders !== false) { c.beginPath(); for (const k in WORLD.countries) for (const poly of WORLD.countries[k].polys) if (P.visible(poly.bb)) tracePoly(c, P, poly, step * 1.5); c.strokeStyle = alpha(C.ink, cam.span > 200 ? 0.18 : 0.45); c.lineWidth = 1.2 * s.u; c.setLineDash([4 * s.u, 3 * s.u]); c.stroke(); c.setLineDash([]); }
  c.restore();
  c.beginPath(); for (const poly of WORLD.land) if (P.visible(poly.bb)) tracePoly(c, P, poly, step); c.strokeStyle = alpha(C.ink, 0.85); c.lineWidth = 1.4 * s.u; c.stroke();
  // highlighted outlines on top
  for (const h of o.highlight || []) { if (h.k <= 0) continue; c.beginPath(); for (const iso of h.iso) { const ct = WORLD.countries[iso]; if (!ct) continue; for (const poly of ct.polys) if (P.visible(poly.bb)) tracePoly(c, P, poly, step); } c.strokeStyle = alpha(h.color || C.red, h.k); c.lineWidth = 2.4 * s.u; c.stroke(); }
  // country names when zoomed in
  if (o.names !== false && cam.span < 75) { const fs = clamp(900 / cam.span, 16, 34) * s.u; c.save(); c.font = `600 ${fs}px Jost`; c.fillStyle = alpha(C.ink, 0.42); c.textAlign = 'center';
    for (const k in WORLD.countries) { const ct = WORLD.countries[k], [x, y] = P(ct.c[0], ct.c[1]); if (x < 60 || x > s.W - 60 || y < 60 || y > s.H - 60 || !ct.name) continue; spaced(c, ct.name.toUpperCase(), x, y, 4 * s.u, 'center'); } c.restore(); }
  // rivers
  if (cam.span < 90) { c.strokeStyle = alpha(C.blue, 0.6); c.lineWidth = 1.4 * s.u; c.beginPath(); for (const r of WORLD.rivers) { r.pts.forEach(([lon, lat], i) => { const [x, y] = P(lon, lat); if (i) c.lineTo(x, y); else c.moveTo(x, y); }); } c.stroke(); }
  return P;
}
/** paper edge, vignette and grain over a finished map */
function finishMap(c, s) {
  c.fillStyle = radial(c, s.W / 2, s.H / 2, s.W * 0.7, [[0.6, 'rgba(20,12,4,0)'], [1, 'rgba(20,12,4,.55)']]); c.fillRect(0, 0, s.W, s.H);
}

// ---------------------------------------------------------------- map furniture
function drawPhotoCard(c, s, t, p, k) {
  if (k <= 0) return;
  const img = p.image ? s.image(p.image) : null;
  if (!img) return; // photo na mile to map hi dikhega (fallback)
  const vw = img.width || 1, vh = img.height || 1;
  const maxW = s.W * 0.78, maxH = s.H * 0.30;
  const scale = Math.min(maxW / vw, maxH / vh);
  const iw = vw * scale, ih = vh * scale;
  const x = (s.W - iw) / 2, y = s.H * 0.30 + (1 - ease.out(k)) * 26 * s.u;
  c.save();
  c.globalAlpha = k; c.translate((1 - k) * 40 * s.u, 0);
  c.shadowColor = 'rgba(0,0,0,.55)'; c.shadowBlur = 26 * s.u;
  c.fillStyle = C.paper;
  rrect(c, x - 12 * s.u, y - 12 * s.u, iw + 24 * s.u, ih + 24 * s.u, 8 * s.u); c.fill();
  c.shadowBlur = 0;
  c.save();
  rrect(c, x, y, iw, ih, 4 * s.u); c.clip();
  c.drawImage(img, x, y, iw, ih);
  // halka sepia/parchment jaisa rang taaki photo map ke saath mile
  c.globalCompositeOperation = 'multiply'; c.globalAlpha = k * 0.18; c.fillStyle = '#d9c08a'; c.fillRect(x, y, iw, ih);
  c.globalCompositeOperation = 'source-over'; c.globalAlpha = k;
  c.fillStyle = 'rgba(20,12,4,0.12)'; c.fillRect(x, y, iw, ih * 0.12);
  c.restore();
  c.strokeStyle = alpha(C.ink, 0.7); c.lineWidth = 1.6 * s.u;
  rrect(c, x, y, iw, ih, 4 * s.u); c.stroke();
  if (p.caption) {
    c.font = `italic 500 ${30 * s.u}px DocSerif`; c.textAlign = 'center';
    const cw = c.measureText(p.caption).width;
    const bx = (s.W - cw) / 2 - 16 * s.u, bw = cw + 32 * s.u, by = y + ih + 12 * s.u;
    c.fillStyle = alpha(C.paper, 0.92); rrect(c, bx, by, bw, 46 * s.u, 6 * s.u); c.fill();
    c.fillStyle = C.ink; c.fillText(p.caption, s.W / 2, by + 32 * s.u);
  }
  c.restore();
}
function label(c, s, P, l, k) {
  if (k <= 0) return; const [x, y] = P(l.lon, l.lat), kind = l.kind || 'city';
  c.save(); c.globalAlpha = k;
  if (kind === 'city') { c.fillStyle = C.ink; circle(c, x, y, 6 * s.u * ease.back(k)); c.fill(); c.strokeStyle = C.cream; c.lineWidth = 2 * s.u; c.stroke(); }
  const size = (kind === 'region' ? 46 : kind === 'sea' ? 36 : 38) * s.u * (l.size ?? 1);
  c.font = kind === 'sea' ? `italic 600 ${size}px DocSerif` : `700 ${size}px DocSerif`;
  const dx = kind === 'city' ? (l.side === 'left' ? -16 : 16) * s.u : 0, align = kind === 'city' ? (l.side === 'left' ? 'right' : 'left') : 'center', dy = kind === 'city' ? 12 * s.u : 0;
  const txt = kind === 'region' ? l.name.toUpperCase() : l.name;
  c.lineJoin = 'round'; c.lineWidth = 7 * s.u; c.strokeStyle = kind === 'sea' ? alpha(C.sea, 0.8) : alpha(C.paper, 0.85); c.fillStyle = kind === 'sea' ? alpha(C.cream, 0.85) : C.ink;
  if (kind === 'region') { c.font = `600 ${size}px DocSerif`; c.strokeText && 0; spaced(c, txt, x, y + dy, 8 * s.u, 'center'); }
  else { c.textAlign = align; c.strokeText(txt, x + dx, y + dy); c.fillText(txt, x + dx, y + dy); }
  if (l.note) { c.font = `500 ${24 * s.u}px Jost`; c.fillStyle = alpha(C.ink, 0.8); c.strokeText(l.note.toUpperCase(), x + dx, y + dy + 34 * s.u); c.fillText(l.note.toUpperCase(), x + dx, y + dy + 34 * s.u); }
  c.restore();
}
/** a route that inks itself in; returns the tip point */
function route(c, s, P, r, k, color) {
  const pts = smoothPts(r.pts.map(([lo, la]) => P(lo, la)), 10); if (k <= 0 || pts.length < 2) return pts[0];
  c.save(); c.strokeStyle = color || C.red; c.lineWidth = (r.width ?? 4) * s.u; c.lineCap = 'round'; c.lineJoin = 'round'; if (r.dash !== false) c.setLineDash([14 * s.u, 9 * s.u]);
  const tip = partialPath(c, pts, k); c.stroke(); c.restore(); return { tip, pts };
}
/** a thick military arrow that grows along its path */
function arrow(c, s, P, a, k, color) {
  if (k <= 0) return; const raw = smoothPts(a.pts.map(([lo, la]) => P(lo, la)), 12); const n = Math.max(2, Math.floor(raw.length * k)), pts = raw.slice(0, n);
  if (k < 1) { const f = raw.length * k - (n - 1), p0 = raw[n - 1], p1 = raw[Math.min(raw.length - 1, n)]; pts[n - 1] = [lerp(p0[0], p1[0], f), lerp(p0[1], p1[1], f)]; }
  const w0 = (a.width ?? 26) * s.u, L = [], R = [];
  for (let i = 0; i < pts.length; i++) { const p = pts[i], q = pts[Math.min(pts.length - 1, i + 1)], o = pts[Math.max(0, i - 1)], dx = q[0] - o[0], dy = q[1] - o[1], d = Math.hypot(dx, dy) || 1, w = w0 * (0.55 + 0.45 * i / pts.length);
    L.push([p[0] - dy / d * w / 2, p[1] + dx / d * w / 2]); R.push([p[0] + dy / d * w / 2, p[1] - dx / d * w / 2]); }
  const e = pts[pts.length - 1], b = pts[Math.max(0, pts.length - 4)], dx = e[0] - b[0], dy = e[1] - b[1], d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d, hw = w0 * 1.1;
  c.save(); c.beginPath(); c.moveTo(L[0][0], L[0][1]); L.forEach((p) => c.lineTo(p[0], p[1]));
  c.lineTo(e[0] - uy * hw, e[1] + ux * hw); c.lineTo(e[0] + ux * hw * 1.3, e[1] + uy * hw * 1.3); c.lineTo(e[0] + uy * hw, e[1] - ux * hw);
  for (let i = R.length - 1; i >= 0; i--) c.lineTo(R[i][0], R[i][1]); c.closePath();
  c.fillStyle = alpha(color || C.red, 0.82); c.shadowColor = 'rgba(0,0,0,.35)'; c.shadowBlur = 10 * s.u; c.fill(); c.shadowBlur = 0; c.strokeStyle = alpha(C.ink, 0.6); c.lineWidth = 1.5 * s.u; c.stroke(); c.restore();
}
function marker(c, s, x, y, mode, angle) {
  c.save(); c.translate(x, y); c.rotate(angle || 0); c.fillStyle = C.ink; c.strokeStyle = C.cream; c.lineWidth = 2 * s.u; const u = s.u;
  if (mode === 'ship') { c.beginPath(); c.moveTo(-22 * u, -6 * u); c.lineTo(22 * u, -6 * u); c.lineTo(14 * u, 6 * u); c.lineTo(-16 * u, 6 * u); c.closePath(); c.fill(); c.stroke(); c.rotate(-(angle || 0)); c.beginPath(); c.moveTo(0, -8 * u); c.lineTo(0, -40 * u); c.lineTo(18 * u, -14 * u); c.closePath(); c.fillStyle = C.cream; c.fill(); c.strokeStyle = C.ink; c.stroke(); }
  else if (mode === 'plane') { c.beginPath(); c.moveTo(24 * u, 0); c.lineTo(-18 * u, -6 * u); c.lineTo(-24 * u, 0); c.lineTo(-18 * u, 6 * u); c.closePath(); c.fill(); c.beginPath(); c.moveTo(2 * u, 0); c.lineTo(-10 * u, -24 * u); c.lineTo(-4 * u, 0); c.lineTo(-10 * u, 24 * u); c.closePath(); c.fill(); }
  else { c.beginPath(); c.arc(0, 0, 11 * u, 0, 7); c.fill(); c.stroke(); c.fillStyle = C.red; c.beginPath(); c.arc(0, 0, 5 * u, 0, 7); c.fill(); }
  c.restore();
}
function kicker(c, s, text, x, y, a, align = 'left', col = C.gold) { c.save(); c.globalAlpha = a; c.fillStyle = col; c.font = `600 ${25 * s.u}px Jost`; const txt = String(text).toUpperCase(), tw = c.measureText(txt).width, maxW = s.W * 0.88, sp = txt.length > 1 ? Math.max(0, Math.min(6 * s.u, (maxW - tw) / (txt.length - 1))) : 0; spaced(c, txt, x, y, sp, align); c.restore(); }
/** a parchment card in a corner: title + year/subtitle */
function cartouche(c, s, t, at, title, sub, pos = 'tl') {
  const k = s.life(t, at, 0.8); if (k <= 0 || !title) return;
  c.save();
  c.font = `600 ${52 * s.u}px DocSerif`; const tw0 = c.measureText(title).width;
  c.font = `600 ${25 * s.u}px Jost`; const subU = sub ? String(sub).toUpperCase() : '', sw0 = sub ? c.measureText(subU).width : 0;
  const maxW = s.W - 140 * s.u;
  const w = Math.min(maxW, Math.max(tw0, sub ? sw0 + 6 * s.u * subU.length : 0) + 90 * s.u), h = (sub ? 128 : 96) * s.u;
  const avail = w - 90 * s.u;
  const tSize = tw0 > avail ? 52 * s.u * avail / tw0 : 52 * s.u;
  let subSize = 25 * s.u, subSpace = 6 * s.u;
  if (sub && sw0 + subSpace * subU.length > avail) { subSpace = Math.max(0, (avail - sw0) / Math.max(1, subU.length - 1)); if (sw0 + subSpace * Math.max(0, subU.length - 1) > avail) subSize *= avail / Math.max(1, sw0); }
  const x = pos.includes('r') ? s.W - w - 70 * s.u : 70 * s.u, y = pos.includes('b') ? s.H - h - 70 * s.u : 70 * s.u;
  c.globalAlpha = k; c.translate(0, (1 - k) * -14 * s.u); c.fillStyle = alpha(C.paper, 0.94); c.shadowColor = 'rgba(0,0,0,.4)'; c.shadowBlur = 20 * s.u; rrect(c, x, y, w, h, 6 * s.u); c.fill(); c.shadowBlur = 0;
  c.strokeStyle = alpha(C.ink, 0.6); c.lineWidth = 1.5 * s.u; rrect(c, x + 8 * s.u, y + 8 * s.u, w - 16 * s.u, h - 16 * s.u, 4 * s.u); c.stroke();
  c.fillStyle = C.ink; c.textAlign = 'left'; c.font = `600 ${tSize}px DocSerif`; c.fillText(title, x + 45 * s.u, y + 66 * s.u);
  if (sub) { c.save(); c.globalAlpha = k; c.fillStyle = C.red; c.font = `600 ${subSize}px Jost`; spaced(c, subU, x + 45 * s.u, y + 104 * s.u, subSpace, 'left'); c.restore(); }
  c.restore();
}
function compass(c, s, x, y, r, rot = 0) {
  c.save(); c.translate(x, y); c.rotate(rot); c.strokeStyle = alpha(C.cream, 0.6); c.fillStyle = alpha(C.cream, 0.5); c.lineWidth = 1.2 * s.u;
  circle(c, 0, 0, r); c.stroke(); circle(c, 0, 0, r * 0.82); c.stroke();
  for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, l = i % 2 ? r * 0.55 : r * 1.05; c.beginPath(); c.moveTo(Math.cos(a - 0.12) * r * 0.14, Math.sin(a - 0.12) * r * 0.14); c.lineTo(Math.cos(a) * l, Math.sin(a) * l); c.lineTo(Math.cos(a + 0.12) * r * 0.14, Math.sin(a + 0.12) * r * 0.14); c.closePath(); c.fill(); }
  c.font = `600 ${r * 0.3}px DocSerif`; c.textAlign = 'center'; c.fillStyle = alpha(C.cream, 0.8); c.fillText('N', 0, -r * 1.15); c.restore();
}
// ---------------------------------------------------------------- the battlefield (a close tactical map)
// Field coordinates: x 0-100 left to right, y 0-56 top to bottom (16:9). Units are blocks of soldiers.
function fieldTexture(W, H) {
  return once(`field:${W}`, () => { const w = W >> 2, h = H >> 2, cv = new OffscreenCanvas(w, h), g = cv.getContext('2d'), im = g.createImageData(w, h), a = rgbOf(C.land), b = rgbOf('#b9a36f'), gr = rgbOf('#9aa06a');
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const n = fbm(x / 90, y / 90, 4, 7), m = fbm(x / 30 + 9, y / 30, 3, 3), i = (y * w + x) * 4, k = clamp((n - 0.42) * 2.2), q = clamp((m - 0.55) * 3) * 0.35, gn = (hash(x, y) - 0.5) * 10;
      for (let j = 0; j < 3; j++) im.data[i + j] = a[j] * (1 - k) + b[j] * k + (gr[j] - a[j]) * q + gn; im.data[i + 3] = 255; }
    g.putImageData(im, 0, 0); return cv; });
}
function keyed(s, t, path, base) {
  let st = { a: 1, rot: 0, ...base, ...path[0] };
  for (let i = 1; i < path.length; i++) { const k = path[i], t0 = k.at ? s.at(k.at, 0, k.time ?? s.voice * i / path.length) : (k.time ?? s.voice * i / path.length), e = ease.inOut(seg(t, t0, t0 + (k.dur ?? 2.6)));
    if (e <= 0) break; const nx = { ...st }; for (const key of ['x', 'y', 'rot', 'w', 'h', 'a']) if (k[key] != null) nx[key] = lerp(st[key] ?? k[key], k[key], e); st = nx; }
  return st;
}
function unitBlock(c, s, F, u, st, color, t, k) {
  if (k <= 0 || st.a <= 0.01) return; const sc = F.scale, w = (st.w ?? u.w ?? 8) * sc, h = (st.h ?? u.h ?? 3) * sc, [x, y] = F(st.x, st.y);
  c.save(); c.globalAlpha = k * st.a; c.translate(x, y); c.rotate((st.rot || 0) * D2R);
  c.shadowColor = 'rgba(30,18,6,.45)'; c.shadowBlur = 8 * s.u; c.shadowOffsetY = 4 * s.u; c.fillStyle = alpha(color, 0.9); c.fillRect(-w / 2, -h / 2, w, h); c.shadowBlur = 0; c.shadowOffsetY = 0;
  const gap = 0.95 * sc, cols = Math.max(2, Math.floor(w / gap)), rows = Math.max(1, Math.floor(h / gap)); c.fillStyle = alpha(C.cream, 0.55);
  for (let r = 0; r < rows; r++) for (let q = 0; q < cols; q++) { const jx = Math.sin(t * 6 + q * 1.7 + r) * 0.06 * gap, px = -w / 2 + (q + 0.5) * w / cols + jx, py = -h / 2 + (r + 0.5) * h / rows;
    if (u.kind === 'cav') { c.beginPath(); c.moveTo(px - gap * 0.28, py + gap * 0.2); c.lineTo(px, py - gap * 0.25); c.lineTo(px + gap * 0.28, py + gap * 0.2); c.closePath(); c.fill(); } else c.fillRect(px - gap * 0.16, py - gap * 0.16, gap * 0.32, gap * 0.32); }
  c.strokeStyle = alpha(C.ink, 0.85); c.lineWidth = 2 * s.u; c.strokeRect(-w / 2, -h / 2, w, h);
  c.restore();
  if (u.name && (st.label ?? true)) { c.save(); c.globalAlpha = k * st.a; c.font = `600 ${21 * s.u}px Jost`; c.textAlign = 'center'; c.lineJoin = 'round'; c.lineWidth = 6 * s.u; c.strokeStyle = alpha(C.paper, 0.9); c.fillStyle = C.ink;
    const ly = y + (u.labelBelow ? h / 2 + 30 * s.u : -h / 2 - 14 * s.u); c.strokeText(u.name.toUpperCase(), x, ly); c.fillText(u.name.toUpperCase(), x, ly); c.restore(); }
}
function dust(c, s, F, d, t, t0) {
  const k = seg(t, t0, t0 + 0.8) * (1 - seg(t, t0 + (d.dur ?? 6), t0 + (d.dur ?? 6) + 1.5)); if (k <= 0) return; const [x, y] = F(d.x, d.y), R = (d.r ?? 5) * F.scale;
  c.save(); for (let i = 0; i < 14; i++) { const a = i * 2.4 + t * 0.4, rr = R * (0.3 + 0.7 * hash(i, 3)), px = x + Math.cos(a) * rr * (d.wide ?? 1.6), py = y + Math.sin(a) * rr * 0.45;
    c.fillStyle = `rgba(214,196,160,${0.32 * k})`; circle(c, px, py, R * (0.35 + 0.25 * Math.sin(t * 1.3 + i))); c.fill(); } c.restore();
}
const timeOf = (s, x, i, n, from = 0.6) => (x && x.at ? s.at(x.at, 0, s.beat(i, n, from)) : x && x.name ? s.at(x.name, 0, s.beat(i, n, from)) : s.beat(i, n, from));

// ---------------------------------------------------------------- globe (sphere sampling of a baked map texture)
function globeTexture(highlights) {
  return once(`globe:${JSON.stringify(highlights)}`, () => {
    const w = 2048, h = 1024, cv = new OffscreenCanvas(w, h), g = cv.getContext('2d'), P = (lon, lat) => [(lon + 180) / 360 * w, (90 - lat) / 180 * h];
    g.fillStyle = C.sea; g.fillRect(0, 0, w, h);
    g.strokeStyle = alpha(C.cream, 0.1); g.lineWidth = 1; for (let i = -180; i <= 180; i += 15) { g.beginPath(); g.moveTo(...P(i, 90)); g.lineTo(...P(i, -90)); g.stroke(); } for (let i = -75; i <= 75; i += 15) { g.beginPath(); g.moveTo(...P(-180, i)); g.lineTo(...P(180, i)); g.stroke(); }
    const path = (polys) => { g.beginPath(); for (const poly of polys) for (const ring of poly) { let last = null; ring.forEach(([lo, la], i) => { const [x, y] = P(lo, la); if (!i || (last != null && Math.abs(lo - last) > 180)) g.moveTo(x, y); else g.lineTo(x, y); last = lo; }); g.closePath(); } };
    path(WORLD.land); g.fillStyle = C.land; g.fill('evenodd');
    for (const hl of highlights) { path(hl.iso.flatMap((k) => WORLD.countries[k]?.polys || [])); g.fillStyle = mix(C.land, hl.color || C.red, 0.6); g.fill('evenodd'); }
    path(WORLD.land); g.strokeStyle = C.ink; g.lineWidth = 1.6; g.stroke();
    return { w, h, data: (() => { const d = g.getImageData(0, 0, w, h).data, o = new Uint8ClampedArray(w * h * 3); for (let i = 0; i < w * h; i++) { o[i * 3] = d[i * 4]; o[i * 3 + 1] = d[i * 4 + 1]; o[i * 3 + 2] = d[i * 4 + 2]; } return o; })() };
  });
}
function drawGlobe(c, s, x, y, r, lon0, lat0, tex) {
  const D = Math.min(800, Math.ceil(r * 2 / 16) * 16), cv = once(`gcv:${D}`, () => new OffscreenCanvas(D, D)), g = cv.getContext('2d'), im = g.createImageData(D, D), px = im.data;
  const cl = Math.cos(lat0 * D2R), sl = Math.sin(lat0 * D2R);
  for (let j = 0; j < D; j++) for (let i = 0; i < D; i++) {
    const nx = (i + 0.5) / D * 2 - 1, ny = -((j + 0.5) / D * 2 - 1), r2 = nx * nx + ny * ny; if (r2 > 1) continue;
    const nz = Math.sqrt(1 - r2), la = Math.asin(clamp(ny * cl + nz * sl, -1, 1)), lo = lon0 * D2R + Math.atan2(nx, nz * cl - ny * sl);
    let u = (lo / D2R + 180) / 360; u -= Math.floor(u); const v = (90 - la / D2R) / 180, tx = Math.floor(u * tex.w) % tex.w, ty = Math.min(tex.h - 1, Math.floor(v * tex.h)), k = (ty * tex.w + tx) * 3, o = (j * D + i) * 4;
    const shade = 0.35 + 0.65 * clamp(nx * -0.45 + ny * 0.35 + nz * 0.82);
    px[o] = tex.data[k] * shade; px[o + 1] = tex.data[k + 1] * shade; px[o + 2] = tex.data[k + 2] * shade; px[o + 3] = 255 * clamp((1 - Math.sqrt(r2)) * D / 2);
  }
  g.putImageData(im, 0, 0);
  c.save(); c.shadowColor = 'rgba(0,0,0,.6)'; c.shadowBlur = 40 * s.u; c.fillStyle = '#000'; circle(c, x, y, r * 0.99); c.fill(); c.restore();
  c.drawImage(cv, x - r, y - r, r * 2, r * 2);
  c.save(); c.fillStyle = radial(c, x - r * 0.3, y - r * 0.35, r * 1.3, [[0, 'rgba(255,248,230,.18)'], [0.5, 'rgba(255,248,230,0)']]); circle(c, x, y, r); c.fill(); c.strokeStyle = alpha(C.cream, 0.5); c.lineWidth = 1.5 * s.u; circle(c, x, y, r); c.stroke(); c.restore();
}

// ---------------------------------------------------------------- templates
export const templates = {
  /** The general map scene. p: { view, to, moveAt, highlight:[{iso:[...], color, at}], labels:[{name, lon, lat, kind, at, note, side}], routes:[{pts, at, color, dash}], arrows:[{pts, at, color, width}], title, sub } */
  map(c, s, t, p) {
    const cam = camera(s, t, p), hls = (p.highlight || []).map((h, i) => ({ ...h, k: ease.out(seg(t, timeOf(s, h, i, (p.highlight || []).length, 0.5) - 0.2, timeOf(s, h, i, (p.highlight || []).length, 0.5) + 0.8)) }));
    const P = drawMap(c, s, t, cam, { highlight: hls });
    (p.routes || []).forEach((r, i) => { const a = timeOf(s, r, i, p.routes.length, 0.8), b = r.until ? s.at(r.until, a, a + 3) : a + (r.dur ?? 2.6); const res = route(c, s, P, r, ease.inOut(seg(t, a, b)), r.color); if (r.mode && res?.tip) { const pts = res.pts, k = seg(t, a, b), j = Math.min(pts.length - 2, Math.floor(k * (pts.length - 1))); marker(c, s, res.tip[0], res.tip[1], r.mode, r.mode === 'ship' ? 0 : Math.atan2(pts[j + 1][1] - pts[j][1], pts[j + 1][0] - pts[j][0])); } });
    (p.arrows || []).forEach((a, i) => { const at = timeOf(s, a, i, p.arrows.length, 0.8); arrow(c, s, P, a, ease.inOut(seg(t, at, at + (a.dur ?? 2))), a.color || PALETTE[i % PALETTE.length]); });
    (p.labels || []).forEach((l, i) => label(c, s, P, l, s.life(t, timeOf(s, l, i, p.labels.length, 0.5), 0.6)));
    drawPhotoCard(c, s, t, p, s.life(t, 0.8, 0.8));
    finishMap(c, s); if (p.title) cartouche(c, s, t, 0.4, p.title, p.sub, p.titlePos || 'tl');
  },
  /** A battle on a close tactical map, in the style of animated history channels: blocks of soldiers that march, wheel and break as the narration names each move. p: { title, sub, view:{x, y, zoom}, to:{x, y, zoom}, moveAt, river:{pts:[[x,y]], name}, hills:[{x, y, r, name}], sides:{a:{name, color}, b:{name, color}}, units:[{name, side, kind:'inf'|'cav', w, h, path:[{x, y, rot, w, h, a, at, dur}]}], arrows:[{pts:[[x,y]], side, at, width}], clash:[{x, y, r, at, dur}] } */
  tactical(c, s, t, p) {
    const V = { x: 50, y: 28, zoom: 1, ...(p.view || {}) }, T = p.to ? { ...V, ...p.to } : null;
    let cam = V; if (T) { const a = p.moveAt ? s.at(p.moveAt, 0, 1) : 1, e = ease.inOut(seg(t, a, a + (p.moveDur ?? 4))); cam = { x: lerp(V.x, T.x, e), y: lerp(V.y, T.y, e), zoom: lerp(V.zoom, T.zoom, e) }; }
    const sc = s.W / (100 / cam.zoom) * (1 + 0.02 * ease.sine(t / s.dur)), F = (x, y) => [s.W / 2 + (x - cam.x) * sc, s.H / 2 + (y - cam.y) * sc]; F.scale = sc;
    const [ox, oy] = F(0, 0); c.fillStyle = C.land; c.fillRect(0, 0, s.W, s.H); c.drawImage(fieldTexture(s.W, s.H), ox, oy, 100 * sc, 56.25 * sc);
    c.save(); c.globalCompositeOperation = 'multiply'; c.globalAlpha = 0.3; c.drawImage(paperTexture(s.W, s.H), 0, 0, s.W, s.H); c.restore();
    for (const hl of p.hills || []) { const [x, y] = F(hl.x, hl.y); c.save(); c.strokeStyle = alpha(C.ink, 0.28); c.lineWidth = 1.4 * s.u; for (let i = 1; i <= 4; i++) { c.beginPath(); c.ellipse(x, y, hl.r * sc * i / 4, hl.r * sc * i / 4 * 0.62, 0.2, 0, 7); c.stroke(); }
      if (hl.name) { c.font = `italic 500 ${26 * s.u}px DocSerif`; c.fillStyle = alpha(C.ink, 0.7); c.textAlign = 'center'; c.fillText(hl.name, x, y + hl.r * sc * 0.62 + 32 * s.u); } c.restore(); }
    if (p.river) { const pts = smoothPts(p.river.pts.map(([x, y]) => F(x, y)), 12); c.save(); c.lineCap = 'round'; c.lineJoin = 'round';
      c.strokeStyle = alpha(C.sea, 0.35); c.lineWidth = (p.river.width ?? 3.2) * sc * 1.5; c.beginPath(); pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.stroke();
      c.strokeStyle = '#4f7f8c'; c.lineWidth = (p.river.width ?? 3.2) * sc; c.stroke(); c.strokeStyle = alpha(C.cream, 0.25); c.lineWidth = 1.5 * s.u; c.setLineDash([18 * s.u, 22 * s.u]); c.lineDashOffset = -t * 20 * s.u; c.stroke(); c.restore();
      if (p.river.name) { const m = pts[Math.floor(pts.length * (p.river.labelAt ?? 0.5))]; c.save(); c.font = `italic 600 ${30 * s.u}px DocSerif`; c.fillStyle = alpha(C.cream, 0.95); c.textAlign = 'center'; c.lineWidth = 6 * s.u; c.strokeStyle = alpha(C.sea, 0.8); c.strokeText(p.river.name, m[0] + (p.river.dx ?? 0) * sc, m[1]); c.fillText(p.river.name, m[0] + (p.river.dx ?? 0) * sc, m[1]); c.restore(); } }
    const col = (side) => (p.sides?.[side]?.color) || (side === 'b' ? C.blue : C.red);
    (p.clash || []).forEach((d) => dust(c, s, F, d, t, s.at(d.at, 0, s.voice * 0.5)));
    (p.arrows || []).forEach((a, i) => { const t0 = timeOf(s, a, i, p.arrows.length, 1); arrow(c, s, F, { ...a, width: a.width ?? 30 }, ease.out(seg(t, t0, t0 + 1.6)) * (1 - seg(t, s.dur - 0.4, s.dur)), col(a.side)); });
    (p.units || []).forEach((u, i) => unitBlock(c, s, F, u, keyed(s, t, u.path || [{ x: 50, y: 28 }], { w: u.w, h: u.h }), col(u.side), t, s.life(t, typeof u.appear === 'string' ? s.at(u.appear, 0, 1) : u.appear != null ? u.appear : 0.2 + (i % 6) * 0.08, 0.6)));
    finishMap(c, s);
    if (p.title) cartouche(c, s, t, 0.3, p.title, p.sub, 'tl');
    ['a', 'b'].forEach((k, i) => { const x = p.sides?.[k]; if (!x) return; const a = s.life(t, 0.6 + i * 0.3); c.save(); c.globalAlpha = a; const y = s.H - 80 * s.u, xx = i ? s.W - 90 * s.u : 90 * s.u; c.fillStyle = col(k); rrect(c, i ? xx - 30 * s.u : xx, y - 26 * s.u, 30 * s.u, 30 * s.u, 4 * s.u); c.fill();
      c.fillStyle = C.cream; c.font = `600 ${38 * s.u}px DocSerif`; c.textAlign = i ? 'right' : 'left'; c.shadowColor = 'rgba(0,0,0,.7)'; c.shadowBlur = 10 * s.u; c.fillText(x.name, i ? xx - 46 * s.u : xx + 46 * s.u, y); c.restore(); });
  },
  /** A journey: places ink in as they are named, the camera follows the traveller. p: { places:[{name, lon, lat, at, side}], mode:'ship'|'plane'|'army'|'caravan', title, sub, span } */
  journey(c, s, t, p) {
    const pl = p.places || [], n = pl.length, beats = pl.map((x, i) => timeOf(s, x, i, n, 0.5));
    let seg_ = 0; while (seg_ + 1 < n && t >= beats[seg_ + 1]) seg_++;
    const k = seg_ + 1 < n ? 0 : 1, a = pl[seg_], b = pl[Math.min(n - 1, seg_ + 1)], kk = seg_ + 1 < n ? 0 : 1;
    // the traveller is between place i and i+1, arriving at i+1 when it is named
    const legK = (i) => ease.inOut(seg(t, beats[i] + 0.2, beats[i + 1] - 0.1));
    let cur = pl[0]; const pts = pl.map((x) => [x.lon, x.lat]);
    for (let i = 0; i < n - 1; i++) { const q = legK(i); if (q > 0) cur = { lon: lerp(pl[i].lon, pl[i + 1].lon, q), lat: lerp(pl[i].lat, pl[i + 1].lat, q) }; }
    const lons = pl.map((x) => x.lon), lats = pl.map((x) => x.lat), fullSpan = Math.max(20, (Math.max(...lons) - Math.min(...lons)) * 1.35, (Math.max(...lats) - Math.min(...lats)) * 2.6);
    const span = p.span ?? Math.min(fullSpan, 70), wide = ease.inOut(seg(t, s.voice - 0.5, s.voice + 1.2));
    const cam = { lon: lerp(cur.lon, (Math.max(...lons) + Math.min(...lons)) / 2, wide), lat: lerp(cur.lat, (Math.max(...lats) + Math.min(...lats)) / 2, wide), span: lerp(span, fullSpan, wide) };
    const P = drawMap(c, s, t, cam, { highlight: p.highlight ? [{ ...p.highlight, k: 1 }] : [] });
    // the path so far
    const screen = smoothPts(pts.map(([lo, la]) => P(lo, la)), 10), per = 10;
    let prog = 0; for (let i = 0; i < n - 1; i++) prog += legK(i);
    if (n > 1) { c.save(); c.strokeStyle = C.red; c.lineWidth = 4 * s.u; c.setLineDash([14 * s.u, 9 * s.u]); c.lineCap = 'round'; const tip = partialPath(c, screen, prog / (n - 1)); c.stroke(); c.restore();
      const j = Math.min(screen.length - 2, Math.floor(prog / (n - 1) * (screen.length - 1))); marker(c, s, tip[0], tip[1], p.mode || 'ship', (p.mode || 'ship') === 'ship' ? 0 : Math.atan2(screen[j + 1][1] - screen[j][1], screen[j + 1][0] - screen[j][0])); }
    pl.forEach((x, i) => label(c, s, P, x, s.life(t, beats[i] - 0.2, 0.5)));
    finishMap(c, s); if (p.title) cartouche(c, s, t, 0.4, p.title, p.sub);
  },
  /** An empire grows: each stage adds lands as its year is spoken. p: { name, color, view, stages:[{year, iso:[...], at, label}] } */
  empire(c, s, t, p) {
    const st = p.stages || [], beats = st.map((x, i) => timeOf(s, x, i, st.length, 0.6));
    const cam = camera(s, t, p), hls = st.map((x, i) => ({ iso: x.iso, color: p.color || C.red, k: ease.out(seg(t, beats[i] - 0.2, beats[i] + 1)) }));
    const P = drawMap(c, s, t, cam, { highlight: hls }); finishMap(c, s);
    let cur = -1; beats.forEach((b, i) => { if (t >= b - 0.2) cur = i; });
    if (p.name) cartouche(c, s, t, 0.3, p.name, cur >= 0 ? (st[cur].label || '') : p.sub, 'tl');
    if (cur >= 0) { const yr = st[cur].year, k = ease.out(seg(t, beats[cur] - 0.2, beats[cur] + 0.4)); c.save(); c.globalAlpha = 0.9; c.fillStyle = C.cream; c.font = `300 ${110 * s.u}px Jost`; c.textAlign = 'right'; c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 20 * s.u; c.fillText(String(yr), s.W - 90 * s.u, s.H - 90 * s.u + (1 - k) * 20 * s.u); c.restore(); }
  },
  /** A turning globe that settles on a place. p: { lon, lat, highlight:[{iso, color}], name, sub, labels } */
  globe(c, s, t, p) {
    c.fillStyle = radial(c, s.W / 2, s.H / 2, s.W * 0.7, [[0, '#1a2a30'], [1, '#070d10']]); c.fillRect(0, 0, s.W, s.H);
    const r = s.H * 0.4, k = ease.inOut(seg(t, 0, Math.min(s.voice, 6))), lon = lerp((p.lon ?? 0) - 120, p.lon ?? 0, k), lat = lerp(10, p.lat ?? 20, k);
    compass(c, s, s.W - 170 * s.u, 170 * s.u, 70 * s.u, -0.1 + t * 0.01);
    drawGlobe(c, s, s.W * (p.side === 'left' ? 0.32 : 0.5), s.H * 0.52, r * lerp(0.92, 1.02, ease.sine(t / s.dur)), lon, lat, globeTexture(p.highlight || []));
    if (p.name) cartouche(c, s, t, s.at(p.name, 0, 1.2), p.name, p.sub, 'bl');
  },
  photoScene(c, s, t, p) {
    const cam = camera(s, t, { view: p.view || { lon: 78, lat: 22, span: 60 } });
    drawMap(c, s, t, cam, { highlight: [] });
    drawPhotoCard(c, s, t, p, s.life(t, 0.5, 0.8));
    finishMap(c, s);
    if (p.title) cartouche(c, s, t, 0.3, p.title, p.sub, 'bl');
  },
  travelPhoto(c, s, t, p) { templates.photoScene(c, s, t, p); },
  /** Opening title over a slow drift across the map. p: { title, sub, kicker, view } */
  title(c, s, t, p) {
    const cam = camera(s, t, { view: p.view || { lon: 20, lat: 30, span: 120 }, to: { ...(p.view || { lon: 20, lat: 30, span: 120 }), span: (p.view?.span ?? 120) * 0.85 } });
    drawMap(c, s, t, cam); finishMap(c, s);
    c.fillStyle = 'rgba(10,20,22,.45)'; c.fillRect(0, 0, s.W, s.H);
    const cx = s.W / 2, cy = s.H / 2, k = ease.out(seg(t, 0.3, 2));
    compass(c, s, cx, cy - 190 * s.u, 60 * s.u, (1 - k) * 0.8);
    if (p.kicker) kicker(c, s, p.kicker, cx, cy - 95 * s.u, k, 'center', C.gold);
    const f = fit(c, p.title || '', (z) => `600 ${z}px DocSerif`, s.W * 0.8, 2, 120 * s.u, 40 * s.u);
    c.save(); c.font = `600 ${f.size}px DocSerif`; c.textAlign = 'center'; c.fillStyle = C.cream; c.shadowColor = 'rgba(0,0,0,.6)'; c.shadowBlur = 24 * s.u;
    f.lines.forEach((L, i) => { c.globalAlpha = ease.out(seg(t, 0.5 + i * 0.3, 2 + i * 0.3)); c.fillText(L, cx, cy + i * f.size * 1.05 + f.size * 0.3); }); c.restore();
    if (p.sub) { c.save(); c.globalAlpha = ease.out(seg(t, 1.5, 3)); c.font = `italic 500 ${42 * s.u}px DocSerif`; c.fillStyle = alpha(C.cream, 0.8); c.textAlign = 'center'; c.fillText(p.sub, cx, cy + f.lines.length * f.size * 1.05 + 60 * s.u); c.restore(); }
  },
  /** Chapter card on parchment. p: { n, title, sub } */
  chapter(c, s, t, p) {
    c.fillStyle = C.paper; c.fillRect(0, 0, s.W, s.H); c.globalCompositeOperation = 'multiply'; c.globalAlpha = 0.38; c.drawImage(paperTexture(s.W, s.H), 0, 0, s.W, s.H); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
    c.fillStyle = radial(c, s.W / 2, s.H / 2, s.W * 0.7, [[0.5, 'rgba(60,40,10,0)'], [1, 'rgba(60,40,10,.45)']]); c.fillRect(0, 0, s.W, s.H);
    const cx = s.W / 2, cy = s.H / 2, k = ease.out(seg(t, 0.3, 1.6)), n = p.n ?? (s.chapter ?? 0) + 1, roman = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII', 'XVIII', 'XIX', 'XX'][n - 1] || n;
    c.save(); c.globalAlpha = k; c.fillStyle = C.red; c.font = `600 ${40 * s.u}px DocSerif`; spaced(c, `CHAPTER ${roman}`, cx, cy - 80 * s.u, 10 * s.u, 'center');
    c.strokeStyle = alpha(C.ink, 0.6); c.lineWidth = 1.5 * s.u; const lw = 220 * s.u * k; c.beginPath(); c.moveTo(cx - lw, cy - 50 * s.u); c.lineTo(cx + lw, cy - 50 * s.u); c.stroke(); c.restore();
    const f = fit(c, p.title || '', (z) => `600 ${z}px DocSerif`, s.W * 0.75, 2, 110 * s.u, 40 * s.u);
    c.save(); c.font = `600 ${f.size}px DocSerif`; c.textAlign = 'center'; c.fillStyle = C.ink; f.lines.forEach((L, i) => { c.globalAlpha = ease.out(seg(t, 0.6 + i * 0.3, 2 + i * 0.3)); c.fillText(L, cx, cy + 60 * s.u + i * f.size * 1.05); }); c.restore();
    if (p.sub) { c.save(); c.globalAlpha = ease.out(seg(t, 1.4, 2.6)); c.font = `italic 500 ${40 * s.u}px DocSerif`; c.fillStyle = alpha(C.ink, 0.7); c.textAlign = 'center'; c.fillText(p.sub, cx, cy + 60 * s.u + f.lines.length * f.size * 1.05 + 30 * s.u); c.restore(); }
  },
  /** A big year over a darkened map. p: { year, label, view, from } */
  year(c, s, t, p) {
    const cam = camera(s, t, { view: p.view || { lon: 15, lat: 40, span: 70 } }); drawMap(c, s, t, cam, { highlight: p.highlight ? [{ ...p.highlight, k: ease.out(seg(t, 0.8, 2)) }] : [] }); finishMap(c, s);
    c.fillStyle = 'rgba(8,16,18,.5)'; c.fillRect(0, 0, s.W, s.H);
    const k = ease.out(seg(t, 0.2, 1.4)), y = p.from != null ? Math.round(lerp(p.from, p.year, ease.inOut(seg(t, 0.3, Math.max(1.5, s.voice * 0.6))))) : p.year;
    const ytxt = String(y) + (p.era ? ` ${p.era}` : ''), yf = fit(c, ytxt, (z) => `300 ${z}px Jost`, s.W * 0.9, 1, 260 * s.u, 70 * s.u);
    c.save(); c.globalAlpha = k; c.font = `300 ${yf.size}px Jost`; c.textAlign = 'center'; c.fillStyle = C.cream; c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 30 * s.u; c.fillText(ytxt, s.W / 2, s.H / 2 + 80 * s.u); c.restore();
    if (p.label) {
      // label ko screen ke andar fit karo (lamba text bahar na jaye)
      const lf = fit(c, String(p.label).toUpperCase(), (z) => `600 ${z}px Jost`, s.W * 0.84, 2, 34 * s.u, 22 * s.u);
      c.save(); c.globalAlpha = k; c.font = `600 ${lf.size}px Jost`; c.textAlign = 'center'; c.fillStyle = C.gold;
      lf.lines.forEach((L, i) => spaced(c, L, s.W / 2, s.H / 2 - 150 * s.u + i * lf.size * 1.5, 4 * s.u, 'center'));
      c.restore();
    }
  },
  /** Zoom to one place with a card. p: { name, lon, lat, span, from, note, facts:[{label, value}] } */
  pin(c, s, t, p) {
    const cam = camera(s, t, { view: p.from || { lon: p.lon, lat: p.lat, span: 90 }, to: { lon: p.lon + (p.span ?? 14) * 0.18, lat: p.lat, span: p.span ?? 14 }, moveAt: p.moveAt });
    const P = drawMap(c, s, t, cam, { highlight: p.highlight ? [{ ...p.highlight, k: 1 }] : [] });
    const [x, y] = P(p.lon, p.lat), k = ease.back(seg(t, 1.2, 1.8));
    c.save(); c.translate(x, y); c.scale(k, k); c.fillStyle = C.red; c.strokeStyle = C.ink; c.lineWidth = 2 * s.u; c.beginPath(); c.moveTo(0, 0); c.bezierCurveTo(-26 * s.u, -36 * s.u, -22 * s.u, -66 * s.u, 0, -66 * s.u); c.bezierCurveTo(22 * s.u, -66 * s.u, 26 * s.u, -36 * s.u, 0, 0); c.fill(); c.stroke(); c.fillStyle = C.cream; circle(c, 0, -46 * s.u, 8 * s.u); c.fill(); c.restore();
    label(c, s, P, { name: p.name, lon: p.lon, lat: p.lat, kind: 'city', side: 'left' }, s.life(t, 1.4, 0.5));
    drawPhotoCard(c, s, t, p, s.life(t, 2.2, 0.8));
    finishMap(c, s);
    const a = s.life(t, 1.6, 0.8); if (a > 0) { const cw = Math.min(520 * s.u, s.W - 140 * s.u), cx = s.W - cw - 90 * s.u, cy = s.H * 0.24, facts = p.facts || [], ch = (170 + facts.length * 96) * s.u;
      c.save(); c.globalAlpha = a; c.translate((1 - a) * 30 * s.u, 0); c.fillStyle = alpha(C.paper, 0.95); c.shadowColor = 'rgba(0,0,0,.4)'; c.shadowBlur = 24 * s.u; rrect(c, cx, cy, cw, ch, 8 * s.u); c.fill(); c.shadowBlur = 0;
      c.fillStyle = C.ink; c.font = `600 ${58 * s.u}px DocSerif`; c.textAlign = 'left'; c.fillText(p.name, cx + 40 * s.u, cy + 84 * s.u); if (p.note) kicker(c, s, p.note, cx + 40 * s.u, cy + 128 * s.u, a, 'left', C.red);
      facts.forEach((f, i) => { const fa = s.life(t, timeOf(s, f, i, facts.length, 2.2), 0.6); c.globalAlpha = a * fa; kicker(c, s, f.label, cx + 40 * s.u, cy + (190 + i * 96) * s.u, a * fa, 'left', alpha(C.ink, 0.6)); c.fillStyle = C.ink; c.font = `300 ${44 * s.u}px Jost`; c.fillText(f.value, cx + 40 * s.u, cy + (238 + i * 96) * s.u); });
      c.restore(); }
  },
  /** A large number over the map. p: { value, prefix, suffix, label, sub, at, view, decimals } */
  stat(c, s, t, p) {
    drawMap(c, s, t, camera(s, t, { view: p.view || { lon: 20, lat: 35, span: 80 } }), { highlight: p.highlight ? [{ ...p.highlight, k: 1 }] : [] }); finishMap(c, s); c.fillStyle = 'rgba(8,16,18,.55)'; c.fillRect(0, 0, s.W, s.H);
    const at = p.at ? s.at(p.at, 0, 0.6) : 0.6, k = at > 2.5 ? ease.inOut(seg(t, 0.4, at + 0.6)) : ease.expo(seg(t, at - 0.3, at + 1.8)), v = (p.from ?? 0) + ((p.value ?? 0) - (p.from ?? 0)) * k;
    const txt = (p.prefix || '') + (p.plain || (!p.prefix && !p.suffix && Number.isInteger(p.value) && p.value >= 1000 && p.value < 2100) ? String(Math.round(v)) : fmtNum(v, p.decimals || 0)) + (p.suffix || ''), f = fit(c, txt, (z) => `300 ${z}px Jost`, s.W * 0.86, 1, 220 * s.u, 60 * s.u);
    c.save(); c.globalAlpha = s.life(t, 0.25, 0.8); c.font = `300 ${f.size}px Jost`; c.textAlign = 'center'; c.fillStyle = C.cream; c.fillText(txt, s.W / 2, s.H / 2 + f.size * 0.3); c.restore();
    if (p.label) kicker(c, s, p.label, s.W / 2, s.H / 2 - f.size * 0.6, s.life(t, 0.3), 'center', C.gold);
    if (p.sub) { c.save(); c.globalAlpha = s.life(t, 1.2); c.font = `italic 500 ${44 * s.u}px DocSerif`; c.fillStyle = alpha(C.cream, 0.8); c.textAlign = 'center'; c.fillText(p.sub, s.W / 2, s.H / 2 + f.size * 0.3 + 90 * s.u); c.restore(); }
  },
  /** Dates along a parchment ribbon. p: { title, events:[{when, label, at}] } */
  timeline(c, s, t, p) {
    templates.chapter.call(null, c, s, -10, { title: '' }); const ev = p.events || [], x0 = 170 * s.u, x1 = s.W - 170 * s.u, y = s.H * 0.55, grow = ease.inOut(seg(t, 0.2, 1.4));
    c.strokeStyle = C.ink; c.lineWidth = 3 * s.u; c.beginPath(); c.moveTo(x0, y); c.lineTo(lerp(x0, x1, grow), y); c.stroke();
    ev.forEach((e, i) => { const x = lerp(x0, x1, ev.length === 1 ? 0.5 : i / (ev.length - 1)), at = timeOf(s, e, i, ev.length, 0.8), a = s.life(t, at, 0.6); if (a <= 0) return; const up = i % 2 === 0;
      c.save(); c.globalAlpha = a; c.fillStyle = C.red; circle(c, x, y, 10 * s.u * ease.back(seg(t, at, at + 0.5))); c.fill(); c.strokeStyle = alpha(C.ink, 0.6); c.lineWidth = 1.5 * s.u; c.beginPath(); c.moveTo(x, y + (up ? -16 : 16) * s.u); c.lineTo(x, y + (up ? -80 : 80) * s.u); c.stroke();
      c.textAlign = 'center'; const ty = up ? y - 180 * s.u : y + 140 * s.u; c.fillStyle = C.ink; c.font = `600 ${58 * s.u}px DocSerif`; c.fillText(e.when, x, ty); c.fillStyle = alpha(C.ink, 0.75); c.font = `italic 500 ${36 * s.u}px DocSerif`; wrap(c, e.label, Math.min(330 * s.u, s.W * 0.34)).forEach((L, k) => c.fillText(L, x, ty + 50 * s.u + k * 40 * s.u)); c.restore(); });
    if (p.title) kicker(c, s, p.title, 120 * s.u, 120 * s.u, s.life(t, 0.2), 'left', C.red);
  },
  /** A quotation on parchment, words darkening as they are read. p: { text, by, role } */
  quote(c, s, t, p) {
    templates.chapter.call(null, c, s, -10, { title: '' }); const text = p.text || s.say, f = fit(c, `“${text}”`, (z) => `italic 500 ${z}px DocSerif`, s.W * 0.7, 5, 74 * s.u, 32 * s.u);
    c.font = `italic 500 ${f.size}px DocSerif`; const lh = f.size * 1.3, y0 = s.H / 2 - (f.lines.length - 1) * lh / 2 - 30 * s.u, total = text.split(/\s+/).length; let wi = 0;
    f.lines.forEach((L, li) => { const ws = L.split(' '), tw = c.measureText(L).width; let x = s.W / 2 - tw / 2; ws.forEach((w) => { const at = s.beat(wi, total, 0.3, s.voice * 0.9), on = ease.out(seg(t, at - 0.2, at + 0.3)); c.fillStyle = mix('#c8b48c', C.ink, on); c.textAlign = 'left'; c.fillText(w, x, y0 + li * lh); x += c.measureText(w + ' ').width; wi++; }); });
    if (p.by) { const a = s.life(t, s.voice * 0.5, 1); c.save(); c.globalAlpha = a; c.fillStyle = C.red; c.font = `600 ${30 * s.u}px Jost`; spaced(c, `— ${p.by.toUpperCase()}`, s.W / 2, y0 + f.lines.length * lh + 30 * s.u, 5 * s.u, 'center'); if (p.role) { c.fillStyle = alpha(C.ink, 0.6); c.font = `italic 500 ${32 * s.u}px DocSerif`; c.textAlign = 'center'; c.fillText(p.role, s.W / 2, y0 + f.lines.length * lh + 76 * s.u); } c.restore(); }
  },
  /** Two sides, their lands and their armies. p: { view, to, a:{name, iso, color, arrows}, b:{...}, title, sub } */
  battle(c, s, t, p) {
    const sides = [p.a, p.b].filter(Boolean), cam = camera(s, t, p);
    const hls = sides.map((x, i) => ({ iso: x.iso || [], color: x.color || PALETTE[i], k: ease.out(seg(t, s.at(x.name || '', 0, 0.5 + i * 1.5) - 0.2, s.at(x.name || '', 0, 0.5 + i * 1.5) + 0.8)) }));
    const P = drawMap(c, s, t, cam, { highlight: hls });
    sides.forEach((x, i) => (x.arrows || []).forEach((a, j) => { const at = timeOf(s, a, j, x.arrows.length, 1.2 + i); arrow(c, s, P, a, ease.inOut(seg(t, at, at + (a.dur ?? 2.2))), x.color || PALETTE[i]); }));
    (p.labels || []).forEach((l, i) => label(c, s, P, l, s.life(t, timeOf(s, l, i, p.labels.length, 0.5), 0.6)));
    finishMap(c, s); if (p.title) cartouche(c, s, t, 0.3, p.title, p.sub);
    sides.forEach((x, i) => { const k = hls[i].k; if (k <= 0) return; const y = s.H - (130 - i * 0) * s.u, xx = i ? s.W - 380 * s.u : 120 * s.u; c.save(); c.globalAlpha = k; c.fillStyle = x.color || PALETTE[i]; rrect(c, xx, y - 26 * s.u, 30 * s.u, 30 * s.u, 4 * s.u); c.fill(); c.fillStyle = C.cream; c.font = `600 ${40 * s.u}px DocSerif`; c.textAlign = 'left'; c.shadowColor = 'rgba(0,0,0,.6)'; c.shadowBlur = 10 * s.u; c.fillText(x.name || '', xx + 46 * s.u, y); c.restore(); });
  },
  /** Two to four points on parchment, each with a red numeral, appearing on their words. p: { title, items:[text or {text, at}] } */
  points(c, s, t, p) {
    templates.chapter.call(null, c, s, -10, { title: '' }); const it = p.items || [], n = it.length;
    compass(c, s, s.W - 150 * s.u, 150 * s.u, 50 * s.u, t * 0.02);
    if (p.title) { const tx0 = s.W < s.H ? 60 * s.u : 170 * s.u; c.save(); c.globalAlpha = ease.out(seg(t, 0.1, 0.8)); c.fillStyle = C.ink; const tf = fit(c, p.title, (z) => `700 ${z}px DocSerif`, s.W - 2 * tx0, 2, 70 * s.u, 34 * s.u); c.font = `700 ${tf.size}px DocSerif`; c.textAlign = 'left'; tf.lines.forEach((L, li) => c.fillText(L, tx0, 230 * s.u + li * tf.size * 1.1)); c.strokeStyle = alpha(C.red, 0.8); c.lineWidth = 2 * s.u; c.beginPath(); c.moveTo(tx0, 262 * s.u); c.lineTo(tx0 + 260 * s.u * ease.out(seg(t, 0.3, 1.2)), 262 * s.u); c.stroke(); c.restore(); }
    const portrait = s.W < s.H;
    it.forEach((q, i) => { const txt = typeof q === 'string' ? q : q.text, at = timeOf(s, typeof q === 'object' ? q : null, i, n, 0.8), a = s.life(t, at, 0.5); if (a <= 0) return; const y = 380 * s.u + i * 165 * s.u;
      c.save(); c.globalAlpha = a; c.translate((1 - a) * 24 * s.u, 0); c.fillStyle = C.red; c.font = `700 ${96 * s.u}px DocSerif`; c.textAlign = 'left'; c.fillText(['I', 'II', 'III', 'IV', 'V'][i] || i + 1, portrait ? 60 * s.u : 170 * s.u, y + 40 * s.u);
      c.fillStyle = C.ink; c.font = `600 ${50 * s.u}px DocSerif`; const tx = portrait ? 200 * s.u : 330 * s.u; wrap(c, txt, s.W - tx - 60 * s.u).slice(0, 3).forEach((L, k) => c.fillText(L, tx, y + 20 * s.u + k * 56 * s.u)); c.restore(); });
  },
  fallback(c, s, t, p) {
    templates.chapter.call(null, c, s, -10, { title: '' }); const text = p.text || s.say || '', f = fit(c, text, (z) => `500 ${z}px DocSerif`, s.W * 0.66, 4, 60 * s.u, 30 * s.u);
    c.font = `500 ${f.size}px DocSerif`; c.textAlign = 'center'; c.fillStyle = C.ink; c.globalAlpha = s.life(t, 0.2, 1); f.lines.forEach((L, i) => c.fillText(L, s.W / 2, s.H / 2 + (i - (f.lines.length - 1) / 2) * f.size * 1.3));
  },
};
templates.route = templates.journey;

let grain = null;
// every template sees its scene's era (show.era) while it draws
for (const k of Object.keys(templates)) { const tpl = templates[k]; templates[k] = (c, s, t, p = {}) => { SCENE_ERA = p.era || null; try { return tpl(c, s, t, p); } finally { SCENE_ERA = null; } }; }

export function post(c, t, W, H) {
  grain ??= Array.from({ length: 3 }, (_, g) => { const w = 960, h = 540, cv = new OffscreenCanvas(w, h), x = cv.getContext('2d'), im = x.createImageData(w, h); for (let i = 0; i < w * h; i++) { const v = hash(i, g + 9); im.data.set(v > 0.5 ? [255, 245, 225, (v - 0.5) * 2 * 14] : [0, 0, 0, (0.5 - v) * 2 * 14], i * 4); } x.putImageData(im, 0, 0); return cv; });
  c.drawImage(grain[Math.floor(t * 8) % 3], 0, 0, W, H);
}
