// A Korean high school in autumn: what the windows look out on (ginkgo trees, apartment
// blocks, the hills), Hangul signs, the Taegukgi, falling ginkgo leaves, banana milk.
import { el, pen, shape, blot, paint, f, pt, PAPER, type Vec } from '../lib/ink.ts';
import { seeded } from '../lib/motion.ts';

export const GINKGO = '#e2b23a', GINKGO_D = '#c9952a', HILL = '#b9c2ad', HILL_FAR = '#d3d8c8', APT = '#ece6d8';
export const HANGUL = '"NanumPen", "Apple SD Gothic Neo", sans-serif';   // signs in the same pen hand as the story
const R = (x: number, y: number, w: number, h: number) => `M${f(x)} ${f(y)} L${f(x + w)} ${f(y)} L${f(x + w)} ${f(y + h)} L${f(x)} ${f(y + h)}Z`;
let uid = 0;

/** a ginkgo leaf (fan) at the origin, ~s across */
export const leafPath = (s: number) => `M0 0 L${f(-s * 0.55)} ${f(-s * 0.8)} Q0 ${f(-s * 1.15)} ${f(s * 0.55)} ${f(-s * 0.8)} Z M0 0 L0 ${f(s * 0.35)}`;

/** Hangul text (signs, labels). Unfiltered so it stays crisp. */
export function hangul(p: Element, s: string, x: number, y: number, px: number, opts: Record<string, string | number> = {}) {
  const t = el('text', { x, y, 'font-family': HANGUL, 'font-size': px * 1.3, 'font-weight': 400, fill: '#1c1c1c', 'text-anchor': 'middle', ...opts }, p);
  t.textContent = s;
  return t;
}

/** a ginkgo tree: trunk, branches, and clumps of yellow foliage */
export function ginkgoTree(p: Element, x: number, base: number, h: number, seed: number, pw: number) {
  const r = seeded(seed);
  const g = el('g', {}, p);
  const trunk = shape(g, pw);
  trunk.setAttribute('d', `M${f(x - h * 0.03)} ${base} Q${f(x - h * 0.02)} ${f(base - h * 0.5)} ${f(x - h * 0.008)} ${f(base - h * 0.95)} L${f(x + h * 0.008)} ${f(base - h * 0.95)} Q${f(x + h * 0.02)} ${f(base - h * 0.5)} ${f(x + h * 0.03)} ${base}Z`);
  const br = pen(g, pw * 0.8);
  const d: string[] = [];
  const clumps: Vec[] = [];
  for (let i = 0; i < 7; i++) {
    const y = base - h * (0.35 + i * 0.09), side = i % 2 ? 1 : -1, len = h * (0.22 - i * 0.02) * r(0.8, 1.15);
    const e: Vec = [x + side * len, y - len * 0.45];
    d.push(`M${f(x)} ${f(y)} Q${f(x + side * len * 0.5)} ${f(y - len * 0.05)} ${pt(e)}`);
    clumps.push(e, [x + side * len * 0.5, y - len * 0.2]);
  }
  clumps.push([x, base - h * 0.98], [x, base - h * 0.8]);
  br.setAttribute('d', d.join(' '));
  for (const c of clumps) {
    const rx = h * r(0.07, 0.11), ry = rx * r(0.6, 0.8);
    // a soft, scalloped clump: quadratic curves through the midpoints of a wobbly ring
    const K = 14, ring: Vec[] = [];
    for (let k = 0; k < K; k++) { const a = (k / K) * Math.PI * 2, w = 1 + 0.12 * Math.sin(k * 2.7 + seed) + (k % 2 ? 0.08 : -0.04); ring.push([c[0] + Math.cos(a) * rx * w, c[1] + Math.sin(a) * ry * w]); }
    const mid = (i: number): Vec => { const a = ring[i % K], b2 = ring[(i + 1) % K]; return [(a[0] + b2[0]) / 2, (a[1] + b2[1]) / 2]; };
    let d2 = `M${pt(mid(K - 1))}`;
    for (let k = 0; k < K; k++) d2 += ` Q${pt(ring[k])} ${pt(mid(k))}`;
    const n = paint(g, r() < 0.3 ? GINKGO_D : GINKGO, pw * 0.7);
    n.setAttribute('d', d2 + 'Z');
  }
  return g;
}

