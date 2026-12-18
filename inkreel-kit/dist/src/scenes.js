// The twelve scenes of Day 48. Each builder draws once, then updates per frame from
// its beats (seconds, from timeline.json). Scene units are delivery pixels (1080x1920).
// The top band (y 170-730) is kept as plain paper for the captions.
import { el, pen, shape, blot, paint, limb, solid, joint, f, pt, PAPER,          } from '../lib/ink.js';
import { smooth, clamp, lerp, minJerk, seeded } from '../lib/motion.js';
import { createSitter, oval, SEAT, elbow } from './figure.js';
import { TL } from './timeline.js';
import { gait } from '../lib/gait.js';
import { outside, windowFrame, hangul, taegukgi, bananaMilk, janggu, ginkgoTree, leafPath, GINKGO } from './korea.js';

                                                                                                                                     
                                                                                                       
                                                                                           

const W = 1080, H = 1920;
const PW = 3.2, DW = 1.8;
const NAMES = ['Alex', 'Sam', 'Ben', '', 'Mia', 'Lily', 'Noah'];                 // scene pen, detail pen (px)
const BLUE = '#2b4f96', PENCIL = '#5d5952', PAPERC = '#fdfcf8', NIGHT = '#0e0d0c';
const HAND = '"NanumPen", "Bradley Hand", cursive';
const SERIF = '"Iowan Old Style", Georgia, serif';
const TX = (id        ) => TL.texts.find((x     ) => x.id === id);

// ---------------------------------------------------------------- drawing helpers
const R = (x        , y        , w        , h        ) => `M${f(x)} ${f(y)} L${f(x + w)} ${f(y)} L${f(x + w)} ${f(y + h)} L${f(x)} ${f(y + h)}Z`;
const poly = (ps       , close = true) => 'M' + ps.map(pt).join(' L') + (close ? 'Z' : '');
const bow = (x1        , y1        , x2        , y2        , k = 2) => { const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, l = Math.hypot(x2 - x1, y2 - y1) || 1; return `M${f(x1)} ${f(y1)} Q${f(mx - (y2 - y1) / l * k)} ${f(my + (x2 - x1) / l * k)} ${f(x2)} ${f(y2)}`; };
const ln = (p         , d        , w = PW) => { const n = pen(p, w); n.setAttribute('d', d); return n; };
const sh = (p         , d        , w = PW) => { const n = shape(p, w); n.setAttribute('d', d); return n; };
const pa = (p         , c        , d        , w = PW) => { const n = paint(p, c, w); n.setAttribute('d', d); return n; };
const bl = (p         , d        ) => { const n = blot(p); n.setAttribute('d', d); return n; };
const paperBg = (L        , c = PAPERC) => el('rect', { x: -400, y: -400, width: W + 800, height: H + 800, fill: c }, L.bg);
const ease = (a        , b        , t        ) => minJerk(clamp((t - a) / (b - a), 0, 1));
function bezier(x1        , y1        , x2        , y2        ) {
  const B = (a        , b        , s        ) => 3 * a * s * (1 - s) * (1 - s) + 3 * b * s * s * (1 - s) + s * s * s;
  return (x        ) => { x = clamp(x, 0, 1); let lo = 0, hi = 1; for (let i = 0; i < 24; i++) { const m = (lo + hi) / 2; if (B(x1, x2, m) < x) lo = m; else hi = m; } return B(y1, y2, (lo + hi) / 2); };
}
const camEase = bezier(0.22, 1, 0.36, 1);
const glide = (a        , b        , t        ) => camEase((t - a) / (b - a));
const creep = (t        , a        , b        , k        ) => 1 + k * smooth(a, b, t);
let uid = 0;

/** Text lines that write themselves left to right (a pen wipe), in her blue hand. */
function handText(parent         , defs                , lines          , x        , y        , px        , lh        , anchor                     = 'start', colour = BLUE) {
  const parts = lines.map((s, i) => {
    const id = `ht${uid++}`;
    const cp = el('clipPath', { id }, defs);
    const r = el('rect', { x: -2000, y: y + i * lh - px * 1.1, width: 0, height: px * 1.6 }, cp);
    const tx = el('text', { x, y: y + i * lh, 'font-family': HAND, 'font-weight': 400, 'font-size': px * 1.32, fill: colour, 'text-anchor': anchor, 'clip-path': `url(#${id})` }, parent);
    tx.textContent = s;
    return { r, tx, n: s.length };
  });
  const total = parts.reduce((a, p) => a + p.n, 0);
  return {
    set(u        ) {
      let acc = 0;
      for (const p of parts) {
        const lu = clamp((u * total - acc) / p.n, 0, 1);
        p.r.setAttribute('x', f(anchor === 'middle' ? x - 1500 : x - 40));
        p.r.setAttribute('width', f(lu * 3000));
        acc += p.n;
      }
    },
  };
}
/** wipe progress for a hand text from its timeline entry */
const writeU = (_id        , _t        ) => 1;
// Story text that lives inside a scene comes from the plan, never from this file:
//   hand=True  -> her note in this scene (lines=[...] sets the line breaks)
//   inworld    -> printed text on a page in this scene
const inScene = (start        , end        , pred                     ) => TL.texts.find((x     ) => x.arrive >= start - 0.05 && x.arrive < end && pred(x));
// scene caption (narration) that belongs to this scene's time range - used as a
// last-resort fallback so in-world text never shows a stale hardcoded quote
const sceneCaption = (start        , end        )                  => {
  const x = TL.texts.find((t     ) => t.arrive >= start - 0.05 && t.arrive < end && !t.hand && !t.inworld);
  if (!x || !x.text) return null;
  const raw = String(x.text);
  return raw.includes('\n') ? raw.split('\n') : [raw];
};
const noteLines = (start        , end        , fallback          )           => {
  const x = inScene(start, end, (y) => y.hand);
  if (x) return (x.lines ?? [x.text]);
  const cap = sceneCaption(start, end);
  return cap ?? fallback;
};
const pageLines = (start        , end        , fallback          )           => {
  const x = inScene(start, end, (y) => y.inworld);
  if (x) return (x.lines ?? [x.text]);
  const cap = sceneCaption(start, end);
  return cap ?? fallback;
};   // v4: every note is already written when we see it

/** chair in profile, facing +x when dir = 1; seat point at (x, y) */
function chair(p         , x        , y        , s        , dir         = 1, floor        ) {
  const X = (u        ) => x + dir * u * s;
  ln(p, `M${f(X(-9))} ${f(y + 0.6 * s)} L${f(X(12))} ${f(y + 0.6 * s)}`, PW);
  ln(p, `M${f(X(-9))} ${f(y + 2.2 * s)} L${f(X(12))} ${f(y + 2.2 * s)}`, DW);
  ln(p, `M${f(X(-8))} ${f(y + 2.2 * s)} L${f(X(-8.6))} ${f(floor)} M${f(X(11))} ${f(y + 2.2 * s)} L${f(X(11.6))} ${f(floor)}`, PW);
  ln(p, `M${f(X(-9))} ${f(y + 0.6 * s)} L${f(X(-10.6))} ${f(y - 24 * s)}`, PW);
  ln(p, `M${f(X(-9.6))} ${f(y - 10 * s)} L${f(X(-10.4))} ${f(y - 21 * s)}`, DW);
  sh(p, `M${f(X(-12.4))} ${f(y - 24 * s)} L${f(X(-8.6))} ${f(y - 24.4 * s)} L${f(X(-8.4))} ${f(y - 15 * s)} L${f(X(-11.6))} ${f(y - 14.6 * s)}Z`, PW);
}
const placeFig = (g             , x        , y        , s        , dir         = 1) => g.setAttribute('transform', `translate(${f(x)} ${f(y)}) scale(${f(dir * s)} ${f(s)})`);

/** an open-book page seen from above: gentle curl at the top and bottom edges */
function page(p         , x0        , x1        , y0        , y1        , spineLeft         ) {
  const sx = spineLeft ? x0 : x1, fx = spineLeft ? x1 : x0;
  return sh(p, `M${f(sx)} ${f(y0 + 14)} Q${f((sx + fx) / 2)} ${f(y0 - 10)} ${f(fx)} ${f(y0)} L${f(fx)} ${f(y1)} Q${f((sx + fx) / 2)} ${f(y1 - 14)} ${f(sx)} ${f(y1 + 10)}Z`);
}
function textLines(p         , x0        , x1        , y0        , n        , gap        , r              , w = DW, op = 0.55) {
  const d           = [];
  for (let i = 0; i < n; i++) { const y = y0 + i * gap, end = i === n - 1 ? lerp(x0, x1, 0.55) : x1 - r() * 40; d.push(`M${f(x0)} ${f(y)} L${f(end)} ${f(y + 1)}`); }
  const n2 = ln(p, d.join(' '), w); n2.setAttribute('opacity', String(op)); return n2;
}
function lightShaft(p         , ps       , op = 0.34) { const n = el('path', { d: poly(ps), fill: '#f1dca4', opacity: op, style: 'mix-blend-mode:multiply' }, p); return n; }
function dust(p         , box                                  , n        , seed        ) {
  const r = seeded(seed);
  const motes = Array.from({ length: n }, () => ({ x: r(box[0], box[0] + box[2]), y: r(box[1], box[1] + box[3]), ph: r(0, 6.28), sp: r(4, 12), s: r(1.4, 3), node: el('circle', { r: 2, fill: '#3a3530', opacity: 0.3 }, p) }));
  return (t        ) => { for (const m of motes) { const y = box[1] + ((m.y - box[1] - t * m.sp) % box[3] + box[3]) % box[3]; m.node.setAttribute('cx', f(m.x + Math.sin(t * 0.4 + m.ph) * 14)); m.node.setAttribute('cy', f(y)); m.node.setAttribute('r', f(m.s)); } };
}
/**
 * A note drawn like a quick pencil sketch: a soft lavender shadow with cross-hatching,
 * a paper sheet with slightly wavy edges and short hatch strokes along them, one curled
 * corner, and either tape strips or a push-pin. Centered on (0,0); place it with a transform.
 */
