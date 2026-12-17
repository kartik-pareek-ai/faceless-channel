// Hana (하나), 17: a port of her approved sheet (assets/characters/hana/sheet.html).
// Same build and face as the Day 88 kids: ~95 units tall, big head (rx 7, ry 8), dot eyes, pink blush,
// flat fills, dark clean outline. The shapes are the sheet's; the options only animate them
// (arm blend, rising onto her toes, a lifted phone, walking legs, eyes revealed, hair sway).
// Everything returns SVG markup in figure space: feet at y = 0, facing +x, origin on her centre line.
import { elbow } from './figure.ts';
import type { Vec } from '../lib/ink.ts';

export const C = {
  line: '#2a2321', skin: '#ffd9c2', blush: '#f4a39b', hair: '#2c2a30', hairHi: '#6f7680',
  hood: '#f8c8d4', hoodSh: '#e9a9ba', sock: '#fbfaf7', skirt: '#2a2d33', pleat: '#4a4e56', tights: '#3b3f47',
  shoe: '#f4f2ee', teal: '#ffd27a', red: '#d9654a', wire: '#f4f2ee', paper: '#fbf8f1', ghost: '#d9b896',
} as const;
const LW = 0.6;
const f2 = (n: number): string => (Math.round(n * 100) / 100).toString();

export const P = (d: string, fill = 'none', w = LW, x = ''): string =>
  `<path d="${d}" fill="${fill}" stroke="${w ? C.line : 'none'}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${x}/>`;
export const E = (cx: number, cy: number, rx: number, ry: number, fill: string, w = LW, x = ''): string =>
  `<ellipse cx="${f2(cx)}" cy="${f2(cy)}" rx="${f2(rx)}" ry="${f2(ry)}" fill="${fill}" stroke="${w ? C.line : 'none'}" stroke-width="${w}" ${x}/>`;
export const limb = (pts: readonly Vec[], w: number, fill: string): string => {
  const d = 'M' + pts.map((p) => `${f2(p[0])} ${f2(p[1])}`).join(' L');
  return `<path d="${d}" fill="none" stroke="${C.line}" stroke-width="${w + LW * 2}" stroke-linecap="round" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="${fill}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
};
export const plane = (x: number, y: number, s = 1, r = 0): string =>
  `<g transform="translate(${f2(x)} ${f2(y)}) rotate(${f2(r)}) scale(${s})">${P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', C.red, 0.45)}${P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`;
const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;
const lerp2 = (a: Vec, b: Vec, t: number): Vec => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)];

/** bare legs with a feminine taper: fuller thigh, soft knee, a calf curve, slim ankle, and a short white ankle sock */
export function leg(pts: readonly [Vec, Vec, Vec], back = 0): string {
  const [h, k, a] = pts, N = 28;
  const at = (t: number): Vec => (t <= 0.5 ? [lerp(h[0], k[0], t * 2), lerp(h[1], k[1], t * 2)] : [lerp(k[0], a[0], t * 2 - 1), lerp(k[1], a[1], t * 2 - 1)]);
  const W = (t: number): number => (t < 0.5 ? lerp(7.6, 3.9, Math.pow(t / 0.5, 1.3))
    : ((u: number) => (u < 0.3 ? lerp(3.9, 4.4, Math.sin((u / 0.3) * Math.PI / 2)) : lerp(4.3, 2.2, Math.pow((u - 0.3) / 0.7, 0.8))))((t - 0.5) / 0.5));
  const calf = (t: number): number => (t < 0.5 ? 0.3 * Math.sin((t / 0.5) * Math.PI) : Math.max(0, Math.sin(((t - 0.5) / 0.5) * Math.PI * 1.15)) * 1.1);
  const L: Vec[] = [], R: Vec[] = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N, p = at(t), q0 = at(Math.max(0, t - 0.07)), q1 = at(Math.min(1, t + 0.07));
    let dx = q1[0] - q0[0], dy = q1[1] - q0[1];
    const d = Math.hypot(dx, dy) || 1; dx /= d; dy /= d;
    const w = W(t) / 2, wl = w + back * calf(t);
    L.push([p[0] - dy * wl, p[1] + dx * wl]); R.push([p[0] + dy * w, p[1] - dx * w]);
  }
  const pts2 = [...L, ...R.reverse()].map((q) => q[0].toFixed(2) + ' ' + q[1].toFixed(2));
  let out = P('M' + pts2.join(' L') + 'Z', C.skin, LW * 0.9);
  const s0 = at(0.9), s1 = at(1);
  let dx = s1[0] - s0[0], dy = s1[1] - s0[1];
  const d = Math.hypot(dx, dy) || 1; dx /= d; dy /= d;
  const c = [s1[0] - dx * 1.2, s1[1] - dy * 1.2], w = 1.45;
  out += P(`M${c[0] - dy * w - dx * 1.2} ${c[1] + dx * w - dy * 1.2} L${c[0] + dy * w - dx * 1.2} ${c[1] - dx * w - dy * 1.2} L${c[0] + dy * w + dx * 1.4} ${c[1] - dx * w + dy * 1.4} L${c[0] - dy * w + dx * 1.4} ${c[1] + dx * w + dy * 1.4}Z`, C.sock, LW * 0.7);
  return out;
}

