// The park, drawn once: sky, far hills and pagoda, pond with a red arched bridge,
// the cherry tree the kid leans on, a straw mat, a stone lantern, raked gravel.
// Only a few parts live: clouds, water strokes, the lantern light, the canopy sway.
import { el, pen, shape, blot, paint, f, pt, PAPER, type Vec } from '../lib/ink.ts';
import { seeded } from '../lib/motion.ts';

export const W = 540, H = 960;
export const GROUND = 806;   // mat surface, where kid and dog sit
export const SP = 2.2;       // near pen (matches the figure pen × scale)
export const MP = 1.45;       // mid-distance pen
export const FP = 1.05;       // far pen
export const RED = '#b3412d', PINK = '#f6e1e5', STRAW = '#e6d7b2', STONE = '#e9e4d8';

const r = seeded(23);
const P = (g: Element, d: string, w = SP) => { const n = pen(g, w); n.setAttribute('d', d); return n; };
const S = (g: Element, d: string, w = SP) => { const n = shape(g, w); n.setAttribute('d', d); return n; };
const g = (parent: Element, attrs: Record<string, string | number> = {}) => el('g', attrs, parent);
export const oval = (cx: number, cy: number, rx: number, ry: number) => `M${f(cx - rx)} ${f(cy)} a${f(rx)} ${f(ry)} 0 1 0 ${f(2 * rx)} 0 a${f(rx)} ${f(ry)} 0 1 0 ${f(-2 * rx)} 0Z`;

/** Scalloped blossom cluster outline. */
function cluster(cx: number, cy: number, rad: number, lobes = 7, seed = 0): string {
  const pts: Vec[] = [];
  for (let i = 0; i <= 72; i++) {
    const a = (i / 72) * Math.PI * 2;
    const rr = rad + rad * 0.09 * Math.abs(Math.sin(a * lobes + seed)) - rad * 0.04 * Math.sin(a * 3 + seed);
    pts.push([cx + rr * Math.cos(a), cy + rr * 0.74 * Math.sin(a)]);
  }
  return 'M' + pts.map(pt).join('L') + 'Z';
}