const SHADOW = '#c9c4dc', HATCH = '#4b4760';
function sketchNote(p         , w        , h        , o                                                                   = {}) {
  const g = el('g', {}, p), r = seeded(o.seed ?? 5);
  const x0 = -w / 2, y0 = -h / 2, x1 = w / 2, y1 = h / 2;
  const wob = () => r(-4, 4);
  // shadow, offset down-right, with hatching
  el('path', { d: `M${x0 + 16} ${y0 + 22} L${x1 + 14} ${y0 + 18} L${x1 + 12} ${y1 + 16} L${x0 + 20} ${y1 + 18}Z`, fill: SHADOW }, g);
  const hs = pen(g, 1.4); hs.setAttribute('stroke', HATCH); hs.setAttribute('opacity', '0.55');
  hs.setAttribute('d', Array.from({ length: Math.floor(w / 9) }, (_, i) => `M${f(x0 + 24 + i * 9)} ${f(y1 + 4)} l-8 ${f(12 + r(-2, 2))}`).join(' ') + ' ' + Array.from({ length: Math.floor(h / 10) }, (_, i) => `M${f(x1 + 2)} ${f(y0 + 26 + i * 10)} l${f(10 + r(-2, 2))} -6`).join(' '));
  // the sheet
  const cut = o.curl ? Math.min(w, h) * 0.2 : 0;
  sh(g, `M${x0} ${y0} Q${f(-w * 0.1)} ${f(y0 + wob())} ${x1} ${f(y0 + 2)} Q${f(x1 + wob())} ${f(0)} ${x1 - 2} ${f(y1 - cut)} L${f(x1 - cut)} ${y1} Q${f(0)} ${f(y1 + wob())} ${f(x0 + 2)} ${y1 - 2} Q${f(x0 + wob())} ${f(0)} ${x0} ${y0}Z`, 3);
  // hatch strokes along the edges, as in the sketch
  const eh = pen(g, 1.3); eh.setAttribute('opacity', '0.7');
  eh.setAttribute('d', [0, 1, 2, 3, 4].map((i) => `M${f(x0 - 2)} ${f(y0 + h * 0.3 + i * 7)} l${f(16 - i * 2)} 0`).join(' ') + ' ' + [0, 1, 2, 3].map((i) => `M${f(x1 + 2)} ${f(y0 + 18 + i * 7)} l${f(-18 + i * 3)} 0`).join(' '));
  if (o.curl) {
    sh(g, `M${f(x1 - 2)} ${f(y1 - cut)} Q${f(x1 - cut * 0.9)} ${f(y1 - cut * 0.8)} ${f(x1 - cut)} ${y1} Q${f(x1 - cut * 0.4)} ${f(y1 - cut * 0.15)} ${f(x1 - 2)} ${f(y1 - cut)}Z`, 2.4);
    const ch = pen(g, 1.1); ch.setAttribute('opacity', '0.6');
    ch.setAttribute('d', [0, 1, 2, 3].map((i) => `M${f(x1 - cut * (0.85 - i * 0.18))} ${f(y1 - cut * (0.15 + i * 0.05))} l${f(cut * 0.18)} ${f(-cut * 0.18)}`).join(' '));
  }
  if (o.tape) for (const [tx, ty, rr] of [[x0 + w * 0.12, y0 - 6, -8], [x1 - w * 0.12, y0 - 6, 7]]              ) {
    const tg = el('g', { transform: `translate(${f(tx)} ${f(ty)}) rotate(${rr})` }, g);
    sh(tg, 'M-46 -16 L46 -16 l-3 6 l3 6 l-3 6 l3 6 l-3 6 L-46 16 l3 -6 l-3 -6 l3 -6 l-3 -6 l3 -6Z', 2).setAttribute('fill', '#efece4');
    const th = pen(tg, 1); th.setAttribute('opacity', '0.5'); th.setAttribute('d', Array.from({ length: 6 }, (_, i) => `M${-38 + i * 14} -12 l8 24`).join(' '));
  }
  if (o.pin) {
    el('ellipse', { cx: 10, cy: y0 + 24, rx: 12, ry: 7, fill: SHADOW }, g);
    ln(g, `M0 ${f(y0 + 14)} L12 ${f(y0 + 26)}`, 2.4);
    bl(g, oval(-2, y0 + 10, 14, 12)).setAttribute('fill', '#4a4458');
    el('ellipse', { cx: -6, cy: y0 + 6, rx: 4, ry: 2.6, fill: '#8f88a8' }, g);
  }
  return g;
}

/** a folded note: small paper rectangle with a fold line, rotated */
function foldedNote(p         ) {
  const g = el('g', {}, p);
  sh(g, R(-27, -17, 54, 34), DW * 1.2);
  ln(g, 'M-27 -2 L27 -1', DW * 0.8);
  return g;
}

// ---------------------------------------------------------------- 1. locker corridor
const locker          = (L, B, start, end) => {
  paperBg(L);
  const top = 1060, bot = 1440, floor = 1470, w = 140, x0 = 50, open = 3;
  const g = L.ink;
  // floor
  ln(g, `M0 ${floor} L${W} ${floor}`, PW);
  ln(g, `M0 ${floor + 90} L${W} ${floor + 92} M0 ${floor + 230} L${W} ${floor + 233}`, DW);
  ln(g, Array.from({ length: 9 }, (_, i) => `M${i * 140 + 20} ${floor} L${i * 140 - 10} ${floor + 90} M${i * 140 - 10} ${floor + 90} L${i * 140 - 60} ${floor + 230}`).join(' '), DW * 0.8);
  // corridor windows above the lockers: the school yard's ginkgo trees and the apartment blocks
  const views = [60, 390, 720].map((wx, i) => outside(L.bg, L.defs, wx, 770, 300, 220, { seed: 3 + i, pw: DW, filter: L.ink.getAttribute('filter')           }));
  [60, 390, 720].forEach((wx) => windowFrame(g, wx, 770, 300, 220, PW, 2));
  sh(g, R(770, 1004, 230, 52), DW * 1.2);
  hangul(L.plain, 'Grade 3', 885, 1043, 36);
  ln(g, 'M840 1012 l0 -8 M930 1012 l0 -8', DW);
  // interior of the open locker (under its door)
  bl(g, R(x0 + open * w + 6, top + 6, w - 12, bot - top - 12)).setAttribute('fill', '#2b2825');
  const pale = (d        , wd = DW) => { const n = ln(g, d, wd); n.setAttribute('stroke', '#bdb6aa'); return n; };
  pale(`M${x0 + open * w + 10} ${top + 100} L${x0 + open * w + w - 10} ${top + 100}`, PW);
  pale(`M${x0 + open * w + 30} ${bot - 20} l0 -120 l22 0 l0 120 M${x0 + open * w + 56} ${bot - 20} l4 -104 l20 2 l-4 102 M${x0 + open * w + 90} ${bot - 20} l14 -90 l18 3 l-14 87`);
  pale(`M${x0 + open * w + 70} ${top + 40} q0 14 10 14`);
  // the row of lockers
  const front = (gx         , x        , k = 1) => {
    ln(gx, Array.from({ length: 5 }, (_, j) => `M${f(x + 30 * k)} ${top + 40 + j * 14} L${f(x + (w - 30) * k)} ${top + 40 + j * 14}`).join(' '), DW);
    ln(gx, Array.from({ length: 5 }, (_, j) => `M${f(x + 30 * k)} ${bot - 110 + j * 14} L${f(x + (w - 30) * k)} ${bot - 110 + j * 14}`).join(' '), DW);
    sh(gx, R(x + (w - 34) * k, top + 170, 12 * Math.max(0.2, Math.abs(k)), 60), DW * 1.2);
  };
  for (let i = 0; i < 7; i++) {
    const x = x0 + i * w;
    sh(g, R(x, top, w, bot - top), PW).setAttribute('fill', i === open ? 'none' : PAPER);
    if (i !== open) front(g, x);
    if (i !== open) { sh(g, R(x + 14, top + 104, w - 28, 40), DW * 0.9); hangul(L.plain, NAMES[i], x + w / 2, top + 134, 27, { 'font-weight': 600 }); }
  }
  ln(g, `M${x0} ${bot} L${x0 + 7 * w} ${bot} M${x0} ${bot + 30} L${x0 + 7 * w} ${bot + 30}`, PW);
  // note on the shelf, then falling
  const note = foldedNote(L.ink);
  // door (on top)
  const doorG = el('g', {}, L.ink);
  const door = shape(doorG, PW), doorEdge = pen(doorG, PW), doorDet = el('g', {}, doorG);
  const hx = x0 + open * w;
  const tint = el('rect', { x: -200, y: -200, width: W + 400, height: H + 400, fill: '#e8b770', opacity: 0, style: 'mix-blend-mode:multiply' }, L.top);
  const boy = createSitter(L.top, 'boy'); placeFig(boy.g, hx + w * 0.6, floor, 4.0, 1);
  const from      = [hx + 60, top + 82], to      = [hx + 150, floor + 50];
  return {
    draw(t, dt) {
      boy.draw(t, dt, { pitch: 16, lean: 4, handN: [26, -16.4], handF: [22, -16.2] });
      const th = 108 * ease(B.open, B.open + 1.4, t) * Math.PI / 180;
      const c = Math.cos(th), s = Math.sin(th);
      const fx = hx + w * c, dy = 16 * s;
      door.setAttribute('d', poly([[hx, top], [fx, top - dy], [fx, bot + dy], [hx, bot]]));
      doorEdge.setAttribute('d', `M${f(fx)} ${f(top - dy)} L${f(fx - 7 * s)} ${f(top - dy + 2)} L${f(fx - 7 * s)} ${f(bot + dy - 2)} L${f(fx)} ${f(bot + dy)}`);
      while (doorDet.firstChild) doorDet.firstChild.remove();
      if (c > 0.05) front(doorDet, hx, c);
      else if (c < -0.05) ln(doorDet, poly([[hx - 14 * Math.abs(c), top + 30], [fx + 14 * Math.abs(c), top + 30 - dy], [fx + 14 * Math.abs(c), bot - 30 + dy], [hx - 14 * Math.abs(c), bot - 30]]), DW);
      // the note: rests, then flutters down and settles
      const u = clamp((t - B.fall) / (B.land - B.fall), 0, 1);
      const x = lerp(from[0], to[0], u) + 46 * Math.sin(u * Math.PI * 2.2) * (1 - u);
      const y = lerp(from[1], to[1], Math.pow(u, 1.5));
      const settle = t > B.land ? Math.exp(-(t - B.land) * 6) * Math.sin((t - B.land) * 22) * 4 : 0;
      const r = (t < B.fall ? -4 : 30 * Math.sin(u * Math.PI * 3) * (1 - u) + 8 * u) + settle;
      note.setAttribute('transform', `translate(${f(x)} ${f(y)}) rotate(${f(r)}) scale(${f(1 + 0.15 * u)})`);
      note.setAttribute('opacity', t < B.open + 0.5 ? '0' : '1');
      const fast = Math.max(0, Math.min(t, B.open) - B.days);
      views.forEach((v) => v(t + 2.5 * fast));
      const dd = clamp((t - B.days) / (B.open - B.days), 0, 1);
      tint.setAttribute('opacity', f(dd > 0 && dd < 1 ? 0.24 * Math.pow(Math.sin(Math.PI * 3 * dd), 2) : 0));
    },
    cam: (t) => { const u = glide(B.land, B.land + 1.4, t); return [lerp(1.045, 1.05, u), lerp(540, to[0], u), lerp(1600, to[1] + 80, u)]; },
  };
};