// ---------------------------------------------------------------- head, front view (centre 0,-86)
export type Eyes = 'hidden' | 'open' | 'glint' | 'closed';
export type Mouth = 'small' | 'smile' | 'press' | 'soft';
export interface HeadOpts {
  bangs?: 'down' | 'swept'; eyes?: Eyes; mouth?: Mouth; blush?: number; sweat?: boolean; look?: number;
  /** 0..1: she bites her lower lip (a small white tooth over a pressed mouth) */
  bite?: number;
  /** hair ends swing sideways by this many units (hair sway) */
  sway?: number;
}
export function headFront(o: HeadOpts = {}): string {
  const { bangs = 'down', eyes = 'hidden', mouth = 'small', blush = 1, sweat = false, look = 0, bite = 0, sway = 0 } = o;
  let s = '';
  // back hair (the sheet's shape; its two lower tips can sway)
  s += P(`M-9 -86 Q-9.6 -96.6 0 -96.4 Q9.6 -96.6 9 -86 L${f2(8.4 + sway)} -78.6 Q${f2(7.4 + sway)} -77.2 ${f2(6.2 + sway)} -77.8 L6 -80 L-6 -80 L${f2(-6.2 + sway)} -77.6 Q${f2(-7.8 + sway)} -76.8 ${f2(-8.8 + sway)} -78.2Z`, C.hair);
  s += E(0, -86, 7, 8, C.skin);
  s += E(7.1, -84.2, 1.1, 1.7, C.skin, LW * 0.8);                                   // ear, hair tucked behind it
  s += `<circle cx="7.4" cy="-81.4" r="1.15" fill="none" stroke="#c4c8cf" stroke-width="0.5"/>`; // hoop
  s += E(6.6, -84.6, 0.75, 0.75, C.wire, LW * 0.6);                                  // earbud
  s += E(-3.7, -81.8, 1.6 * blush, 0.85 * blush, C.blush, 0, 'opacity="0.85"');
  s += E(3.7, -81.8, 1.6 * blush, 0.85 * blush, C.blush, 0, 'opacity="0.85"');
  const ey = -85.6 + look;
  if (eyes === 'open' || eyes === 'glint') {
    s += E(-3, ey, 0.75, 1.1, C.line, 0) + E(3, ey, 0.75, 1.1, C.line, 0);
    if (eyes === 'glint') s += E(-2.7, ey - 0.4, 0.3, 0.3, C.teal, 0) + E(3.3, ey - 0.4, 0.3, 0.3, C.teal, 0);
  } else if (eyes === 'closed') {
    s += P(`M-4.1 ${ey} q1.1 0.9 2.2 0 M1.9 ${ey} q1.1 0.9 2.2 0`, 'none', LW * 0.8);
  }
  s += P('M0.15 -83.1 q0.55 0.5 0 0.9', 'none', LW * 0.6);
  const M: Record<Mouth, string> = { small: 'M-0.8 -79.9 q0.8 0.35 1.6 0', smile: 'M-1.2 -80.2 q1.2 1.2 2.4 0', press: 'M-1 -79.8 L1 -79.9', soft: 'M-0.9 -80.1 q0.9 0.8 1.8 0' };
  s += P(M[mouth], 'none', LW * 0.75);
  if (bite > 0.02) s += `<g opacity="${f2(bite)}">${P('M-0.8 -79.85 Q0 -79.35 0.8 -79.85 L0.6 -78.95 Q0 -78.65 -0.6 -78.95Z', C.blush, LW * 0.35)}${P('M-0.4 -79.85 L0.4 -79.85 L0.36 -79.3 L-0.36 -79.3Z', C.sock, LW * 0.3)}</g>`;
  s += P('M-7.6 -88 Q-8.6 -82 -7.8 -77.2 Q-6.8 -76.6 -5.8 -77.6 Q-6.4 -82 -5.6 -86Z', C.hair);  // face-framing strand
  s += P('M7.6 -88.4 Q8.4 -86.6 8.1 -85.8 Q7.1 -86.4 6.3 -87Z', C.hair);
  s += bangs === 'down'
    ? P('M-7.3 -87.6 Q-7.8 -95.6 0 -95.6 Q7.8 -95.6 7.3 -87.6 L7.1 -84.4 Q5.8 -85.4 4.8 -84 Q3.4 -85.2 2.2 -83.8 Q0.8 -85.2 -0.4 -83.8 Q-1.8 -85.2 -3 -83.8 Q-4.4 -85.2 -5.4 -84 Q-6.4 -85.4 -7.1 -84.4Z', C.hair)
    : P('M-7.3 -87.6 Q-7.8 -95.6 0 -95.6 Q7.8 -95.6 7.3 -87.6 Q5.4 -89.4 3.6 -88.8 Q1.6 -90.6 -0.6 -88.6 Q-3 -89.6 -4.6 -86.4 Q-6 -87.4 -7.1 -86Z', C.hair);
  s += `<path d="M-4.2 -93.8 q2 -0.9 4 -0.7 M2.6 -93.9 q1.2 0 2.2 0.5" stroke="${C.hairHi}" stroke-width="0.55" fill="none" stroke-linecap="round"/>`;
  if (sweat) s += P('M8.6 -92 q-1 1.6 0 2.2 q1 -0.6 0 -2.2Z', '#bfe6ee', LW * 0.6);
  return s;
}