export function buildPark(layers: { sky: SVGGElement; far: SVGGElement; mid: SVGGElement; tree: SVGGElement; near: SVGGElement; front: SVGGElement; glow: SVGGElement }, defs: SVGDefsElement) {
  const { sky, far, mid, tree, near, front, glow } = layers;

  // ---------- sky gradient + sun
  const grad = el('linearGradient', { id: 'sky', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  const s0 = el('stop', { offset: 0 }, grad), s1 = el('stop', { offset: 1 }, grad);
  el('rect', { x: -40, y: -40, width: W + 80, height: 660, fill: 'url(#sky)' }, sky);
  const sunGrad = el('radialGradient', { id: 'sun' }, defs);
  el('stop', { offset: 0, 'stop-color': '#ffd9a0', 'stop-opacity': 0.9 }, sunGrad);
  el('stop', { offset: 1, 'stop-color': '#ffb070', 'stop-opacity': 0 }, sunGrad);
  const sunHalo = el('circle', { cx: 405, cy: 548, r: 120, fill: 'url(#sun)', opacity: 0 }, sky);
  const sun = el('circle', { cx: 405, cy: 548, r: 19, fill: '#fbe3bd', stroke: 'currentColor', 'stroke-width': FP, opacity: 0.55 }, sky);

  // ---------- clouds (drift)
  const clouds = [[300, 395, 1], [470, 455, 0.8]].map(([x, y, s]) => {
    const cg = g(sky);
    S(cg, `M${-40 * s} 0 Q${-38 * s} ${-14 * s} ${-22 * s} ${-13 * s} Q${-14 * s} ${-28 * s} ${4 * s} ${-24 * s} Q${18 * s} ${-34 * s} ${30 * s} ${-18 * s} Q${46 * s} ${-18 * s} ${44 * s} 0Z`, FP).setAttribute('opacity', '0.75');
    P(cg, `M${-18 * s} ${-6 * s} q8 ${-5 * s} 16 0 M${10 * s} ${-12 * s} q7 ${-4 * s} 13 1`, FP * 0.7).setAttribute('opacity', '0.5');
    return { cg, x, y, v: 2.2 * s };
  });

  // ---------- far: hills, pagoda, trees on the far bank (diluted ink)
  const farG = g(far, { opacity: 0.45 });
  S(farG, 'M-10 600 Q40 560 110 572 Q170 548 230 566 Q300 540 360 560 Q420 536 480 556 Q520 548 560 560 L560 612 L-10 612Z', FP);
  // five-storey pagoda
  const pg = g(far, { opacity: 0.6 });
  const px = 452, base = 598;
  S(pg, `M${px - 12} ${base} L${px + 12} ${base} L${px + 12} ${base - 14} L${px - 12} ${base - 14}Z`, FP);
  for (let i = 0; i < 5; i++) {
    const y = base - 14 - i * 22, w = 30 - i * 3.2, bw = 11 - i * 1.3;
    S(pg, `M${px - w} ${y + 2} Q${px - w * 0.5} ${y - 3} ${px - bw} ${y - 5} L${px + bw} ${y - 5} Q${px + w * 0.5} ${y - 3} ${px + w} ${y + 2} Q${px} ${y - 1} ${px - w} ${y + 2}Z`, FP);
    if (i < 4) S(pg, `M${px - bw + 1} ${y - 5} L${px + bw - 1} ${y - 5} L${px + bw - 1.5} ${y - 22} L${px - bw + 1.5} ${y - 22}Z`, FP * 0.9);
  }
  P(pg, `M${px} ${base - 105} L${px} ${base - 150} M${px - 3} ${base - 112} l6 0 M${px - 3} ${base - 120} l6 0 M${px - 3} ${base - 128} l6 0 M${px - 2.5} ${base - 136} l5 0`, FP);
  // round trees on the far bank
  const ft = g(far, { opacity: 0.7 });
  [[250, 604, 22], [292, 600, 26], [520, 606, 24], [356, 606, 16], [-2, 604, 26]].forEach(([x, y, rr]) => S(ft, cluster(x, y - rr * 0.5, rr, 5, x), FP));

  // ---------- mid: pond, bridge, near bank, grass
  const ground = g(mid);
  el('rect', { x: -40, y: 612, width: W + 80, height: 400, fill: PAPER }, ground);
  P(ground, 'M-10 613 Q120 609 260 612 Q400 615 560 611', MP);
  // water strokes (they drift)
  const waterG = g(mid);
  const water = Array.from({ length: 14 }, (_, i) => ({ n: pen(waterG, MP * 0.55), x: r(-20, 540), y: 624 + (i % 7) * 10 + r(-2, 2), len: r(14, 34), v: r(2, 5), ph: r(0, 6) }));
  // taiko bridge
  const br = g(mid);
  const bx0 = 280, bx1 = 476, by = 646, top = 590;
  const arch = (k: number, off = 0) => `M${bx0 - off} ${by + k} Q${(bx0 + bx1) / 2} ${top * 2 - by + k + 22} ${bx1 + off} ${by + k}`;
  const deck = paint(br, RED, MP);
  deck.setAttribute('d', `${arch(0, 4)} L${bx1 + 4} ${by + 7} Q${(bx0 + bx1) / 2} ${top * 2 - by + 7 + 22} ${bx0 - 4} ${by + 7}Z`);
  P(br, arch(-18, -2), MP);   // handrail
  const qx = (u: number) => bx0 + (bx1 - bx0) * u;
  const qy = (u: number, k: number) => { const c = top * 2 - by + 22 + k, a = 1 - u; return a * a * (by + k) + 2 * a * u * c + u * u * (by + k); };
  const posts: string[] = [];
  for (let i = 0; i <= 8; i++) { const u = i / 8; posts.push(`M${f(qx(u))} ${f(qy(u, 0))} L${f(qx(u))} ${f(qy(u, -19))}`); }
  P(br, posts.join(' '), MP * 0.8);
  [0, 1].forEach((u) => { const x = qx(u), y = qy(u, -19); paint(br, '#c9a24a', MP * 0.7).setAttribute('d', `M${x - 3} ${y} Q${x - 3} ${y - 5} ${x} ${y - 8} Q${x + 3} ${y - 5} ${x + 3} ${y}Z`); });
  P(br, `M${bx0 + 18} ${by + 6} L${bx0 + 18} ${by + 30} M${bx1 - 18} ${by + 6} L${bx1 - 18} ${by + 30}`, MP);
  // reflection
  const refl = P(br, `M${bx0 + 20} ${by + 30} Q${(bx0 + bx1) / 2} ${by + 74} ${bx1 - 20} ${by + 30}`, MP * 0.6);
  refl.setAttribute('stroke-dasharray', '6 7'); refl.setAttribute('opacity', '0.45');
  // near bank with rocks
  S(ground, 'M-10 700 Q90 694 180 699 Q300 705 400 698 Q480 694 560 700 L560 1000 L-10 1000Z', MP);
  [[218, 699, 16, 7], [246, 702, 9, 5], [396, 697, 14, 6], [500, 699, 19, 8]].forEach(([x, y, rx, ry]) => S(ground, `M${x - rx} ${y + 1} Q${x - rx * 0.8} ${y - ry} ${x} ${y - ry} Q${x + rx * 0.9} ${y - ry * 0.9} ${x + rx} ${y + 1}Z`, MP));
  // grass tufts
  const tufts: string[] = [];
  for (let i = 0; i < 26; i++) { const x = r(20, 530), y = r(718, 790); tufts.push(`M${f(x)} ${f(y)} q-1 -5 -3 -7 M${f(x + 2)} ${f(y)} q0 -6 1 -9 M${f(x + 4)} ${f(y)} q2 -4 4 -6`); }
  P(ground, tufts.join(' '), MP * 0.6).setAttribute('opacity', '0.7');

  // ---------- cherry tree: trunk at the left, canopy across the top
  const trunk = g(tree);
  S(trunk, 'M78 830 Q86 760 80 690 Q74 610 50 540 Q30 470 -20 420 L-20 300 Q30 360 72 420 Q100 380 150 330 Q200 290 268 262 L282 280 Q216 312 170 360 Q120 420 116 520 Q118 620 126 700 Q132 770 138 830Z', SP);
  P(trunk, 'M418 362 l14 10 M462 330 l10 12 M372 210 l6 -12 M330 392 l8 12 M116 520 Q150 470 230 430 Q300 400 360 330 M150 470 Q168 440 160 400 M300 400 Q350 400 420 360 Q460 340 500 300 M72 420 Q60 360 70 300 Q76 260 60 210 M268 262 Q320 236 380 200 Q420 180 470 186 M200 290 Q190 240 210 190 Q220 160 200 120', SP * 0.8);
  // lenticels: the short horizontal bark marks a cherry has
  const len: string[] = [];
  for (let i = 0; i < 22; i++) { const y = r(470, 815), x = 90 + (y - 470) * 0.03 + r(0, 26); len.push(`M${f(x)} ${f(y)} l${f(r(5, 9))} ${f(r(-0.6, 0.6))}`); }
  P(trunk, len.join(' '), SP * 0.4);
  P(trunk, 'M84 760 Q96 700 92 640 M112 600 Q108 560 112 520', SP * 0.4);
  // roots into the grass
  P(trunk, 'M78 830 Q60 828 46 836 M138 830 Q160 826 176 834', SP * 0.8);

  const canopy = g(tree);
  const blooms: Vec[] = [];
  const C: Array<[number, number, number]> = [[-10, 300, 70], [40, 210, 74], [130, 150, 82], [240, 118, 78], [345, 150, 74], [440, 200, 64], [520, 260, 56], [80, 330, 48], [190, 260, 58], [300, 250, 54], [400, 300, 50], [480, 350, 40], [-20, 140, 70], [150, 50, 70], [290, 30, 72], [430, 70, 70], [540, 140, 60], [20, 40, 60]];
  C.forEach(([x, y, rr], i) => { const n = paint(canopy, PINK, SP * 0.55); n.setAttribute('d', cluster(x, y, rr, 6 + (i % 3), i)); });
  const fl: string[] = [];
  for (let i = 0; i < 230; i++) {
    const [cx, cy, rr] = C[i % C.length];
    const a = r(0, 6.28), d = Math.sqrt(r(0, 1));
    const x = cx + Math.cos(a) * rr * d * 0.9, y = cy + Math.sin(a) * rr * 0.66 * d;
    blooms.push([x, y]);
    const s = r(1.8, 2.8);
    fl.push(`M${f(x)} ${f(y - s)} l${f(s * 0.95)} ${f(s * 0.7)} l${f(-s * 0.4)} ${f(s * 1.1)} l${f(-s * 1.1)} 0 l${f(-s * 0.4)} ${f(-s * 1.1)}Z`);
  }
  P(canopy, fl.join(' '), SP * 0.32);
  // a few dark calyx dots
  const dots: string[] = [];
  for (let i = 0; i < 60; i++) { const [x, y] = blooms[(i * 7) % blooms.length]; dots.push(oval(x + 2, y + 3, 0.9, 0.9)); }
  blot(canopy).setAttribute('d', dots.join(' '));

  // ---------- straw mat (goza) under the kid and dog
  const mat = g(near);
  const matD = `M60 ${GROUND - 9} L410 ${GROUND - 9} L420 ${GROUND + 11} L52 ${GROUND + 11}Z`;
  paint(mat, STRAW, SP * 0.8).setAttribute('d', matD);
  const weave: string[] = [];
  for (let x = 66; x < 412; x += 6.5) weave.push(`M${f(x)} ${GROUND - 8} L${f(x - 0.6)} ${GROUND + 10}`);
  P(mat, weave.join(' '), SP * 0.22).setAttribute('opacity', '0.55');
  P(mat, `M56 ${GROUND + 5} L417 ${GROUND + 5}`, SP * 0.5);
  paint(mat, '#4f6a8a', 0).setAttribute('d', `M54 ${GROUND + 6.6} L418 ${GROUND + 6.6} L419 ${GROUND + 9.4} L53 ${GROUND + 9.4}Z`);

  // ---------- randoseru (school satchel) set down on the mat
  const bag = g(near);
  paint(bag, RED, SP * 0.9).setAttribute('d', `M338 ${GROUND - 9} L338 ${GROUND - 44} Q338 ${GROUND - 52} 347 ${GROUND - 52} L376 ${GROUND - 52} Q386 ${GROUND - 52} 386 ${GROUND - 42} L386 ${GROUND - 9}Z`);
  P(bag, `M338 ${GROUND - 40} Q362 ${GROUND - 34} 386 ${GROUND - 40} M352 ${GROUND - 52} Q352 ${GROUND - 62} 362 ${GROUND - 62} Q372 ${GROUND - 62} 372 ${GROUND - 52}`, SP * 0.7);
  paint(bag, '#c9a24a', SP * 0.5).setAttribute('d', `M359 ${GROUND - 37} L365 ${GROUND - 37} L365 ${GROUND - 31} L359 ${GROUND - 31}Z`);
  P(bag, `M342 ${GROUND - 46} L342 ${GROUND - 12} M382 ${GROUND - 46} L382 ${GROUND - 12}`, SP * 0.3);

  // ---------- stone lantern (kasuga-dōrō) on the grass at the right
  const lant = g(near);
  const lx = 474, lb = 792;
  const st = (d: string) => paint(lant, STONE, MP * 1.2).setAttribute('d', d);
  st(`M${lx - 22} ${lb} L${lx + 22} ${lb} L${lx + 17} ${lb - 10} L${lx - 17} ${lb - 10}Z`);
  st(`M${lx - 6} ${lb - 10} L${lx + 6} ${lb - 10} L${lx + 5} ${lb - 62} L${lx - 5} ${lb - 62}Z`);
  st(`M${lx - 19} ${lb - 62} L${lx + 19} ${lb - 62} L${lx + 15} ${lb - 72} L${lx - 15} ${lb - 72}Z`);
  st(`M${lx - 13} ${lb - 72} L${lx + 13} ${lb - 72} L${lx + 13} ${lb - 98} L${lx - 13} ${lb - 98}Z`);
  const win = el('path', { d: `M${lx - 6} ${lb - 77} L${lx + 6} ${lb - 77} L${lx + 6} ${lb - 93} L${lx - 6} ${lb - 93}Z`, fill: PAPER, stroke: 'currentColor', 'stroke-width': MP * 0.8 }, lant);
  st(`M${lx - 30} ${lb - 96} Q${lx - 22} ${lb - 104} ${lx - 10} ${lb - 114} L${lx + 10} ${lb - 114} Q${lx + 22} ${lb - 104} ${lx + 30} ${lb - 96} Q${lx + 33} ${lb - 100} ${lx + 32} ${lb - 104} Q${lx} ${lb - 108} ${lx - 32} ${lb - 104} Q${lx - 33} ${lb - 100} ${lx - 30} ${lb - 96}Z`);
  st(`M${lx - 5} ${lb - 114} Q${lx - 7} ${lb - 122} ${lx} ${lb - 128} Q${lx + 7} ${lb - 122} ${lx + 5} ${lb - 114}Z`);
  P(lant, `M${lx - 8} ${lb - 30} l16 0 M${lx - 2} ${lb - 52} l4 0`, MP * 0.5);
  // moss specks
  P(lant, `M${lx - 14} ${lb - 4} l3 0 M${lx + 8} ${lb - 6} l4 0 M${lx - 20} ${lb - 100} l3 -1`, MP * 0.6).setAttribute('opacity', '0.6');
  const warmGrad = el('radialGradient', { id: 'warm' }, defs);
  el('stop', { offset: 0, 'stop-color': '#ffcf7e', 'stop-opacity': 0.85 }, warmGrad);
  el('stop', { offset: 1, 'stop-color': '#ffb050', 'stop-opacity': 0 }, warmGrad);
  const lampGlow = el('circle', { cx: lx, cy: lb - 85, r: 46, fill: 'url(#warm)', opacity: 0 }, glow);

  // ---------- raked gravel in front (karesansui lines) with two stepping stones
  const grav = g(front);
  el('rect', { x: -40, y: GROUND + 11, width: W + 80, height: 200, fill: PAPER }, grav);
  P(grav, `M-10 ${GROUND + 12} L560 ${GROUND + 12}`, SP * 0.6);
  const stones: Array<[number, number, number, number]> = [[118, 900, 34, 11], [408, 930, 30, 10]];
  const rake: string[] = [];
  for (let k = 0; k < 8; k++) {
    const y0 = 838 + k * 15;
    let d = '', drawing = false;
    for (let x = -10; x <= 560; x += 6) {
      const y = y0 + Math.sin(x * 0.035 + k * 0.7) * 1.6;
      const inside = stones.some(([sx, sy, rx, ry]) => ((x - sx) / (rx + 12)) ** 2 + ((y - sy) / (ry + 9)) ** 2 < 1);
      if (inside) { drawing = false; continue; }
      d += `${drawing ? 'L' : 'M'}${f(x)} ${f(y)}`; drawing = true;
    }
    rake.push(d);
  }
  stones.forEach(([sx, sy, rx, ry]) => { for (const k of [12, 21]) rake.push(oval(sx, sy, rx + k * 0.9, ry + k * 0.55)); });
  P(grav, rake.join(' '), SP * 0.32).setAttribute('opacity', '0.75');
  stones.forEach(([sx, sy, rx, ry]) => { paint(grav, STONE, SP * 0.8).setAttribute('d', `M${sx - rx} ${sy + 2} Q${sx - rx} ${sy - ry} ${sx} ${sy - ry} Q${sx + rx} ${sy - ry * 1.1} ${sx + rx} ${sy + 1} Q${sx + rx * 0.6} ${sy + ry * 0.7} ${sx} ${sy + ry * 0.6} Q${sx - rx * 0.7} ${sy + ry * 0.7} ${sx - rx} ${sy + 2}Z`); });

  return {
    blooms, canopy, sun, sunHalo,
    setSky(top: string, bottom: string) { s0.setAttribute('stop-color', top); s1.setAttribute('stop-color', bottom); },
    draw(t: number, dt: number, wind: number, sunset: number, lampOn: number) {
      clouds.forEach((c) => { c.x += c.v * dt * (1 + wind * 0.4); if (c.x > W + 60) c.x = -60; c.cg.setAttribute('transform', `translate(${f(c.x)} ${f(c.y)})`); });
      water.forEach((w) => {
        w.x += w.v * dt; if (w.x > W + 20) w.x = -40;
        const sh = Math.sin(t * 0.8 + w.ph);
        w.n.setAttribute('d', `M${f(w.x)} ${f(w.y)} q${f(w.len / 2)} ${f(-1.2 - sh * 0.6)} ${f(w.len)} 0`);
        w.n.setAttribute('opacity', f(0.35 + 0.3 * (0.5 + 0.5 * sh)));
      });
      canopy.setAttribute('transform', `translate(${f(wind * 1.6 + Math.sin(t * 0.7) * 0.8)} ${f(Math.sin(t * 0.53) * 0.5)})`);
      sun.setAttribute('cy', f(548 + sunset * 26)); sunHalo.setAttribute('cy', f(548 + sunset * 26));
      sunHalo.setAttribute('opacity', f(0.25 + sunset * 0.75));
      win.setAttribute('fill', lampOn > 0.01 ? `rgb(255,${Math.round(250 - 40 * lampOn)},${Math.round(240 - 110 * lampOn)})` : PAPER);
      win.classList.toggle('pp', lampOn <= 0.01);
      lampGlow.setAttribute('opacity', f(lampOn * (0.85 + 0.15 * Math.sin(t * 9.3) * Math.sin(t * 5.1))));
    },
  };
}