// ---------------------------------------------------------------- 2. the note opens: "I know."
const note          = (L, B, start, end) => {
  paperBg(L, '#efe6d2');
  const S = 4.0, floor = 1600, seatY = floor - SEAT * S;
  ln(L.ink, Array.from({ length: 7 }, (_, i) => bow(0, 800 + i * 150, W, 812 + i * 150, 10)).join(' '), DW * 0.6).setAttribute('opacity', '0.25');
  const lf = pa(L.ink, GINKGO, leafPath(90), DW); lf.setAttribute('transform', 'translate(890 1560) rotate(-30)');
  const x0 = 130, x1 = 950, crease = 1180, half = 280;
  const g = L.ink;
  const boy = createSitter(g, 'boy'); placeFig(boy.g, 120, seatY, S, 1);
  el('path', { d: `M${x0 + 20} ${crease + 24} L${x1 + 18} ${crease + 20} L${x1 + 14} ${crease + half + 18} L${x0 + 24} ${crease + half + 22}Z`, fill: SHADOW }, g);
  const nh = pen(g, 1.5); nh.setAttribute('stroke', HATCH); nh.setAttribute('opacity', '0.5');
  nh.setAttribute('d', Array.from({ length: 80 }, (_, i) => `M${x0 + 30 + i * 10} ${crease + half + 4} l-9 14`).join(' '));
  // his fingers at the bottom corners
  const lower = sh(g, R(x0, crease, x1 - x0, half), PW);
  const rulesLo = ln(g, Array.from({ length: 4 }, (_, i) => `M${x0 + 40} ${crease + 70 + i * 56} L${x1 - 40} ${crease + 71 + i * 56}`).join(' '), DW * 0.6); rulesLo.setAttribute('opacity', '0.25');
  const nl = noteLines(start, end, ['I know. :)']);   // long notes shrink to fit the sheet
  const writing = handText(L.plain, L.defs, nl.slice(0, 1), 540, 1345, Math.min(140, 1300 / Math.max(1, nl[0].length)), 0, 'middle');
  const flapG = el('g', {}, L.top);
  const flapInk = el('g', { filter: (L.ink.getAttribute('filter')          ) }, flapG);
  const flap = shape(flapInk, PW), flapRules = pen(flapInk, DW * 0.6), creaseLn = pen(flapInk, DW);
  flapRules.setAttribute('opacity', '0.25');
  return {
    draw(t, dt) {
      boy.draw(t, dt, { pitch: 18, lean: 4, handN: [26, -16.4], handF: [22, -16.2] });
      const phi = Math.PI * (1 - ease(B.unfold, B.unfold + 1.1, t));
      const ey = crease - half * Math.cos(phi);
      const grow = 8 + 26 * Math.sin(phi);
      flap.setAttribute('d', poly([[x0, crease], [x1, crease], [x1 + grow, ey], [x0 - grow, ey]]));
      creaseLn.setAttribute('d', `M${x0} ${crease} L${x1} ${crease + 1}`);
      flapRules.setAttribute('d', ey < crease - 60 ? Array.from({ length: 4 }, (_, i) => { const y = lerp(crease, ey, (i + 1) / 5); return `M${x0 + 40} ${f(y)} L${x1 - 40} ${f(y + 1)}`; }).join(' ') : '');
      writing.set(writeU('n1', t));
      void lower;
    },
    cam: (t) => [creep(t, start, end, 0.035), 540, 1250],
  };
};

// ---------------------------------------------------------------- 3. classroom
const classroom          = (L, B, start, end) => {
  paperBg(L);
  const S = 4.0, floor = 1560, seatY = floor - SEAT * S, deskY = floor - 43 * S;
  const g = L.ink;
  ln(g, `M0 ${floor} L${W} ${floor}`, PW);
  ln(g, `M0 ${floor - 22} L${W} ${floor - 22}`, DW);
  // windows on the back wall
  const views = [50, 410].map((wx, i) => outside(L.bg, L.defs, wx, 820, 320, 340, { seed: 11 + i, pw: DW, filter: L.ink.getAttribute('filter')           }));
  for (const wx of [50, 410]) windowFrame(g, wx, 820, 320, 340, PW, 2, 2);
  // the front of a Korean classroom: green board, the flag framed above it
  pa(g, '#3f5a4b', R(800, 900, 300, 270), PW);
  hangul(L.plain, 'Nov 29', 900, 950, 26, { fill: '#eae6da', 'font-weight': 400 });
  hangul(L.plain, 'Study', 900, 1030, 54, { fill: '#eae6da', 'font-weight': 400 });
  ln(g, 'M790 1180 L1080 1180 M790 1170 L1080 1170', PW);
  taegukgi(g, 950, 830, 96, DW);
  // class timetable between the windows and the board
  sh(g, R(748, 1010, 40, 150), DW);
  ln(g, Array.from({ length: 6 }, (_, i) => `M752 ${1030 + i * 22} l32 0`).join(' '), DW * 0.6);
  // desks: him (row 2), an empty one (row 3), her (row 4)
  const rows = [110, 430, 750];
  const desk = (hx        ) => {
    const dx0 = hx + 22 * S, dx1 = hx + 62 * S;
    sh(g, R(dx0, deskY - 10, dx1 - dx0, 14), PW);
    ln(g, `M${dx0 + 14} ${deskY + 4} L${dx0 + 12} ${floor} M${dx1 - 14} ${deskY + 4} L${dx1 - 12} ${floor}`, PW);
    ln(g, `M${dx0 + 14} ${deskY + 40} L${dx1 - 14} ${deskY + 40}`, DW);
  };
  rows.forEach((hx) => { chair(g, hx, seatY, S, 1, floor); desk(hx); });
  // empty desk's chair holds a bag
  pa(g, '#7a7264', `M${rows[1] - 26} ${seatY} Q${rows[1] - 34} ${seatY - 80} ${rows[1] - 4} ${seatY - 92} Q${rows[1] + 30} ${seatY - 96} ${rows[1] + 30} ${seatY - 50} L${rows[1] + 26} ${seatY}Z`, PW);
  ln(g, `M${rows[1] - 10} ${seatY - 92} q14 -26 30 -2`, PW);
  // books on the desks
  sh(g, R(rows[0] + 26 * S, deskY - 18, 70, 8), DW * 1.2);
  sh(g, R(rows[2] + 25 * S, deskY - 16, 90, 6), DW * 1.2);
  const boy = createSitter(g, 'boy'); placeFig(boy.g, rows[0], seatY, S);
  const girl = createSitter(g, 'girl'); placeFig(girl.g, rows[2], seatY, S);
  bananaMilk(g, rows[0] + 56 * S, deskY - 10, 1.1, DW * 1.2);
  const t6 = B.sink ?? Infinity;   // optional beat: he sinks lower over his desk
  return {
    draw(t, dt) {
      views.forEach((v) => v(t));
      const sink = smooth(t6, t6 + 1.5, t);
      boy.draw(t, dt, { pitch: 30 + 10 * sink, lean: 6 + 4 * sink, handN: [26, -16.4], handF: [22, -16.2] });
      // she writes; her head never turns
      const wr = Math.sin(t * 7.3) * 1.6, lift = Math.abs(Math.sin(t * 3.1)) * 0.7;
      girl.draw(t, dt, { pitch: 14, lean: 4, handN: [28 + wr, -16.6 - lift], handF: [24, -16.2] });
    },
    cam: (t) => [creep(t, start, end, 0.04), 300, 1420],
  };
};