// ---------------------------------------------------------------- full figure, front view (feet at y = 0)
export interface FrontOpts extends HeadOpts {
  /** named arm pose; `pocket` / `spread` (0..1) blend toward the pose from "down" and win over the name */
  arms?: 'down' | 'pocket' | 'spread';
  pocket?: number; spread?: number;
  hunch?: number; toes?: boolean; tilt?: number; pigeon?: boolean; flare?: number;
  /** 0..1: rises onto her toes (heels lift, body goes up) */
  rise?: number;
  /** the red plane on her phone strap: hidden once it has slipped off */
  strap?: boolean;
}
type Arm = readonly [Vec, Vec, Vec];
/** the sheet's three arm poses as [shoulder, elbow, hand] for side m (+1 / -1) */
function frontArm(kind: 'down' | 'pocket' | 'spread', m: number, sy: number): Arm {
  const sh: Vec = [9.6 * m, sy + 1.2];
  if (kind === 'down') return [sh, [11.6 * m, -60], [12.4 * m, -48]];
  if (kind === 'pocket') return [sh, [12.6 * m, -61], [6.2 * m, -54.4]];
  return [sh, [20 * m, -76.4], [29.6 * m, -84.4]];
}
export function front(o: FrontOpts = {}): string {
  const { arms = 'down', hunch = 0, toes = false, tilt = 0, pigeon = false, flare = 0, rise = 0, strap = true } = o;
  const pw = o.pocket ?? (arms === 'pocket' ? 1 : 0), sw = o.spread ?? (arms === 'spread' ? 1 : 0);
  const lift = 3.4 * rise;                                 // body height gained on her toes
  const sy = -73 - hunch * 1.2;
  let s = '';
  // legs + shoes (the legs stretch from the lifted hip down to the ankle; the toes stay on the ground)
  const tp = toes || rise > 0;
  const lx = tp ? 3.2 : 3.5, ay = (tp ? -6 : -4.2) - lift * 0.55;
  for (const sg of [-1, 1]) s += leg([[sg * lx, -40 - lift], [sg * lx + sg * 0.2, -22 - lift * 0.6], [sg * lx, ay]]);
  for (const sg of [-1, 1]) {
    const x = sg * lx, r = pigeon ? -sg * 14 : 0;
    if (tp) {
      const top = ay + 1.4, ry = (0 - top) / 2 + 0.4;
      s += `<g transform="translate(${x} 0)">${E(0, -ry + 0.4, 2.2 - rise * 0.25, Math.max(2.8, ry), C.shoe)}${P('M-1.6 -0.6 L1.6 -0.6', 'none', LW * 0.5)}</g>`;
    } else {
      s += `<g transform="translate(${x} -2.2) rotate(${r})">${E(0, 0, 3.2, 2.2, C.shoe)}${P('M-3 1.6 L3 1.6 M-1 -1.2 l2 0 M-1 -0.3 l2 0', 'none', LW * 0.5)}</g>`;
    }
  }
  s += `<g transform="translate(0 ${f2(-lift)})">`;
  // skirt
  const fw = 11.2 + flare;
  s += P(`M-8.4 -50 L${-fw} -36.8 Q0 -35.2 ${fw} -36.8 L8.4 -50Z`, C.skirt);
  s += `<path d="M-5 -49.6 L${-5 - flare * 0.4 - 1.4} -36.4 M-1.6 -49.6 L-2 -35.8 M2 -49.6 L2.4 -35.8 M5.4 -49.6 L${5.4 + flare * 0.4 + 1.4} -36.4" stroke="${C.pleat}" stroke-width="0.45" fill="none"/>`;
  // hoodie
  s += P(`M-1.9 -79 L-1.9 ${sy - 1} L1.9 ${sy - 1} L1.9 -79Z`, C.skin);
  s += P(`M-10 ${sy} Q-12.6 -60 -11 -46.4 Q0 -44.6 11 -46.4 Q12.6 -60 10 ${sy} Q0 ${sy - 3} -10 ${sy}Z`, C.hood);
  s += P('M-10.8 -48.6 Q0 -46.8 10.8 -48.6', 'none', LW * 0.6);
  s += P('M-6 -58.5 L6 -58.5 L7.6 -50.4 Q0 -49.4 -7.6 -50.4Z M-6 -58.5 L-7.6 -53 M6 -58.5 L7.6 -53', 'none', LW * 0.6);
  s += P(`M-6.6 ${sy - 1.4} Q0 ${sy + 3.6} 6.6 ${sy - 1.4} Q4.6 ${sy - 5} 0 ${sy - 4.6} Q-4.6 ${sy - 5} -6.6 ${sy - 1.4}Z`, C.hoodSh);   // hood bunched at the neck
  s += P(`M-1.9 -79 L-1.9 ${sy - 3.4} Q0 ${sy - 2.4} 1.9 ${sy - 3.4} L1.9 -79Z`, C.skin, LW * 0.8);
  s += P(`M-1.8 ${sy + 0.8} L-2.2 ${sy + 9.4} M1.8 ${sy + 0.8} L2.4 ${sy + 9.8}`, 'none', LW * 0.6);
  s += E(-2.2, sy + 10, 0.4, 0.7, C.shoe, LW * 0.5) + E(2.4, sy + 10.4, 0.4, 0.7, C.shoe, LW * 0.5);
  // earphone wire into the pocket; phone strap with the red paper plane
  s += `<path d="M6.6 -84 Q6.4 -78 4.2 ${sy + 1} Q3 -66 3.6 -58.6" stroke="${C.line}" stroke-width="0.75" fill="none"/><path d="M6.6 -84 Q6.4 -78 4.2 ${sy + 1} Q3 -66 3.6 -58.6" stroke="${C.wire}" stroke-width="0.35" fill="none"/>`;
  s += P('M6.6 -55 Q7.4 -52.6 8.6 -51.6', 'none', LW * 0.5) + (strap ? plane(8.2, -51.8, 0.55, 30) : '');
  // arms: the sheet's three poses, blended joint by joint (elbows sag below the shoulder-hand line)
  for (const m of [1, -1]) {
    let a: Arm = frontArm('down', m, sy);
    const pk = frontArm('pocket', m, sy), sp = frontArm('spread', m, sy);
    a = [a[0], lerp2(a[1], pk[1], pw), lerp2(a[2], pk[2], pw)];
    a = [a[0], lerp2(a[1], sp[1], sw), lerp2(a[2], sp[2], sw)];
    s += limb(a, lerp(4.4, 4.0, sw), C.hood);
    if (pw < 0.98) {
      const hand = a[2];
      const rot = -38 * m * sw;
      s += `<g opacity="${f2(1 - pw)}" transform="translate(${f2(hand[0] + m * (0.1 * (1 - sw) + 1.8 * sw))} ${f2(hand[1] + 2.4 * (1 - sw) - 1.0 * sw)}) rotate(${f2(rot)})">${E(0, 0, lerp(1.3, 2.1, sw), lerp(1.0, 1.5, sw), C.skin, LW * 0.75)}</g>`;
    }
  }
  s += `<g transform="translate(0 ${hunch * 1.4}) rotate(${tilt} 0 -78)">${headFront(o)}</g>`;
  s += '</g>';
  return s;
}

