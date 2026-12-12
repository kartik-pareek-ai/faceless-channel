// The Documentary Machine drawing kit. Every helper here is a pure function of its inputs:
// the same scene at the same time always draws the same pixels, which is what lets us render
// any frame, in any order, on any number of workers.

export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, k) => a + (b - a) * k;
/** progress of t through [a, b], clamped to 0..1 */
export const seg = (t, a, b) => (b <= a ? (t >= b ? 1 : 0) : clamp((t - a) / (b - a)));
export const smooth = (k) => { k = clamp(k); return k * k * (3 - 2 * k); };

export const ease = {
  linear: (k) => clamp(k),
  out: (k) => 1 - Math.pow(1 - clamp(k), 3),
  in: (k) => Math.pow(clamp(k), 3),
  inOut: (k) => { k = clamp(k); return k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; },
  sine: (k) => -(Math.cos(Math.PI * clamp(k)) - 1) / 2,
  expo: (k) => (k >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(k))),
  back: (k, s = 1.4) => { k = clamp(k) - 1; return 1 + k * k * ((s + 1) * k + s); },
};

// ---------- deterministic randomness ----------
export function rng(seed) {   // mulberry32
  let a = (typeof seed === 'string' ? hashStr(seed) : seed) >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
export function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
export const hash = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
// smooth value noise in 1D and 2D
export function noise1(x, seed = 0) { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(hash(i, seed), hash(i + 1, seed), u); }
export function noise2(x, y, seed = 0) {
  const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
  const h = (a, b) => hash(a * 57 + b * 113 + seed * 7.31, seed);
  return lerp(lerp(h(i, j), h(i + 1, j), ux), lerp(h(i, j + 1), h(i + 1, j + 1), ux), uy);
}
export function fbm(x, y, seed = 0, oct = 5) { let v = 0, a = 0.5, f = 1; for (let o = 0; o < oct; o++) { v += a * noise2(x * f, y * f, seed + o * 17); f *= 2.03; a *= 0.5; } return v; }

// 3D value noise: textures wrapped on a sphere use this so they have no seams or stretched poles
export function noise3(x, y, z, seed = 0) {
  const i = Math.floor(x), j = Math.floor(y), k = Math.floor(z), fx = x - i, fy = y - j, fz = z - k;
  const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy), uz = fz * fz * (3 - 2 * fz);
  const h = (a, b, c) => { const n = Math.sin(a * 127.1 + b * 311.7 + c * 74.7 + seed * 19.19) * 43758.5453; return n - Math.floor(n); };
  const l = (a, b, q) => a + (b - a) * q;
  return l(l(l(h(i, j, k), h(i + 1, j, k), ux), l(h(i, j + 1, k), h(i + 1, j + 1, k), ux), uy),
           l(l(h(i, j, k + 1), h(i + 1, j, k + 1), ux), l(h(i, j + 1, k + 1), h(i + 1, j + 1, k + 1), ux), uy), uz);
}
export function fbm3(x, y, z, seed = 0, oct = 5) { let v = 0, a = 0.5, f = 1; for (let o = 0; o < oct; o++) { v += a * noise3(x * f, y * f, z * f, seed + o * 13); f *= 2.02; a *= 0.5; } return v; }

// ---------- colour ----------
const hex = (h) => { if (h.length === 4) h = '#' + [...h.slice(1)].map((x) => x + x).join(''); return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); };
export const rgbOf = hex;
export const mix = (a, b, k) => { const A = hex(a), B = hex(b); return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * clamp(k)).toString(16).padStart(2, '0')).join(''); };
export const alpha = (h, a) => `rgba(${hex(h).join(',')},${clamp(a)})`;

// ---------- text ----------
/** Split text into lines that fit maxW with the current ctx.font. */
export function wrap(ctx, text, maxW) {
  const out = []; for (const para of String(text).split('\n')) {
    let line = ''; for (const w of para.split(/\s+/).filter(Boolean)) { const tryL = line ? line + ' ' + w : w; if (ctx.measureText(tryL).width > maxW && line) { out.push(line); line = w; } else line = tryL; }
    out.push(line);
  } return out;
}
/** Largest font size (<= max) at which text wraps into at most maxLines inside maxW. font(size) returns a ctx.font string. */
export function fit(ctx, text, font, maxW, maxLines = 2, max = 120, min = 18) {
  for (let s = max; s >= min; s -= 2) { ctx.font = font(s); const L = wrap(ctx, text, maxW); if (L.length <= maxLines && L.every((l) => ctx.measureText(l).width <= maxW)) return { size: s, lines: L }; }
  ctx.font = font(min); return { size: min, lines: wrap(ctx, text, maxW) };
}
/** Draw text with letter spacing (px). */
export function spaced(ctx, text, x, y, spacing = 0, align = 'left') {
  if (!spacing) { ctx.textAlign = align; ctx.fillText(text, x, y); return; }
  const chars = [...text], ws = chars.map((c) => ctx.measureText(c).width), total = ws.reduce((a, b) => a + b, 0) + spacing * (chars.length - 1);
  let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x; ctx.textAlign = 'left';
  chars.forEach((c, i) => { ctx.fillText(c, cx, y); cx += ws[i] + spacing; });
}
/** The first n characters of text, n from progress k (typewriter). */
export const typed = (text, k) => String(text).slice(0, Math.round(String(text).length * clamp(k)));