// ---------------------------------------------------------------- 4. the textbook: day 49
const textbook          = (L, B, start, end) => {
  paperBg(L, '#efe9dc');
  const r = seeded(4), g = L.ink, y0 = 900, y1 = 1530;
  const S = 2.6, floor = 1600, seatY = floor - SEAT * S;
  // desk grain
  ln(g, Array.from({ length: 6 }, (_, i) => bow(0, 820 + i * 190, W, 840 + i * 190, 8)).join(' '), DW * 0.6).setAttribute('opacity', '0.3');
  bananaMilk(g, 930, 860, 2.1, PW);
  pa(g, '#c9a6b8', 'M60 840 Q60 800 100 800 L420 790 Q460 790 460 830 L460 850 L60 860Z', PW);
  ln(g, 'M80 820 L440 812', DW).setAttribute('opacity', '0.6');
  sh(g, R(30, y0 - 4, 1020, y1 - y0 + 20), PW).setAttribute('fill', '#5f6f6a');
  page(g, 45, 540, y0, y1, false); page(g, 540, 1035, y0, y1, true);
  ln(g, `M540 ${y0 + 14} L540 ${y1 + 10}`, DW);
  // left page: a diagram and text
  hangul(L.plain, 'Chapter 3', 210, y0 + 100, 40, { 'text-anchor': 'middle' });
  hangul(L.plain, 'Biology I', 290, y1 - 30, 22, { 'font-weight': 400, opacity: 0.7 });
  sh(g, poly([[150, 1230], [390, 1230], [180, 1050]]), PW);
  ln(g, 'M180 1230 l0 -22 l-22 0', DW);
  textLines(g, 100, 490, y0 + 150, 2, 44, r);
  textLines(g, 100, 490, 1300, 4, 44, r);
  // right page lines, then the taped note
  textLines(g, 590, 990, y0 + 70, 12, 44, r);
  const girl = createSitter(g, 'girl'); placeFig(girl.g, 980, seatY, S, -1);
  const noteG = el('g', { transform: 'translate(790 1215) rotate(-3)' }, L.ink);
  sketchNote(noteG, 450, 380, { tape: true, curl: true, seed: 7 });
  const wG = el('g', { transform: 'translate(790 1215) rotate(-3)' }, L.plain);
  const writing = handText(wG, L.defs, noteLines(start, end, ['Library.', '4:00 PM.', 'Come alone.']).slice(0, 3), -190, -70, 76, 104);
  // the page being turned to reveal it
  const turn = el('g', { filter: L.ink.getAttribute('filter')           }, L.top);
  const tp = shape(turn, PW), tl = pen(turn, DW);
  tl.setAttribute('opacity', '0.55');
  return {
    draw(t, dt) {
      girl.draw(t, dt, { pitch: 16, lean: 4, handN: [22, -12.6], handF: [11, -10.8] });
      writing.set(writeU('n2', t));
      const u = ease(B.cover, B.cover + 1.0, t);
      const c = Math.cos(u * Math.PI), fx = 540 + 495 * c, lift = 40 * Math.sin(u * Math.PI);
      tp.setAttribute('d', `M540 ${y0 + 14} Q${f((540 + fx) / 2)} ${f(y0 - 10 - lift)} ${f(fx)} ${f(y0 - lift * 0.6)} L${f(fx)} ${f(y1 - lift * 0.6)} Q${f((540 + fx) / 2)} ${f(y1 - 14 - lift)} 540 ${y1 + 10}Z`);
      const a = Math.min(540, fx) + 50 * Math.abs(c), b = Math.max(540, fx) - 50 * Math.abs(c);
      tl.setAttribute('d', Math.abs(c) > 0.2 ? Array.from({ length: 14 }, (_, i) => `M${f(a)} ${y0 + 70 + i * 44} L${f(b)} ${y0 + 71 + i * 44}`).join(' ') : '');
    },
    cam: (t) => [creep(t, start, end, 0.04), 790, 1215],
  };
};

// ---------------------------------------------------------------- 5. the library at 4:00
const library          = (L, B, start, end) => {
  paperBg(L);
  const S = 4.0, floor = 1560, seatY = floor - SEAT * S, tableY = floor - 43 * S;
  const g = L.ink, r = seeded(9);
  ln(g, `M0 ${floor} L${W} ${floor}`, PW);
  ln(g, `M0 ${floor + 60} L${W} ${floor + 62}`, DW * 0.7).setAttribute('opacity', '0.5');
  // window and light
  const view = outside(L.bg, L.defs, 410, 930, 260, 400, { seed: 21, gold: true, near: true, pw: DW, filter: L.ink.getAttribute('filter')           });
  windowFrame(g, 410, 930, 260, 400, PW, 2, 3);
  sh(g, R(115, 812, 160, 60), DW * 1.2); hangul(L.plain, 'Quiet', 195, 857, 40);
  sh(g, R(800, 812, 170, 60), DW * 1.2); hangul(L.plain, 'Library', 885, 857, 38);
  const shaftA = lightShaft(L.bg, [[410, 1330], [670, 1330], [520, 1560], [180, 1560]]);
  const shaftB = lightShaft(L.bg, [[410, 930], [670, 930], [670, 1330], [410, 1330]], 0.22);
  // shelves of books
  const shelf = (x0        , x1        ) => {
    sh(g, R(x0, 880, x1 - x0, floor - 880), PW);
    for (let k = 0; k < 5; k++) {
      const sy = 880 + 30 + k * 132;
      ln(g, `M${x0} ${sy + 110} L${x1} ${sy + 110}`, PW);
      let x = x0 + 10;
      while (x < x1 - 30) {
        const bw = r(14, 30), bh = r(70, 104), lean = r() < 0.08;
        const d = lean ? poly([[x, sy + 110], [x + bw, sy + 110], [x + bw + 26, sy + 110 - bh], [x + 26, sy + 110 - bh]]) : R(x, sy + 110 - bh, bw, bh);
        const n = sh(g, d, DW * 1.1);
        if (r() < 0.22) n.setAttribute('fill', r() < 0.5 ? '#8d7a66' : '#6f7770');
        x += bw + (lean ? 30 : r(0, 3));
      }
    }
  };
  shelf(30, 360); shelf(720, 1050);
  for (const [lx, s] of [[195, 'Fiction'], [885, 'History']]                      ) { sh(g, R(lx - 44, 888, 88, 36), DW); hangul(L.plain, s, lx, 916, 26, { 'font-weight': 600 }); }
  // table, his chair, her empty chair with the book
  sh(g, R(330, tableY - 10, 430, 16), PW);
  ln(g, `M350 ${tableY + 6} L346 ${floor} M740 ${tableY + 6} L744 ${floor}`, PW);
  chair(g, 240, seatY, S, 1, floor);
  chair(g, 860, seatY, S, -1, floor);
  const book = el('g', {}, g);
  pa(book, '#7a5b45', R(800, seatY - 26, 120, 22), PW);
  ln(book, `M806 ${seatY - 20} L914 ${seatY - 20}`, DW).setAttribute('stroke', '#e9e1d2');
  sh(g, R(470, tableY - 22, 90, 12), DW * 1.2);
  const boy = createSitter(L.top, 'boy'); placeFig(boy.g, 540, floor, 5.0);
  // the clock
  const cx = 540, cy = 815, cr = 74;
  sh(g, oval(cx, cy, cr, cr), PW);
  ln(g, oval(cx, cy, cr - 9, cr - 9), DW * 0.8);
  ln(g, Array.from({ length: 12 }, (_, i) => { const a = i * Math.PI / 6, r0 = i % 3 === 0 ? cr - 22 : cr - 16; return `M${f(cx + Math.sin(a) * r0)} ${f(cy - Math.cos(a) * r0)} L${f(cx + Math.sin(a) * (cr - 10))} ${f(cy - Math.cos(a) * (cr - 10))}`; }).join(' '), DW * 1.1);
  const hourH = pen(L.plain, 6), minH = pen(L.plain, 4.2), secH = pen(L.plain, 1.6);
  secH.setAttribute('stroke', '#7a3b2e');
  bl(L.plain, oval(cx, cy, 6, 6));
  const motes = dust(L.top, [200, 950, 480, 600], 34, 21);
  const hand = (n                , deg        , len        ) => { const a = deg * Math.PI / 180; n.setAttribute('d', `M${f(cx - Math.sin(a) * 10)} ${f(cy + Math.cos(a) * 10)} L${f(cx + Math.sin(a) * len)} ${f(cy - Math.cos(a) * len)}`); };
  return {
    draw(t, dt) {
      const m = 10 * ease(B.sweep, B.tenpast, t);
      hand(minH, m * 6, cr - 18);
      hand(hourH, 120 + m * 0.5, cr - 36);
      hand(secH, m * 360 + 6 * Math.floor(t - start), cr - 14);
      motes(t); view(t);
      const warm = smooth(B.sweep, B.tenpast + 2, t);
      shaftA.setAttribute('opacity', f(0.3 + 0.16 * warm)); shaftB.setAttribute('opacity', f(0.2 + 0.12 * warm));
      shaftA.setAttribute('fill', warm > 0.5 ? '#f0cf8e' : '#f1dca4');
      // he looks up at the clock, slumps when it passes ten past, then leans toward her chair
      const look = smooth(B.four - 0.3, B.four + 0.4, t) * (1 - smooth(B.tenpast + 0.3, B.tenpast + 1.0, t));
      const slump = smooth(B.tenpast + 0.3, B.tenpast + 1.2, t) * (1 - smooth(B.push - 0.2, B.push + 0.6, t));
      const lean = smooth(B.push - 0.2, B.push + 0.6, t);
      boy.draw(t, dt, { pitch: lerp(16, -16, look) + 14 * slump - 6 * lean, lean: lerp(4, -2, look) + 6 * slump + 8 * lean, handN: [26 + 3 * lean, -15.6], handF: [23, -15.4] });
      void book;
    },
    cam: (t) => {
      const back = glide(B.tenpast + 0.1, B.tenpast + 1.1, t), push = glide(B.push, B.push + 1.6, t);
      const k = lerp(1.6, 1.0, back) + 0.12 * push;
      const fx = back < 1 ? cx : lerp(cx, 860, push), fy = back < 1 ? cy : lerp(cy, seatY, push);
      return [k, back < 1 ? cx : fx, back < 1 ? cy : fy];
    },
  };
};