// ---------------------------------------------------------------- profile (facing +x, feet at y = 0)
export function sneaker(a: Vec, pitch = 0): string {
  const g = P(`M${a[0] - 2.2} ${a[1] - 1.6} Q${a[0] + 1} ${a[1] - 2.6} ${a[0] + 3.6} ${a[1] - 0.6} Q${a[0] + 7.4} ${a[1] - 0.2} ${a[0] + 7.2} ${a[1] + 1.6} L${a[0] + 7} ${a[1] + 2.6} L${a[0] - 2.6} ${a[1] + 2.6} Q${a[0] - 3} ${a[1]} ${a[0] - 2.2} ${a[1] - 1.6}Z`, C.shoe)
    + P(`M${a[0] - 2.6} ${a[1] + 1.4} L${a[0] + 7} ${a[1] + 1.4}`, 'none', LW * 0.5);
  return pitch ? `<g transform="rotate(${f2(pitch)} ${f2(a[0] + 4)} ${f2(a[1] + 2.4)})">${g}</g>` : g;
}
export interface SideHeadOpts {
  eyes?: Eyes; mouth?: Mouth; lying?: boolean;
  /** 'down': bangs over the eyes (the sheet's standing hair); 'swept': eyes uncovered (the sheet's lying hair, no pillow fan) */
  bangs?: 'down' | 'swept';
  /** 0..1 how far a fringe still covers her eyes while lying (the bangs falling back) */
  fringe?: number;
  /** back hair swing in units (a bob that bounces when she walks) */
  swing?: number;
}
export function headSide(o: SideHeadOpts = {}): string {
  const { eyes = 'hidden', mouth = 'small', lying = false, swing = 0 } = o;
  const bangs = o.bangs ?? (lying ? 'swept' : 'down');
  let s = '';
  if (lying) s += P('M-7.8 -77.6 Q-10.6 -81 -10.8 -86 Q-11 -92.6 -8.2 -96 Q-4 -98.6 1 -97.6 L0 -90Z', C.hair); // hair fanned on the pillow
  if (!lying && swing) s += P(`M-6.4 -88 Q-8.6 -84 ${f2(-9.6 + swing)} -77.4 Q${f2(-5 + swing * 0.8)} -75.4 ${f2(-1.4 + swing * 0.3)} -77.4Z`, C.hair);   // the bob's tail swings behind
  s += E(1.2, -86, 7, 8, C.skin);
  s += E(5.4, -81.8, 1.6, 0.9, C.blush, 0, 'opacity="0.85"');
  if (eyes !== 'hidden') {
    s += eyes === 'closed' ? P('M5.1 -85.4 q1.1 0.9 2.2 0', 'none', LW * 0.8) : E(6.2, -85.6, 0.7, 1.05, C.line, 0);
    if (eyes === 'glint') s += E(6.5, -86.1, 0.3, 0.3, C.teal, 0);
  }
  s += P('M8.1 -83.2 q0.85 0.7 0.05 1.2', 'none', LW * 0.6);
  s += P(mouth === 'smile' ? 'M6.1 -80.2 q0.8 0.8 1.6 -0.2' : 'M6.2 -80 q0.6 0.35 1.3 -0.1', 'none', LW * 0.75);
  const hairSwept = 'M-7.6 -77.4 Q-9.4 -87 -6.6 -93.4 Q-0.4 -97.8 5.8 -94.8 Q9.2 -92.8 8.6 -89.2 Q7 -88.8 5.6 -88.2 Q3.6 -88.6 2.4 -86.4 Q0.8 -83 -0.6 -80 Q-2 -77.6 -3.6 -77Z';
  const hairDown = 'M-7.6 -77.4 Q-9.4 -87 -6.6 -93.4 Q-0.4 -97.8 5.8 -94.8 Q9.6 -92.6 9.4 -88 L9.2 -84.2 Q8.4 -85.2 7.6 -84 Q6.8 -85.4 5.8 -84.2 Q5 -86.6 3.6 -87.2 Q1.2 -86.4 0.6 -83 Q0.2 -79.4 -1.2 -77.6 Q-4.4 -76.4 -7.6 -77.4Z';
  s += P(bangs === 'down' ? hairDown : hairSwept, C.hair);
  if (lying && (o.fringe ?? 0) > 0.01) {
    const fr = o.fringe ?? 0;
    s += `<g opacity="${f2(Math.min(1, fr * 1.4))}" transform="translate(${f2((1 - fr) * -3)} ${f2((1 - fr) * -7)}) rotate(${f2((1 - fr) * -25)} 0 -90)">${P('M-1.5 -95.4 Q5.8 -95.8 9.4 -90.6 L9.4 -88 L9.2 -84.2 Q8.4 -85.2 7.6 -84 Q6.8 -85.4 5.8 -84.2 Q5 -86.6 3.6 -87.2 Q1.2 -86.6 0.2 -88.6Z', C.hair)}</g>`;
  }
  s += `<path d="M-3.6 -94.6 q2 -1 4 -0.9 M-6 -90.6 q0.5 -1.4 1.4 -2.2" stroke="${C.hairHi}" stroke-width="0.55" fill="none" stroke-linecap="round"/>`;
  s += `<circle cx="0.4" cy="-79.8" r="1.1" fill="none" stroke="#c4c8cf" stroke-width="0.5"/>`;
  return s;
}