// ---------- shapes ----------
export function rrect(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
export function circle(ctx, x, y, r) { ctx.beginPath(); ctx.arc(x, y, Math.max(0, r), 0, Math.PI * 2); }
export function radial(ctx, x, y, r, stops) { const g = ctx.createRadialGradient(x, y, 0, x, y, Math.max(1, r)); stops.forEach(([o, c]) => g.addColorStop(o, c)); return g; }
export function linear(ctx, x0, y0, x1, y1, stops) { const g = ctx.createLinearGradient(x0, y0, x1, y1); stops.forEach(([o, c]) => g.addColorStop(o, c)); return g; }
/** Draw a polyline only up to fraction k of its length (for lines that "draw on"). Returns the tip point. */
export function partialPath(ctx, pts, k) {
  const L = []; let tot = 0; for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); L.push(d); tot += d; }
  let left = tot * clamp(k); ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); let tip = pts[0];
  for (let i = 1; i < pts.length; i++) { if (left <= 0) break; const d = L[i - 1], f = Math.min(1, left / d); tip = [lerp(pts[i - 1][0], pts[i][0], f), lerp(pts[i - 1][1], pts[i][1], f)]; ctx.lineTo(tip[0], tip[1]); left -= d; }
  return tip;
}
/** Catmull-Rom smoothing of a point list. */
export function smoothPts(pts, n = 8) {
  if (pts.length < 3) return pts; const out = [];
  for (let i = 0; i < pts.length - 1; i++) { const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
    for (let s = 0; s < n; s++) { const t = s / n, t2 = t * t, t3 = t2 * t;
      out.push([0, 1].map((d) => 0.5 * (2 * p1[d] + (-p0[d] + p2[d]) * t + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t2 + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t3))); } }
  out.push(pts[pts.length - 1]); return out;
}

// ---------- number formatting ----------
export function fmtNum(n, decimals = 0) { return Number(n).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }); }

// ---------- per-scene context ----------
const norm = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, '');
/**
 * Builds the object every template receives as `s`. Times are seconds from the scene start.
 * s.at('word') = when that word is spoken (after an optional time), so motion lands on the narration.
 */
export function sceneKit(scene, W, H) {
  const words = scene.words || [];
  const u = H / 1080;   // one unit = one pixel on a 1080-tall frame
  const s = {
    id: scene.id, W, H, u, dur: scene.dur, voice: scene.voiceDur ?? scene.dur, words, say: scene.say || '', p: scene.show || {},
    seed: hashStr(String(scene.id) + (scene.say || '')), cache: new Map(), chapter: scene.chapter, index: scene.index,
    /** time a word is spoken; phrase = several words; falls back to a share of the voice length */
    at(word, after = 0, fallback) {
      const want = String(word).split(/\s+/).map(norm).filter(Boolean); if (!want.length) return after;
      for (let i = 0; i < words.length; i++) {
        if (words[i].s < after - 0.01) continue;
        if (want.every((w, k) => words[i + k] && norm(words[i + k].w).startsWith(w))) return words[i].s;
      }
      if (fallback != null) return fallback;
      const i = norm(s.say).indexOf(want[0]); return i >= 0 ? (i / Math.max(1, norm(s.say).length)) * s.voice : after;
    },
    /** time the nth (0-based) item of a list should appear, spread over the voice if no word matches */
    beat(i, n, from = 0.3, to) { const end = to ?? Math.max(from + 0.5, s.voice - 0.6); return lerp(from, end, n <= 1 ? 0 : i / (n - 1)); },
    /** fade in from a, fade out at the scene end */
    life(t, a = 0, inDur = 0.6) { return ease.out(seg(t, a, a + inDur)) * (1 - ease.inOut(seg(t, s.dur - 0.25, s.dur + 0.4))); },
    /** a fresh seeded random generator: call it inside s.layer() builds or with a fixed key, never keep it between frames */
    rng: (k = 0) => rng(hashStr(String(scene.id)) + k),
    /** cached offscreen canvas built once per scene (backgrounds, textures) */
    layer(key, w, h, draw) { if (!s.cache.has(key)) { const c = new OffscreenCanvas(Math.ceil(w), Math.ceil(h)); draw(c.getContext('2d'), c); s.cache.set(key, c); } return s.cache.get(key); },
  };
  return s;
}