// ---------------------------------------------------------------- 6. the book: the folded page, then the sticky note
const bookScene          = (L, B, start, end) => {
  paperBg(L, '#efe9dc');
  const r = seeded(13);
  const S = 2.6, floor = 1600, seatY = floor - SEAT * S;
  const openG = el('g', {}, L.ink), openP = el('g', {}, L.plain);
  const y0 = 860, y1 = 1600, x0 = 90, x1 = 1000;
  sh(openG, R(30, y0 - 6, 990, y1 - y0 + 26), PW).setAttribute('fill', '#7a5b45');
  page(openG, 30, x0 + 10, y0 + 4, y1 - 4, false);
  const pg = sh(openG, '', PW);
  textLines(openG, 150, 940, y0 + 80, 5, 46, r);
  textLines(openG, 150, 940, 1340, 5, 46, r);
  const l1 = el('text', { x: 545, y: 1170, 'font-family': SERIF, 'font-size': 54, fill: '#1c1c1c', 'text-anchor': 'middle' }, openP); l1.textContent = pageLines(start, end, ['Some people look first.', 'Some people look longer.'])[0] ?? '';
  const l2 = el('text', { x: 545, y: 1250, 'font-family': SERIF, 'font-size': 54, fill: '#1c1c1c', 'text-anchor': 'middle' }, openP); l2.textContent = pageLines(start, end, ['Some people look first.', 'Some people look longer.'])[1] ?? '';
  const ul = el('path', { d: 'M248 1272 Q400 1266 545 1270 T842 1268 L846 1270', fill: 'none', stroke: PENCIL, 'stroke-width': 4.2, 'stroke-linecap': 'round', 'stroke-dasharray': 700, 'stroke-dashoffset': 700, opacity: 0.9 }, openP);
  const ear = shape(openG, PW), earCrease = pen(openG, DW);
  earCrease.setAttribute('opacity', '0.4');
  // the back cover with the sticky note
  const boy = createSitter(L.ink, 'boy'); placeFig(boy.g, 120, seatY, S, 1);
  const backG = el('g', { filter: L.ink.getAttribute('filter')          , opacity: 0 }, L.top);
  const backP = el('g', { opacity: 0 }, L.top);
  const cover = el('g', { transform: 'rotate(-2 540 1230)' }, backG);
  pa(cover, '#6e7a74', R(240, 820, 600, 820), PW);
  ln(cover, 'M262 820 L262 1640', DW).setAttribute('stroke', '#e6e2d8');
  pa(cover, '#e6e2d8', R(640, 1520, 160, 80), DW);
  ln(cover, Array.from({ length: 16 }, (_, i) => `M${652 + i * 9} 1532 l0 56`).join(' '), i0(2));
  const stickyG = el('g', {}, backG), stickyP = el('g', {}, backP);
  sketchNote(stickyG, 470, 440, { pin: true, curl: true, seed: 11 });
  const writing = handText(stickyP, L.defs, noteLines(start, end, ['Music room.', 'Now.']).slice(0, 2), -200, -40, 76, 120);
  return {
    draw(t, dt) {
      boy.draw(t, dt, { pitch: 16, lean: 4, handN: [26, -16.4], handF: [22, -16.2] });
      // dog-ear unfolds
      const k = 140 * (1 - ease(B.dogear, B.dogear + 0.7, t));
      pg.setAttribute('d', `M${x0} ${y0 + 14} Q${(x0 + x1) / 2} ${y0 - 10} ${f(x1 - k)} ${y0} L${x1} ${f(y0 + k)} L${x1} ${y1} Q${(x0 + x1) / 2} ${y1 - 14} ${x0} ${y1 + 10}Z`);
      ear.setAttribute('d', k > 2 ? poly([[x1 - k, y0], [x1, y0 + k], [x1 - k, y0 + k]]) : '');
      earCrease.setAttribute('d', k < 120 ? `M${x1 - 140} ${y0} L${x1} ${y0 + 140}` : '');
      ul.setAttribute('stroke-dashoffset', f(700 * (1 - ease(B.underline, B.underline + 1.1, t))));
      // flip to the back cover, then the sticky note settles on it
      // the page leaves completely before the back cover arrives: no double exposure
      const fo = smooth(B.flip, B.flip + 0.25, t), fl = smooth(B.flip + 0.25, B.flip + 0.5, t);
      backG.setAttribute('opacity', f(fl)); backP.setAttribute('opacity', f(fl));
      openG.setAttribute('opacity', f(1 - fo)); openP.setAttribute('opacity', f(1 - fo));
      const s = ease(B.flip + 0.35, B.flip + 1.0, t);
      const tr = `translate(${f(560 + 140 * (1 - s))} ${f(1190 - 120 * (1 - s))}) rotate(${f(4 + 10 * (1 - s))})`;
      stickyG.setAttribute('transform', tr); stickyP.setAttribute('transform', tr);
      // keep the quote (sticky note) visible for the whole scene, not only after the flip
      stickyG.setAttribute('opacity', '1'); stickyP.setAttribute('opacity', '1');
      writing.set(writeU('n3', t));
    },
    cam: (t) => [creep(t, start, B.flip, 0.03) * (t > B.flip ? creep(t, B.flip, end, 0.03) : 1), 545, 1230],
  };
};
function i0(n        ) { return n; }

// ---------------------------------------------------------------- 7. the music-room door
const door          = (L, B, start, end) => {
  paperBg(L);
  const g = L.ink, floor = 1600, x0 = 330, x1 = 750, top = 860;
  ln(g, `M0 ${floor} L${W} ${floor}`, PW);
  ln(g, `M0 ${floor - 24} L${W} ${floor - 24}`, DW);
  // inside the doorway: a bright room, the far window, light
  el('rect', { x: x0, y: top, width: x1 - x0, height: floor - top, fill: '#fffdf6' }, L.bg);
  lightShaft(L.bg, [[x0 + 120, top], [x1, top], [x1, floor - 40], [x0 + 40, floor]], 0.28);
  ln(g, `M${x0 + 150} ${top + 120} L${x0 + 330} ${top + 120} L${x0 + 330} ${top + 420} L${x0 + 150} ${top + 420}Z M${x0 + 240} ${top + 120} L${x0 + 240} ${top + 420}`, DW);
  ln(g, `M${x0} ${floor - 120} L${x1} ${floor - 140}`, DW * 0.8).setAttribute('opacity', '0.5');
  // frame and sign
  ln(g, `M${x0 - 24} ${floor} L${x0 - 24} ${top - 24} L${x1 + 24} ${top - 24} L${x1 + 24} ${floor} M${x0} ${floor} L${x0} ${top} L${x1} ${top} L${x1} ${floor}`, PW);
  sh(g, R(430, 764, 220, 64), DW * 1.2);
  hangul(L.plain, 'Music Room', 540, 812, 42, { 'letter-spacing': 4 });
  // corridor wall beside the door: a notice board and a window onto the yard
  sh(g, R(40, 960, 240, 300), PW); pa(g, '#c8a878', R(52, 972, 216, 276), DW);
  for (const [nx, ny, nw, nh, rr] of [[70, 990, 80, 100, -3], [170, 1000, 80, 110, 4], [90, 1110, 140, 110, 1]]              ) { const n = sh(g, R(nx, ny, nw, nh), DW); n.setAttribute('transform', `rotate(${rr} ${nx + nw / 2} ${ny + nh / 2})`); }
  hangul(L.plain, 'Choir', 160, 1170, 26, { 'font-weight': 700 });
  const yard = outside(L.bg, L.defs, 810, 900, 230, 330, { seed: 31, pw: DW, filter: L.ink.getAttribute('filter')           });
  windowFrame(g, 810, 900, 230, 330, PW, 1, 2);
  const dg = el('g', {}, L.ink);
  const panel = shape(dg, PW), glass = shape(dg, DW * 1.2), knob = blot(dg), edge = pen(dg, PW);
  return {
    draw(t) {
      const th = 72 * ease(B.push, B.push + 1.3, t) * Math.PI / 180, c = Math.cos(th), s = Math.sin(th);
      const fx = x0 + (x1 - x0) * c, dy = 34 * s;
      panel.setAttribute('d', poly([[x0, top], [fx, top + dy], [fx, floor - dy], [x0, floor]]));
      const gx0 = x0 + 120 * c, gx1 = x0 + 300 * c;
      glass.setAttribute('d', poly([[gx0, top + 80 + dy * 0.3], [gx1, top + 80 + dy * 0.7], [gx1, top + 340 + dy * 0.7], [gx0, top + 340 + dy * 0.3]]));
      knob.setAttribute('d', oval(x0 + 380 * c, 1240, 12 * Math.max(0.35, c), 12));
      edge.setAttribute('d', `M${f(fx)} ${f(top + dy)} L${f(fx + 10 * s)} ${f(top + dy - 4)} L${f(fx + 10 * s)} ${f(floor - dy + 4)} L${f(fx)} ${f(floor - dy)}`);
      yard(t);
    },
    cam: (t) => [1 + 0.1 * glide(B.push, end, t), 560, 1220],
  };
};

// ---------------------------------------------------------------- music room: piano, window, her
function musicRoom(L        , S        , hx        , floor        , wide         ) {
  const g = L.ink, seatY = floor - SEAT * S;
  ln(g, `M0 ${floor} L${W} ${floor}`, PW);
  // window behind the seat
  const wx0 = wide ? 560 : 300, wx1 = 1050;
  const view = outside(L.bg, L.defs, wx0, 820, wx1 - wx0, seatY - 160 - 820, { seed: wide ? 41 : 43, near: true, gold: true, pw: DW, filter: L.ink.getAttribute('filter')           });
  windowFrame(g, wx0, 820, wx1 - wx0, seatY - 160 - 820, PW, 2, 2);
  lightShaft(L.bg, [[wx0, 820], [wx1, 820], [wx1 - 80, floor], [wx0 - 260, floor]], 0.26);
  // window seat
  sh(g, R(wide ? 180 : 0, seatY, W, 18), PW);
  ln(g, `M${wide ? 190 : 0} ${seatY + 18} L${wide ? 190 : 0} ${floor} M${wide ? 180 : 0} ${seatY + 60} L${W} ${seatY + 60}`, DW);
  if (wide) {
    // upright piano
    sh(g, R(40, 1130, 330, floor - 1130), PW);
    sh(g, R(30, 1300, 350, 40), PW);
    ln(g, Array.from({ length: 13 }, (_, i) => `M${50 + i * 25} 1300 l0 40`).join(' '), DW * 0.8);
    bl(g, Array.from({ length: 13 }, (_, i) => [1, 2, 4, 5, 6].includes(i % 7) ? R(50 + i * 25 - 7, 1300, 13, 24) : '').join(' '));
    sh(g, R(90, 1190, 230, 80), DW * 1.2);
    ln(g, 'M110 1215 l190 0 M110 1235 l190 0 M110 1255 l190 0', DW * 0.6).setAttribute('opacity', '0.6');
    ln(g, `M70 ${floor} l0 -40 M340 ${floor} l0 -40`, DW);
    janggu(g, 205, 1088, 1.0, PW);
    hangul(L.plain, '♪ Song', 205, 1247, 32, { 'font-weight': 600 });
  }
  return { seatY, view };
}
function notebookProp(prop             ) {
  sh(prop, 'M7 -13.4 L24.6 -15.6 L25.6 -10.6 L8 -8.4Z', 0.9);
  ln(prop, 'M10 -11.8 l2 -0.3 M13 -12.2 l2 -0.3 M16 -12.6 l2 -0.3 M19 -13 l2 -0.3', 0.5);
}

const room          = (L, B, start, end) => {
  paperBg(L);
  const S = 4.0, hx = 820;
  const { seatY, view } = musicRoom(L, S, hx, 1600, true);
  const girl = createSitter(L.ink, 'girl'); placeFig(girl.g, hx, seatY, S, -1);
  notebookProp(girl.prop);
  return {
    draw(t, dt) {
      view(t);
      const s = smooth(B.shift, B.shift + 0.7, t);
      girl.draw(t, dt, { pitch: 26 - 6 * s, lean: 8 - 3 * s, handN: [22, -12.6 - 3 * s], handF: [11, -10.8 - 2.6 * s] });
      girl.prop.setAttribute('transform', `translate(0 ${f(-2.8 * s)})`);
    },
    cam: (t) => [creep(t, start, end, 0.07), 760, 1400],
  };
};