export interface SideOpts extends SideHeadOpts {
  pose?: 'stand' | 'walk' | 'lie' | 'hug';
  /** walk / hug: legs as [hip, knee, ankle] in her figure space (feet at y = 0), plus the shoe pitch in degrees */
  legs?: { leg: readonly [Vec, Vec, Vec]; pitch: number }[];
  /** walk: hand targets for the near and far arm in her figure space; elbows fold down and back */
  handN?: Vec; handF?: Vec;
  /** lying: phone height 0 (resting on her chest) .. 1 (held above her face), and how bright the screen light is */
  phoneUp?: number; chest?: number; screen?: number;
  /** the red plane on her strap */
  strap?: boolean;
  /** hair and body bob (units) */
  bob?: number;
  /** walk / hug: leave the near arm out (drawn separately with sideArmMarkup, for a hug that wraps behind his light) */
  noArm?: boolean;
}
const ARM1 = 11.7, ARM2 = 11.9;
/** arm from the near shoulder to a hand, elbow folded down and back */
function sideArm(sh: Vec, hand: Vec, w: number, fill: string): string {
  const el = elbow(sh, hand, ARM1, ARM2);
  return limb([sh, el, hand], w, fill);
}
/** an arm of the profile figure on its own: shoulder (1, -71.4 + bob), elbow folds down and back, a skin hand */
export function sideArmMarkup(hand: Vec, bob = 0, far = false): string {
  const sh: Vec = far ? [-0.2, -71 + bob] : [1, -71.4 + bob];
  return sideArm(sh, hand, far ? 4.2 : 4.4, far ? C.hoodSh : C.hood) + E(hand[0] + 0.3, hand[1] + (far ? 1.2 : 2.6), 1.3, 1.0, C.skin, LW * 0.7);
}
export function side(o: SideOpts = {}): string {
  const { pose = 'stand', strap = true } = o;
  let s = '';
  if (pose === 'stand') {
    s += leg([[-0.6, -40], [-0.8, -22], [-1.2, -4.4]], 1) + sneaker([-1.2, -3]);
    s += leg([[0.8, -40], [1, -22], [1.6, -4.4]], 1) + sneaker([1.6, -3]);
    s += P('M-6.8 -50 L-9 -36.8 Q0 -35.6 9.4 -37 L7.6 -50Z', C.skirt);
    s += `<path d="M-3 -49.6 L-4.4 -36 M1 -49.8 L1 -35.6 M4.6 -49.8 L5.8 -36.2" stroke="${C.pleat}" stroke-width="0.45" fill="none"/>`;
  } else if (pose === 'lie') {   // lying on her back, knees up, shoes off
    s += leg([[-0.4, -40], [11.6, -28.6], [-4.4, -14.6]], 1) + E(-5.8, -12.6, 1.6, 3.2, C.sock, LW * 0.8);
    s += leg([[0.8, -40], [13.6, -30], [-3, -15.6]], 1) + E(-4.4, -13.4, 1.6, 3.2, C.sock, LW * 0.8);
    s += P('M-6.8 -50 L-8 -38 Q2 -33.8 10.6 -33.2 L7.6 -50Z', C.skirt);
  } else {                        // walk / hug: legs come from the gait solver
    const L = o.legs ?? [];
    // far leg first, then the near one
    for (let i = 0; i < L.length; i++) s += leg(L[i].leg, 1) + sneaker([L[i].leg[2][0], L[i].leg[2][1] + 1.4], L[i].pitch);
    s += P('M-6.8 -50 L-9 -36.8 Q0 -35.6 9.4 -37 L7.6 -50Z', C.skirt);
    s += `<path d="M-3 -49.6 L-4.4 -36 M1 -49.8 L1 -35.6 M4.6 -49.8 L5.8 -36.2" stroke="${C.pleat}" stroke-width="0.45" fill="none"/>`;
  }
  const chest = o.chest ?? 0;
  const torso = (): string => {
    let t = P('M-0.4 -78.6 L-0.6 -73.4 L3 -73.4 L3.2 -78.6Z', C.skin);
    t += P('M-5.6 -73.4 Q-9 -62 -7.6 -46.2 Q0 -45.2 8.4 -46.4 Q9.6 -60 6.4 -72.6 Q1 -75.6 -5.6 -73.4Z', C.hood);
    t += P('M-7.8 -48.4 Q0 -47.4 8.6 -48.6 M2 -58 L7.8 -57.8 L8.8 -50.6', 'none', LW * 0.6);
    t += P('M-5.2 -74.6 Q-9.8 -73 -8.8 -66.4 Q-7 -67 -5.4 -70.4Z', C.hoodSh);
    t += P('M6.2 -72.6 L6.8 -64', 'none', LW * 0.6) + E(6.8, -63.6, 0.4, 0.7, C.shoe, LW * 0.5);
    t += `<path d="M1.6 -80 Q2.6 -75 3.4 -70 Q4.6 -62 5 -58" stroke="${C.line}" stroke-width="0.75" fill="none"/><path d="M1.6 -80 Q2.6 -75 3.4 -70 Q4.6 -62 5 -58" stroke="${C.wire}" stroke-width="0.35" fill="none"/>`;
    return t;
  };
  // the chest rises a little when she breathes in (about her waist)
  s += chest ? `<g transform="translate(0 -46) scale(${f2(1 + 0.03 * chest)} ${f2(1 + 0.012 * chest)}) translate(0 46)">${torso()}</g>` : torso();
  if (pose === 'stand' || pose === 'walk') {
    if (strap) s += P('M8.4 -53.6 Q9.2 -51.6 9.4 -50', 'none', LW * 0.5) + plane(8.6, -50.4, 0.55, 40);
  }
  const bob = o.bob ?? 0;
  s += `<g transform="translate(0 ${f2(bob)})">${headSide({ ...o, lying: pose === 'lie' })}</g>`;
  if (pose === 'stand') {
    s += limb([[1, -71.4], [2.4, -60], [3.4, -48.4]], 4.4, C.hood) + E(3.7, -45.8, 1.3, 1.0, C.skin, LW * 0.7);
  } else if (pose === 'walk' || pose === 'hug') {
    const hn = o.handN ?? [3.4, -48.4];
    if (!o.noArm) s += sideArm([1, -71.4 + bob], hn, 4.4, C.hood) + E(hn[0] + 0.3, hn[1] + 2.6, 1.3, 1.0, C.skin, LW * 0.7);
  } else {
    // both hands hold the phone above her face (up = 1) or resting on her chest (up = 0); elbows rest down toward the bed
    const up = o.phoneUp ?? 1, lerpV = lerp2;
    const hF = lerpV([9.4, -63.4], [11.8, -73.6], up), hN = lerpV([9.6, -69.4], [12.2, -82.2], up);
    const eF = lerpV([-0.4, -60.4], [-0.6, -60.4], up), eN = lerpV([1.4, -59.6], [1.6, -60], up);
    const px = lerp(9.8, 13.4, up), py = lerp(-71.2, -84.4, up);
    const scr = o.screen ?? 1;
    s += `<path d="M${f2(px - 0.2)} ${f2(py)} L${f2(px - 0.2 + 1)} ${f2(py + 10.8)} L${f2(px - 5.6)} ${f2(py + 4.4 + 1)} L${f2(px - 5.6)} ${f2(py - 2.4)}Z" fill="${C.teal}" opacity="${f2(0.22 * scr)}"/>`;
    s += limb([[-0.2, -71], eF, hF], 4.2, C.hoodSh);
    s += limb([[1, -71.4], eN, hN], 4.4, C.hood);
    s += `<g transform="translate(${f2(px - 13.4)} ${f2(py + 84.4)})">${P('M13.4 -84.4 h1.6 v10.8 h-1.6Z', '#1d2026', LW * 0.7)}<rect x="13.2" y="-83.6" width="0.45" height="9.2" fill="${C.teal}" opacity="${f2(0.35 + 0.65 * scr)}"/></g>`;
    s += E(hF[0] + 1.6, hF[1] - 0.6, 1.6, 1.3, C.skin, LW * 0.7) + E(hN[0] + 1.4, hN[1] - 0.6, 1.6, 1.3, C.skin, LW * 0.7);
    if (strap) s += P(`M${f2(px + 1.6)} ${f2(py + 10.4)} Q${f2(px + 4)} ${f2(py + 12.8)} ${f2(px + 3.8)} ${f2(py + 15.2)}`, 'none', LW * 0.5) + plane(px + 2.6, py + 14.8, 0.55, 80);
  }
  return s;
}