/** apartment tower with a big block number on its side */
export function apartment(p: Element, x: number, base: number, w: number, h: number, num: string, pw: number) {
  const g = el('g', {}, p);
  const b = paint(g, APT, pw); b.setAttribute('d', R(x, base - h, w, h));
  const rows = Math.floor(h / 22), cols = Math.max(2, Math.floor(w / 26));
  const lines = pen(g, pw * 0.45); lines.setAttribute('opacity', '0.55');
  const d: string[] = [];
  for (let i = 1; i < rows; i++) d.push(`M${f(x + 4)} ${f(base - h + i * 22)} L${f(x + w - 4)} ${f(base - h + i * 22)}`);
  for (let j = 1; j < cols; j++) d.push(`M${f(x + (j * w) / cols)} ${f(base - h + 6)} L${f(x + (j * w) / cols)} ${f(base - 4)}`);
  lines.setAttribute('d', d.join(' '));
  if (num) hangul(g, num, x + w / 2, base - h + 30, Math.min(26, w * 0.28), { 'font-weight': 700, opacity: 0.75 });
  return g;
}

/**
 * The view out of a window: sky, the hills, apartment blocks, ginkgo trees and falling
 * leaves, clipped to the glass. Returns a stepper for the leaves.
 */
export function outside(p: Element, defs: SVGDefsElement, x: number, y: number, w: number, h: number, o: { seed: number; gold?: boolean; near?: boolean; pw: number; filter?: string }) {
  const id = `win${uid++}`;
  const cp = el('clipPath', { id }, defs);
  el('rect', { x, y, width: w, height: h }, cp);
  const gr = el('linearGradient', { id: id + 'sky', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el('stop', { offset: 0, 'stop-color': o.gold ? '#f2d9a6' : '#cfe0e6' }, gr);
  el('stop', { offset: 1, 'stop-color': o.gold ? '#fbefd6' : '#f3f1e6' }, gr);
  const g = el('g', { 'clip-path': `url(#${id})` }, p);
  el('rect', { x, y, width: w, height: h, fill: `url(#${id}sky)` }, g);
  const ink = el('g', o.filter ? { filter: o.filter } : {}, g);
  const r = seeded(o.seed);
  const hor = y + h * (o.near ? 0.9 : 0.78);
  // far hills, nearer hills (the ridge lines of the mountains around the city)
  const ridge = (top: number, amp: number, col: string, k: number) => {
    const pts: string[] = [];
    for (let i = 0; i <= 12; i++) { const xx = x - 20 + (i / 12) * (w + 40); pts.push(`${f(xx)} ${f(top + amp * (0.5 + 0.5 * Math.sin(i * 1.3 + k) * Math.cos(i * 0.7 + k * 2)))}`); }
    const n = paint(ink, col, o.pw * 0.6); n.setAttribute('d', `M${f(x - 20)} ${f(hor + 40)} L${pts.join(' L')} L${f(x + w + 20)} ${f(hor + 40)}Z`);
  };
  ridge(y + h * 0.18, h * 0.16, HILL_FAR, o.seed);
  ridge(y + h * 0.36, h * 0.12, HILL, o.seed + 2);
  // apartment blocks
  let ax = x - 10 + r(0, 30);
  const nums = ['101동', '102동', '103동', '104동', '105동', '106동'];
  let ni = Math.floor(r(0, 3));
  while (ax < x + w) {
    const aw = r(70, 110), ah = h * r(0.38, 0.55);
    apartment(ink, ax, hor, aw, ah, aw > 85 ? nums[ni++ % nums.length] : '', o.pw * 0.6);
    ax += aw + r(16, 50);
  }
  const ground = paint(ink, '#d9d2bf', o.pw * 0.6); ground.setAttribute('d', R(x - 10, hor, w + 20, h));
  // ginkgo trees in front
  const nT = Math.max(1, Math.round(w / 260));
  for (let i = 0; i < nT; i++) ginkgoTree(ink, x + (i + 0.5) * (w / nT) + r(-30, 30), y + h + (o.near ? h * 0.25 : 10), (o.near ? 1.0 : 0.75) * h * r(0.85, 1.05), o.seed * 7 + i, o.pw);
  // fallen leaves on the ground
  const fl = paint(ink, GINKGO, 0); fl.setAttribute('d', Array.from({ length: 26 }, () => `M${f(r(x, x + w))} ${f(r(hor + 6, y + h))} m-5 0 a5 2.5 0 1 0 10 0 a5 2.5 0 1 0 -10 0`).join(' '));
  // falling leaves: each a pure function of t
  const leaves = Array.from({ length: Math.round(w / 40) }, () => ({ x0: r(x, x + w), ph: r(0, 1), per: r(5, 9), sw: r(12, 30), sz: r(9, 15), sp: r(0, 6), n: paint(g, GINKGO, o.pw * 0.35) }));
  return (t: number) => {
    for (const L of leaves) {
      const u = ((t / L.per + L.ph) % 1 + 1) % 1;
      const yy = y - 20 + u * (h + 40), xx = L.x0 + Math.sin(t * 1.4 + L.sp) * L.sw + u * 30;
      L.n.setAttribute('d', leafPath(L.sz));
      L.n.setAttribute('transform', `translate(${f(xx)} ${f(yy)}) rotate(${f(Math.sin(t * 2.1 + L.sp) * 70)}) scale(${f(Math.cos(t * 1.7 + L.sp))} 1)`);
    }
  };
}

/** window frame drawn over an outside view: sash, mullions, sill */
export function windowFrame(p: Element, x: number, y: number, w: number, h: number, pw: number, cols = 2, rows = 1) {
  const fr = pen(p, pw);
  const d = [R(x, y, w, h)];
  for (let i = 1; i < cols; i++) d.push(`M${f(x + (i * w) / cols)} ${y} L${f(x + (i * w) / cols)} ${y + h}`);
  for (let j = 1; j < rows; j++) d.push(`M${x} ${f(y + (j * h) / rows)} L${x + w} ${f(y + (j * h) / rows)}`);
  d.push(`M${x - 14} ${y + h} L${x + w + 14} ${y + h} M${x - 14} ${y + h + 14} L${x + w + 14} ${y + h + 14}`);
  fr.setAttribute('d', d.join(' '));
}

/** the Taegukgi, framed, as it hangs above a Korean classroom board */
export function taegukgi(p: Element, cx: number, cy: number, w: number, pw: number) {
  const h = w * 2 / 3, g = el('g', {}, p);
  const fr = shape(g, pw); fr.setAttribute('d', R(cx - w / 2 - 8, cy - h / 2 - 8, w + 16, h + 16));
  const fl = shape(g, pw * 0.6); fl.setAttribute('d', R(cx - w / 2, cy - h / 2, w, h));
  const r = h / 4;
  const tg = el('g', {}, g);
  const red = paint(tg, '#b83a32', 0), blue = paint(tg, '#2f4f8a', 0);
  red.setAttribute('d', `M${f(cx - r)} ${cy} A${f(r)} ${f(r)} 0 0 1 ${f(cx + r)} ${cy} A${f(r / 2)} ${f(r / 2)} 0 0 1 ${cx} ${cy} A${f(r / 2)} ${f(r / 2)} 0 0 0 ${f(cx - r)} ${cy}Z`);
  blue.setAttribute('d', `M${f(cx - r)} ${cy} A${f(r)} ${f(r)} 0 0 0 ${f(cx + r)} ${cy} A${f(r / 2)} ${f(r / 2)} 0 0 0 ${cx} ${cy} A${f(r / 2)} ${f(r / 2)} 0 0 1 ${f(cx - r)} ${cy}Z`);
  tg.setAttribute('transform', `rotate(33.7 ${cx} ${cy})`);
  // trigrams at the four corners (geon, gon, gam, ri), drawn as bars
  const tri = el('g', {}, p);
  const bars = (x: number, y: number, rotDeg: number, broken: boolean[]) => {
    const b = blot(tri); const bw = w * 0.1, bh = w * 0.016, gap = w * 0.012;
    b.setAttribute('d', broken.map((br, i) => { const yy = -((bh + gap) * 1.5) + i * (bh + gap); return br ? `${R(-bw / 2, yy, bw * 0.44, bh)} ${R(bw * 0.06, yy, bw * 0.44, bh)}` : R(-bw / 2, yy, bw, bh); }).join(' '));
    b.setAttribute('transform', `translate(${f(x)} ${f(y)}) rotate(${rotDeg})`);
  };
  const dx = w * 0.34, dy = h * 0.31;
  bars(cx - dx, cy - dy, -56.3, [false, false, false]);
  bars(cx + dx, cy + dy, -56.3, [true, true, true]);
  bars(cx + dx, cy - dy, 56.3, [true, false, true]);
  bars(cx - dx, cy + dy, 56.3, [false, true, false]);
}

/** a banana milk carton: the squat bottle every Korean kid knows */
export function bananaMilk(p: Element, x: number, base: number, s: number, pw: number) {
  const g = el('g', {}, p);
  const body = paint(g, '#f4d66a', pw);
  body.setAttribute('d', `M${f(x - 16 * s)} ${base} Q${f(x - 22 * s)} ${f(base - 24 * s)} ${f(x - 14 * s)} ${f(base - 40 * s)} L${f(x - 8 * s)} ${f(base - 50 * s)} L${f(x + 8 * s)} ${f(base - 50 * s)} L${f(x + 14 * s)} ${f(base - 40 * s)} Q${f(x + 22 * s)} ${f(base - 24 * s)} ${f(x + 16 * s)} ${base}Z`);
  const cap = shape(g, pw * 0.8); cap.setAttribute('d', R(x - 9 * s, base - 56 * s, 18 * s, 7 * s));
  const lab = pen(g, pw * 0.6); lab.setAttribute('d', `M${f(x - 15 * s)} ${f(base - 22 * s)} L${f(x + 15 * s)} ${f(base - 22 * s)} M${f(x - 16 * s)} ${f(base - 12 * s)} L${f(x + 16 * s)} ${f(base - 12 * s)}`);
  return g;
}

/** janggu, the hourglass drum, on its side */
export function janggu(p: Element, cx: number, cy: number, s: number, pw: number) {
  const g = el('g', {}, p);
  const body = paint(g, '#a5492f', pw);
  body.setAttribute('d', `M${f(cx - 60 * s)} ${f(cy - 34 * s)} Q${cx} ${f(cy - 4 * s)} ${f(cx + 60 * s)} ${f(cy - 34 * s)} L${f(cx + 60 * s)} ${f(cy + 34 * s)} Q${cx} ${f(cy + 4 * s)} ${f(cx - 60 * s)} ${f(cy + 34 * s)}Z`);
  for (const sx of [-1, 1]) { const h = shape(g, pw); h.setAttribute('d', `M${f(cx + sx * 60 * s)} ${f(cy - 40 * s)} Q${f(cx + sx * 72 * s)} ${cy} ${f(cx + sx * 60 * s)} ${f(cy + 40 * s)} Q${f(cx + sx * 52 * s)} ${cy} ${f(cx + sx * 60 * s)} ${f(cy - 40 * s)}Z`); }
  const cords = pen(g, pw * 0.5);
  cords.setAttribute('d', Array.from({ length: 7 }, (_, i) => `M${f(cx - 60 * s)} ${f(cy - 34 * s + i * 11 * s)} L${f(cx + 60 * s)} ${f(cy + 34 * s - i * 11 * s)}`).join(' '));
  cords.setAttribute('opacity', '0.6');
  void PAPER;
  return g;
}