// ---------------------------------------------------------------- 8. the tally marks: 52
const tally          = (L, B, start, end) => {
  paperBg(L, '#efe9dc');
  const g = L.ink, r = seeded(52);
  const px0 = 120, px1 = 960, py0 = 860, py1 = 1640;
  const lf = pa(L.bg, GINKGO, leafPath(80), DW); lf.setAttribute('transform', 'translate(1010 900) rotate(25)');
  sh(g, R(px0, py0, px1 - px0, py1 - py0), PW);
  ln(g, Array.from({ length: 11 }, (_, i) => `M${px0 + 10} ${py0 + 120 + i * 64} L${px1 - 10} ${py0 + 121 + i * 64}`).join(' '), DW * 0.6).setAttribute('opacity', '0.18');
  for (let i = 0; i < 14; i++) { const x = px0 + 40 + i * 58; sh(g, oval(x, py0 + 20, 9, 9), DW); ln(g, `M${x} ${py0 + 11} q-6 -24 6 -36`, PW); }
  // 10 groups of five and 2 singles = 52
  const groups                                                = [];
  const TT = (k        ) => B.count + (B.counted - 0.05 - B.count) * Math.pow((k + 1) / 11, 0.72);
  for (let k = 0; k < 11; k++) {
    const row = Math.floor(k / 3), col = k % 3;
    const gx = px0 + 90 + col * 260, gy = py0 + 140 + row * 160;
    const n = k === 10 ? 2 : 5;
    const d           = [];
    for (let i = 0; i < Math.min(n, 4); i++) { const x = gx + i * 34 + r(-3, 3); d.push(`M${f(x + r(-4, 4))} ${f(gy + r(-5, 3))} Q${f(x + r(-3, 3))} ${gy + 55} ${f(x + r(-4, 4))} ${f(gy + 112 + r(-4, 4))}`); }
    if (n === 5) d.push(`M${f(gx - 22)} ${f(gy + 86 + r(-6, 6))} Q${gx + 50} ${gy + 54} ${f(gx + 128)} ${f(gy + 22 + r(-6, 6))}`);
    const node = pen(g, 4.4); node.setAttribute('d', d.join(' ')); node.setAttribute('stroke', PENCIL); node.setAttribute('opacity', '0.55');
    groups.push({ node, c: [gx + (n === 5 ? 52 : 16), gy + 120], t: TT(k) });
  }
  // his fingertip counting
  const finger = el('g', { filter: L.ink.getAttribute('filter')           }, L.top);
  const fing = shape(finger, PW), nail = pen(finger, DW);
  return {
    draw(t) {
      let at      = [px1 - 60, py1 + 200], last = -1;
      groups.forEach((gr, k) => { const on = t >= gr.t; gr.node.setAttribute('stroke', on ? '#1c1c1c' : PENCIL); gr.node.setAttribute('opacity', on ? '1' : '0.55'); if (on) last = k; });
      if (t >= B.count - 0.4) {
        const k = last + 1;
        const prev = last >= 0 ? groups[last].c : [px0 + 60, py1 + 120]       ;
        const next = k < groups.length ? groups[k] : null;
        if (next) { const t0 = last >= 0 ? groups[last].t : B.count - 0.4; const u = minJerk(clamp((t - t0) / Math.max(0.12, next.t - t0), 0, 1)); at = [lerp(prev[0], next.c[0], u), lerp(prev[1], next.c[1], u) - 26 * Math.sin(Math.PI * u)]; }
        else at = prev;
      }
      const [x, y] = at; void x; void y; return;
      fing.setAttribute('d', `M${f(x - 30)} ${f(y + 900)} L${f(x - 28)} ${f(y + 30)} Q${f(x - 26)} ${f(y - 12)} ${f(x)} ${f(y - 14)} Q${f(x + 26)} ${f(y - 12)} ${f(x + 28)} ${f(y + 30)} L${f(x + 32)} ${f(y + 900)}Z`);
      nail.setAttribute('d', `M${f(x - 14)} ${f(y + 8)} Q${f(x)} ${f(y - 6)} ${f(x + 14)} ${f(y + 8)}`);
    },
    cam: (t) => [creep(t, start, end, 0.05), 540, 1250],
  };
};

// ---------------------------------------------------------------- 9. she looks up
const twist          = (L, B, start, end) => {
  paperBg(L);
  const S = 5.6, hx = 690;
  const { seatY, view } = musicRoom(L, S, hx, 1760, false);
  const girl = createSitter(L.ink, 'girl', 1.2); placeFig(girl.g, hx, seatY, S, -1);
  notebookProp(girl.prop);
  return {
    draw(t, dt) {
      view(t);
      const up = t >= B.look ? 1 : 0;
      girl.draw(t, dt, { pitch: lerp(26, -6, up), lean: lerp(8, 1, up), handN: [22, -12.6], handF: [11, -10.8], smile: t >= B.look + 0.5 ? 0.6 : 0 });
    },
    cam: (t) => [creep(t, start, end, 0.03), 600, 1300],
  };
};

// ---------------------------------------------------------------- 10. both laughing
const laugh          = (L, B, start, end) => {
  paperBg(L);
  const S = 4.0;
  const { seatY, view } = musicRoom(L, S, 760, 1600, true);
  const girl = createSitter(L.ink, 'girl'); placeFig(girl.g, 800, seatY, S, -1);
  notebookProp(girl.prop);
  const boy = createSitter(L.ink, 'boy'); placeFig(boy.g, 470, seatY, S, 1);
  return {
    draw(t, dt) {
      view(t);
      const l = smooth(B.laugh, B.laugh + 0.3, t);
      const back = Math.sin((t - B.laugh) * 2.4) * 6;
      girl.draw(t, dt, { pitch: lerp(-6, -12 + back, l), lean: lerp(1, -4 + back * 0.5, l), handN: [20, -12.6], handF: [11, -10.8], shake: l, smile: l, happy: l });
      boy.draw(t, dt, { pitch: lerp(4, -10 - back, l), lean: lerp(2, 10 - back, l), handN: [8, -10], handF: [12, -14], shake: l * 0.9, smile: l, happy: l });
    },
    cam: (t) => [creep(t, start, end, 0.02), 640, 1400],
  };
};

// ---------------------------------------------------------------- 11. black, then a fresh page: Day 1.
const black          = (L, B, start, end) => {
  paperBg(L, NIGHT);
  const S = 4.0, floor = 1600, seatY = floor - SEAT * S;
  const pgG = el('g', {}, L.ink), pgP = el('g', {}, L.plain);
  const girl = createSitter(L.ink, 'girl'); placeFig(girl.g, 920, seatY, S, -1);
  sh(pgG, R(170, 1000, 740, 560), PW).setAttribute('fill', PAPERC);
  ln(pgG, Array.from({ length: 7 }, (_, i) => `M190 ${1080 + i * 64} L890 ${1081 + i * 64}`).join(' '), DW * 0.6).setAttribute('opacity', '0.2');
  ln(pgG, 'M260 1000 L260 1560', DW * 0.6).setAttribute('opacity', '0.25');
  const writing = handText(pgP, L.defs, noteLines(start, end, ['Day 1.']).slice(0, 1), 540, 1330, 170, 0, 'middle');
  return {
    draw(t, dt) {
      girl.draw(t, dt, { pitch: 14, lean: 3, handN: [22, -12.6], handF: [11, -10.8] });
      const u = 1 - Math.pow(1 - clamp((t - B.page) / 0.8, 0, 1), 3);
      const tr = `translate(0 ${f((1 - u) * 900)}) rotate(${f(-2 * u)} 540 1280)`;
      pgG.setAttribute('transform', tr); pgP.setAttribute('transform', tr);
      pgG.setAttribute('opacity', t < B.page ? '0' : '1');
      writing.set(writeU('n4', t));
    },
  };
};