/** a faceless passer-by, as in the sheet; `step` (radians) swings the two legs when she walks */
export function ghost(x: number, y: number, sc: number, flip = 1, step = 0, col: string = C.ghost, op = 0.95): string {
  const leg1 = step ? `<path d="M-4.6 -40 L${f2(-4.2 + Math.sin(step) * 5)} 0 L${f2(-0.4 + Math.sin(step) * 5)} 0 L0 -40Z" fill="${col}"/><path d="M0 -40 L${f2(0.4 - Math.sin(step) * 5)} 0 L${f2(4.4 - Math.sin(step) * 5)} 0 L4.6 -40Z" fill="${col}"/>` : '';
  const body = step
    ? `<path d="M-9 -74 Q-12 -50 -10 -40 L10 -40 Q12 -52 9 -74 Q0 -77 -9 -74Z" fill="${col}"/>${leg1}`
    : `<path d="M-9 -74 Q-12 -50 -10 -40 L-4 -40 L-4.6 0 L-0.6 0 L0 -36 L1 0 L5 0 L4.6 -40 L10 -40 Q12 -52 9 -74 Q0 -77 -9 -74Z" fill="${col}"/>`;
  return `<g transform="translate(${f2(x)} ${f2(y)}) scale(${f2(sc * flip)} ${f2(sc)})" opacity="${op}">${E(0, -86, 6.6, 7.6, col, 0)}${body}</g>`;
}