// ---------------------------------------------------------------- 12. the next morning: the walk to school
const street          = (L, B, start, end) => {
  paperBg(L);
  const S = 3.0, ground = 1600;
  const filt = L.ink.getAttribute('filter')          ;
  // far layer (parallax): sky, hills, apartment blocks, distant ginkgo trees
  const far = el('g', {}, L.bg);
  const farView = outside(far, L.defs, -400, 760, 2800, 660, { seed: 51, pw: DW, filter: filt });
  // near layer: school wall with its sign, sidewalk trees, pavement, road
  const world = el('g', {}, L.ink), worldP = el('g', {}, L.plain);
  pa(world, '#e4dccb', R(-400, 1440, 3200, 100), PW);
  ln(world, Array.from({ length: 40 }, (_, i) => `M${-400 + i * 80} 1440 l0 100`).join(' '), DW * 0.6).setAttribute('opacity', '0.5');
  sh(world, R(1500, 1300, 300, 70), PW);
  hangul(worldP, 'High School', 1650, 1348, 40);
  for (let i = 0; i < 8; i++) ginkgoTree(world, -200 + i * 420, 1560, 560, 60 + i, PW);
  ln(world, `M-400 1540 L2800 1540 M-400 ${ground} L2800 ${ground} M-400 1660 L2800 1660`, PW);
  ln(world, Array.from({ length: 30 }, (_, i) => `M${-400 + i * 110} 1540 l-20 120`).join(' '), DW * 0.6).setAttribute('opacity', '0.5');
  ln(world, Array.from({ length: 22 }, (_, i) => `M${-400 + i * 160} 1790 l70 0`).join(' '), PW).setAttribute('opacity', '0.6');
  const rr = seeded(77);
  const fl = paint(world, GINKGO, 0); fl.setAttribute('d', Array.from({ length: 90 }, () => `M${f(rr(-400, 2800))} ${f(rr(1548, 1655))} m-7 0 a7 3 0 1 0 14 0 a7 3 0 1 0 -14 0`).join(' '));
  // the two of them
  const boy = createSitter(world, 'boy');
  const girl = createSitter(world, 'girl');
  const book = pa(girl.prop, '#9fb4a2', 'M4.6 -27 L12.4 -26 L11.6 -8.4 L3.8 -9.4Z', 0.9);
  ln(girl.prop, 'M5.4 -25.4 L5 -10', 0.5);
  void book;
  const walk = gait({ kind: 'walk' });
  const run = gait({ kind: 'run', thigh: 23, shin: 23, stride: 30, lift: 9, period: 0.64, ankleY: 118.4, heelKick: 3 });
  const vW = walk.speed * S, vR = run.speed * S;
  const girlX = (t        ) => 380 + vW * (t - B.walk);
  // his speed eases from a run to her walking pace as he reaches her; solve where he must start
  const vBoy = (t        ) => lerp(vR, vW, smooth(B.meet - 0.6, B.meet, t));
  let ahead = 0;
  for (let tt = B.run; tt < B.meet + 0.6; tt += 1 / 60) ahead += vBoy(tt) / 60;
  const boyStart = girlX(B.meet + 0.6) - 70 - ahead;
  let bx = boyStart, pr = 0, pw = 0, gp = 0;
  const rel = (pz     ) => ({ front: pz.front, feet: pz.feet.map((fo     ) => ({ ankle: [fo.ankle[0] - pz.hip[0], fo.ankle[1] - pz.hip[1]]       , knee: [fo.knee[0] - pz.hip[0], fo.knee[1] - pz.hip[1]]       , pitch: fo.pitch })) });
  const mixPose = (a     , b     , k        ) => ({ front: k < 0.5 ? a.front : b.front, feet: a.feet.map((fa     , i        ) => { const fb = b.feet[i]; return { ankle: [lerp(fa.ankle[0], fb.ankle[0], k), lerp(fa.ankle[1], fb.ankle[1], k)]       , knee: [lerp(fa.knee[0], fb.knee[0], k), lerp(fa.knee[1], fb.knee[1], k)]       , pitch: lerp(fa.pitch, fb.pitch, k) }; }) });
  return {
    draw(t, dt) {
      farView(t);
      const gx = girlX(t);
      gp += dt / walk.period;
      const gpz = walk.pose(gp);
      const met = smooth(B.meet - 0.2, B.meet + 0.6, t);
      girl.g.setAttribute('transform', `translate(${f(gx)} ${f(ground + (gpz.hip[1] - 120) * S)}) scale(${S})`);
      girl.draw(t, dt, { pitch: 6 - 8 * met, lean: 2, handN: [10, -17.5], handF: [8, -15.5], legs: rel(gpz), smile: 0.2 + 0.5 * met });
      // him: off-screen until he runs in from the left
      if (t >= B.run) { bx += vBoy(t) * dt; pr += dt / run.period; pw += dt / walk.period; }
      const k = smooth(B.meet - 0.6, B.meet, t);
      const rp = run.pose(pr), wp = walk.pose(pw);
      const hipY = lerp(rp.hip[1], wp.hip[1], k);
      const legs = mixPose(rel(rp), rel(wp), k);
      boy.g.setAttribute('opacity', t >= B.run ? '1' : '0');
      boy.g.setAttribute('transform', `translate(${f(bx)} ${f(ground - 10 + (hipY - 120) * S * 0.97)}) scale(${S * 0.97})`);
      const sr = Math.sin(2 * Math.PI * pr), sw = Math.sin(2 * Math.PI * pw);
      const runArmsN      = [6 + 7 * sr, -15 - 3 * Math.cos(2 * Math.PI * pr)], runArmsF      = [6 - 7 * sr, -15 + 3 * Math.cos(2 * Math.PI * pr)];
      const walkN      = [3 + 7 * sw, -1.5], walkF      = [1 - 7 * sw, -1.5];
      boy.draw(t, dt, { pitch: -2, lean: lerp(14, 3, k), handN: [lerp(runArmsN[0], walkN[0], k), lerp(runArmsN[1], walkN[1], k)], handF: [lerp(runArmsF[0], walkF[0], k), lerp(runArmsF[1], walkF[1], k)], legs, smile: 0.3 + 0.4 * met });
      // camera follows her; the far layer moves at half speed
      const camX = gx - 560;
      world.setAttribute('transform', `translate(${f(-camX)} 0)`); worldP.setAttribute('transform', `translate(${f(-camX)} 0)`);
      far.setAttribute('transform', `translate(${f(-camX * 0.45)} 0)`);
    },
  };
};

/** a kid seen from behind, walking away; feet at (0,0), local units (~95 tall) */
function createRear(parent         , who                ) {
  const girl = who === 'girl', lw = 1.15;
  const g = el('g', {}, parent);
  const SK = '#ffd9c2', top = girl ? 'url(#knit)' : 'url(#plaid)';
  const legs = [0, 1].map(() => girl ? solid(limb(g, 4.4, lw), SK) : limb(g, 5.4, lw));
  const socks = girl ? [0, 1].map(() => limb(g, 4.8, lw * 0.8)) : [];
  const shoes = [0, 1].map(() => shape(g, lw));
  const skirt = girl ? paint(g, 'url(#plaid)', lw) : null;
  const outerArm = solid(limb(g, 4.4, lw), top), outerHand = paint(g, SK, lw);
  const body = paint(g, top, lw);
  const hairBack = girl ? paint(g, '#4e4440', lw) : null;   // her long hair falls over the cardigan
  const neck = paint(g, SK, lw);
  const ears = paint(g, SK, lw * 0.8);
  const head = paint(g, SK, lw);
  const hair = paint(g, '#4e4440', lw);
  const band = girl ? el('path', { fill: 'none', stroke: '#d9654a', 'stroke-width': 2.6, 'stroke-linecap': 'round' }, g) : null;
  const bow = girl ? paint(g, '#d9654a', lw * 0.8) : null;
  const hi = el('path', { fill: 'none', stroke: '#a59c96', 'stroke-width': 0.9, 'stroke-linecap': 'round' }, g);
  const innerArm = solid(limb(g, 4.4, lw), top), innerHand = paint(g, SK, lw);
  const hipY = girl ? -46 : -49, shY = girl ? -73 : -79, hy = girl ? -85 : -92;
  return {
    g,
    draw(phase        , inner     , side        ) {
      const bobY = -Math.abs(Math.sin(Math.PI * 2 * phase)) * 0.9;
      [0, 1].forEach((i) => {
        const sx = (i ? 1 : -1) * 3.6, ph = 2 * Math.PI * phase + i * Math.PI;
        const lift = Math.max(0, Math.sin(ph)) * 4;
        const hip      = [sx * 0.9, hipY + bobY], kn      = [sx * 1.04, hipY / 2 - lift * 0.4], an      = [sx, -2.4 - lift];
        legs[i].draw([hip, kn, an], [0.1, 0.2]);
        if (girl) socks[i].draw([[sx * 1.02, -15 - lift * 0.7], an], [0.1, 0.1]);
        shoes[i].setAttribute('d', `M${f(sx - 3.2)} ${f(an[1] + 0.6)} Q${f(sx)} ${f(an[1] - 2.4)} ${f(sx + 3.2)} ${f(an[1] + 0.6)} L${f(sx + 3)} ${f(an[1] + 2.6)} L${f(sx - 3)} ${f(an[1] + 2.6)}Z`);
      });
      const y = bobY;
      if (girl) {
        skirt .setAttribute('d', `M-7.4 ${f(-53 + y)} L-10.6 ${f(-37 + y)} Q0 ${f(-35 + y)} 10.6 ${f(-37 + y)} L7.4 ${f(-53 + y)}Z`);
        body.setAttribute('d', `M-9.6 ${f(shY + 1 + y)} Q0 ${f(shY - 3 + y)} 9.6 ${f(shY + 1 + y)} L10.4 ${f(-52 + y)} Q0 ${f(-50 + y)} -10.4 ${f(-52 + y)}Z`);
      } else body.setAttribute('d', `M-10.6 ${f(shY + 1 + y)} Q0 ${f(shY - 3 + y)} 10.6 ${f(shY + 1 + y)} L11.8 ${f(-42 + y)} Q0 ${f(-40 + y)} -11.8 ${f(-42 + y)}Z`);
      neck.setAttribute('d', R(-2.4, shY - 6 + y, 4.8, 6));
      ears.setAttribute('d', `${oval(-7.4, hy + 1 + y, 1.6, 2.2)} ${oval(7.4, hy + 1 + y, 1.6, 2.2)}`);
      head.setAttribute('d', oval(0, hy + y, 7.4, 8.2));
      if (girl) {
        const sway = Math.sin(Math.PI * 2 * phase) * 0.8;
        hair.setAttribute('d', `M-7.8 ${f(hy - 1 + y)} Q-8 ${f(hy - 10 + y)} 0 ${f(hy - 10.4 + y)} Q8 ${f(hy - 10 + y)} 7.8 ${f(hy - 1 + y)} Q8.4 ${f(hy + 6 + y)} 6 ${f(hy + 8 + y)} L-6 ${f(hy + 8 + y)} Q-8.4 ${f(hy + 6 + y)} -7.8 ${f(hy - 1 + y)}Z`);
        hairBack .setAttribute('d', `M-8.2 ${f(hy + y)} Q${f(-10.4 + sway)} ${f(hy + 14 + y)} ${f(-9 + sway)} ${f(hy + 26 + y)} Q${f(-5 + sway)} ${f(hy + 29 + y)} ${f(-2 + sway)} ${f(hy + 27 + y)} Q${f(1 + sway)} ${f(hy + 30 + y)} ${f(4 + sway)} ${f(hy + 27 + y)} Q${f(7.6 + sway)} ${f(hy + 29 + y)} ${f(9 + sway)} ${f(hy + 25 + y)} Q${f(10.4 + sway)} ${f(hy + 12 + y)} 8.2 ${f(hy + y)}Z`);
        band .setAttribute('d', `M-7.6 ${f(hy - 3 + y)} Q0 ${f(hy - 9.6 + y)} 7.6 ${f(hy - 3 + y)}`);
        bow .setAttribute('d', `M-3 ${f(hy - 8.6 + y)} Q-8 ${f(hy - 14 + y)} -9.4 ${f(hy - 10 + y)} Q-7 ${f(hy - 8 + y)} -3 ${f(hy - 8 + y)}Z M-2 ${f(hy - 8.8 + y)} Q-1 ${f(hy - 15 + y)} 2.4 ${f(hy - 13.6 + y)} Q1.4 ${f(hy - 10.4 + y)} -1.2 ${f(hy - 8.2 + y)}Z`);
        hi.setAttribute('d', `M-4 ${f(hy - 6 + y)} q2 -1.6 4 -1.4 M-6 ${f(hy + 4 + y)} q0.6 3 -0.2 6`);
      } else {
        hair.setAttribute('d', `M-7.6 ${f(hy - 1 + y)} Q-8 ${f(hy - 11 + y)} 0 ${f(hy - 11.4 + y)} Q8 ${f(hy - 11 + y)} 7.6 ${f(hy - 1 + y)} Q7.4 ${f(hy + 4 + y)} 5.4 ${f(hy + 5.6 + y)} Q0 ${f(hy + 4.4 + y)} -5.4 ${f(hy + 5.6 + y)} Q-7.4 ${f(hy + 4 + y)} -7.6 ${f(hy - 1 + y)}Z`);
        hi.setAttribute('d', `M-3 ${f(hy - 7 + y)} q2 -1.4 4.4 -1 M-1 ${f(hy - 4.6 + y)} q1.6 -0.8 3 -0.6`);
      }
      // the outer arm swings; the inner arm reaches for the other one's hand
      const so      = [-side * 9.4, shY + 2 + y], si      = [side * 9.4, shY + 2 + y];
      const swing = Math.sin(2 * Math.PI * phase) * 2.2;
      const ho      = [-side * 11.2, -44 + swing + y];
      outerArm.draw([so, [-side * 11, (so[1] + ho[1]) / 2], ho], [0.1, 0.2]);
      outerHand.setAttribute('d', oval(ho[0], ho[1], 2.1, 2.3));
      const mid      = [(si[0] + inner[0]) / 2 - side * 0.6, (si[1] + inner[1]) / 2 + 0.8];
      innerArm.draw([si, mid, inner], [0.1, 0.2]);
      innerHand.setAttribute('d', oval(inner[0], inner[1], 2.2, 2.4));
    },
  };
}

// ---------------------------------------------------------------- 13. from behind: holding hands, walking to the gate
const back          = (L, B, start, end) => {
  paperBg(L);
  const filt = L.ink.getAttribute('filter')          ;
  const VPx = 540, VPy = 1060;
  const sky = outside(L.bg, L.defs, -10, 700, 1100, 380, { seed: 61, pw: DW, filter: filt });
  const g = L.ink;
  // the school at the end of the street, and its gate
  sh(g, R(380, 900, 320, 170), PW);
  ln(g, Array.from({ length: 4 }, (_, r) => Array.from({ length: 6 }, (_, c) => R(396 + c * 50, 914 + r * 38, 36, 24)).join(' ')).join(' '), DW * 0.8);
  sh(g, R(430, 1000, 22, 70), PW); sh(g, R(628, 1000, 22, 70), PW);
  sh(g, R(450, 1004, 180, 30), DW * 1.2);
  hangul(L.plain, 'High School', 540, 1027, 22);
  // the street in perspective
  el('rect', { x: -200, y: VPy, width: W + 400, height: H - VPy + 200, fill: '#e6dfcf' }, L.bg);
  const road = el('path', { d: poly([[-200, H + 40], [W + 200, H + 40], [600, VPy + 10], [480, VPy + 10]]), fill: '#ede7da' }, L.bg);
  void road;
  ln(g, `M-200 ${H} L480 ${VPy + 10} M${W + 200} ${H} L600 ${VPy + 10}`, PW);
  ln(g, `M-420 ${H} L462 ${VPy + 10} M${W + 420} ${H} L618 ${VPy + 10}`, DW);
  for (let i = 0; i < 9; i++) { const u = Math.pow(i / 9, 1.8); const y = lerp(VPy + 14, H + 40, u), l = 8 + 90 * u; ln(g, `M${VPx} ${f(y)} L${VPx} ${f(y + l * 0.5)}`, 1 + 5 * u).setAttribute('opacity', '0.5'); }
  // ginkgo trees down both sides, smaller with distance
  for (let k = 5; k >= 0; k--) {
    const s = 1 / (1 + 0.7 * k);
    const by = VPy + (1900 - VPy) * s * 0.95;
    ginkgoTree(g, VPx - 560 * s - 60 * s, by, 900 * s, 80 + k, PW * Math.max(0.5, s));
    ginkgoTree(g, VPx + 560 * s + 60 * s, by, 860 * s, 90 + k, PW * Math.max(0.5, s));
  }
  const rr = seeded(81);
  paint(g, GINKGO, 0).setAttribute('d', Array.from({ length: 120 }, () => { const u = rr(0.05, 1), y = lerp(VPy + 10, H, u * u); const half = lerp(60, 640, u * u); const x = VPx + rr(-half, half); const s = 2 + 9 * u * u; return `M${f(x - s)} ${f(y)} a${f(s)} ${f(s * 0.45)} 0 1 0 ${f(2 * s)} 0 a${f(s)} ${f(s * 0.45)} 0 1 0 ${f(-2 * s)} 0`; }).join(' '));
  const her = createRear(L.ink, 'girl'), him = createRear(L.ink, 'boy');
  // big leaves drifting past the lens
  const near = Array.from({ length: 7 }, (_, i) => ({ x: rr(0, W), ph: rr(0, 1), per: rr(4, 7), sz: rr(26, 44), sp: rr(0, 6), n: paint(L.top, GINKGO, 2) }));
  return {
    draw(t) {
      sky(t);
      const u = Math.max(0, t - B.go);
      const s = 3.3 / (1 + 0.15 * u);
      const footY = VPy + (1820 - VPy) * (s / 3.3);
      const phase = u / 1.0;
      for (const [fig, sx, side, ph] of [[him, 15.5, -1, 0.5], [her, -15.5, 1, 0]]                                   ) {
        fig.g.setAttribute('transform', `translate(${f(VPx + sx * s)} ${f(footY)}) scale(${f(s)})`);
        fig.draw(phase + ph, [-sx, -40], side);   // the two inner hands meet in the gap between them
      }
      for (const L2 of near) {
        const v = ((t / L2.per + L2.ph) % 1 + 1) % 1;
        L2.n.setAttribute('d', leafPath(L2.sz));
        L2.n.setAttribute('transform', `translate(${f(L2.x + Math.sin(t * 1.2 + L2.sp) * 50)} ${f(-60 + v * (H + 120))}) rotate(${f(Math.sin(t * 1.8 + L2.sp) * 80)}) scale(${f(Math.cos(t * 1.5 + L2.sp))} 1)`);
      }
    },
    cam: (t) => [creep(t, start, end, 0.03), VPx, 1300],
  };
};

// ---------------------------------------------------------------- character sheets (assets)
// Six poses per character on a 2x3 grid (cells 540x640). On paper with labels for the sheet,
// or on keyable green without labels for transparent cutouts.
const POSES = ['sitting', 'smile', 'laugh', 'walk', 'run', 'back']         ;
export const SHEET_CELL = { w: 540, h: 640, top: 0 };
function sheet(who                , green         )          {
  return (L) => {
    paperBg(L, green ? '#00ff00' : PAPERC);
    const S = 5.0;
    const walk = gait({ kind: 'walk' });
    const run = gait({ kind: 'run', thigh: 23, shin: 23, stride: 30, lift: 9, period: 0.64, ankleY: 118.4, heelKick: 3 });
    const rel = (pz     ) => ({ front: pz.front, feet: pz.feet.map((fo     ) => ({ ankle: [fo.ankle[0] - pz.hip[0], fo.ankle[1] - pz.hip[1]]       , knee: [fo.knee[0] - pz.hip[0], fo.knee[1] - pz.hip[1]]       , pitch: fo.pitch })) });
    const cells = POSES.map((pose, i) => {
      const cx = (i % 2) * 540 + 270, cy = Math.floor(i / 2) * 640;
      if (!green) {
        const lab = el('text', { x: cx, y: cy + 80, 'font-family': HAND, 'font-size': 56, fill: '#2b2832', 'text-anchor': 'middle' }, L.plain);
        lab.textContent = pose;
      }
      if (pose === 'back') {
        const r = createRear(L.ink, who);
        r.g.setAttribute('transform', `translate(${cx} ${cy + 600}) scale(${S})`);
        return { pose, draw: () => r.draw(0.15, [who === 'girl' ? 11.4 : -11.4, -44], who === 'girl' ? 1 : -1) };
      }
      const fig = createSitter(L.ink, who);
      if (who === 'girl' && (pose === 'walk')) pa(fig.prop, '#9fb4a2', 'M4.6 -27 L12.4 -26 L11.6 -8.4 L3.8 -9.4Z', 0.9);
      const standing = pose === 'walk' || pose === 'run';
      return {
        pose,
        draw: (t        , dt        ) => {
          if (standing) {
            const g = pose === 'walk' ? walk : run, pz = g.pose(pose === 'walk' ? 0.12 : 0.3);
            fig.g.setAttribute('transform', `translate(${cx - 20} ${cy + 600 + (pz.hip[1] - 120) * S}) scale(${S})`);
            const hold = who === 'girl' && pose === 'walk';
            fig.draw(t, dt, { pitch: -2, lean: pose === 'run' ? 12 : 2, handN: hold ? [10, -17.5] : pose === 'run' ? [12, -16] : [4, -1.5], handF: hold ? [8, -15.5] : pose === 'run' ? [-2, -12] : [-1, -1.5], legs: rel(pz), smile: 0.3 });
          } else {
            fig.g.setAttribute('transform', `translate(${cx - 30} ${cy + 600 - SEAT * S}) scale(${S})`);
            const sm = pose === 'smile' ? 0.6 : pose === 'laugh' ? 1 : 0;
            fig.draw(t, dt, { pitch: pose === 'laugh' ? -10 : 2, lean: pose === 'laugh' ? -3 : 3, handN: [20, -12], handF: [12, -10], smile: sm, happy: pose === 'laugh' ? 1 : 0, shake: 0 });
          }
        },
      };
    });
    return { draw(t, dt) { for (const c of cells) c.draw(t, dt); } };
  };
}

export const BUILDERS                          = { locker, note, class: classroom, textbook, library, book: bookScene, door, room, tally, twist, laugh, black, street, back,
  sheet_girl: sheet('girl', false), sheet_boy: sheet('boy', false), cut_girl: sheet('girl', true), cut_boy: sheet('boy', true) };
