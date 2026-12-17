// Hands that read as human: a hand holding a phone in one hand and typing with the thumb.
// Read docs/hands.md first. Units are phone-local (the phone screen is 360 x 700), so the hand moves with
// the phone's transform. The rules this file follows:
//   - 4 fingers + 1 thumb, built from rigid bones (phalanges) of fixed length joined at hinges;
//     nothing stretches. Joint angles come from inverse kinematics with anatomical limits.
//   - the thumb's IP hinge only flexes towards the palm (0..50 deg), never backwards; the reach is
//     clamped to keep it in that range, and the whole hand slides towards far keys instead.
//   - every digit is ONE silhouette: all its pieces are outlined first, then filled on top, so joints
//     show as skin creases, not as stacked outlines.
//   - nails are about half the digit's width, oval, pink, with a soft outline and a free edge.
import { f, type Vec } from '../lib/ink.ts';
import { clamp } from '../lib/motion.ts';

export interface HandStyle { skin: string; skinShade: string; sleeve: string; sleeveShade: string; ink: string }
export const HANA_HAND: HandStyle = { skin: '#ffd9c2', skinShade: '#f2b8a0', sleeve: '#f8c8d4', sleeveShade: '#e9a9ba', ink: '#2a2321' };
let ST: HandStyle = HANA_HAND;
/** pick the colours (skin, sleeve) used by the functions below */
export function handStyle(s: HandStyle): void { ST = s; }
const OL = 4;
const ol = (d: string, fill: string, w = OL, extra = ''): string => `<path d="${d}" fill="${fill}" stroke="${ST.ink}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
const capsule = (a: Vec, b: Vec, w: number, fill: string, ow = OL): string => {
  const d = `M${f(a[0])} ${f(a[1])} L${f(b[0])} ${f(b[1])}`;
  return `<path d="${d}" stroke="${ST.ink}" stroke-width="${f(w + ow * 2)}" stroke-linecap="round" fill="none"/><path d="${d}" stroke="${fill}" stroke-width="${f(w)}" stroke-linecap="round" fill="none"/>`;
};

/** a sleeve coming in from off-frame, ending in a cuff at the wrist. cuff band where the sleeve meets the wrist. */
export function sleeve(from: Vec, to: Vec, w: number): string {
  const dx = to[0] - from[0], dy = to[1] - from[1], l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l;
  const c: Vec = [to[0] - ux * w * 0.55, to[1] - uy * w * 0.55];
  return capsule(from, to, w, ST.sleeve) + `<path d="M${f(c[0] - uy * w * 0.5)} ${f(c[1] + ux * w * 0.5)} L${f(c[0] + uy * w * 0.5)} ${f(c[1] - ux * w * 0.5)}" stroke="${ST.sleeveShade}" stroke-width="12" stroke-linecap="round" fill="none"/>`;
}



// ---------------------------------------------------------------- Hana's right hand holding the phone (phone-local units: 360 x 700)
// One-hand grip as in the references: the phone rests in the palm, the wrist and forearm come in from
// the lower right, the four fingers wrap the LEFT edge (index highest, little finger lowest) with their
// tips curling onto the bezel, nails towards us; the thumb comes from a thick base at the lower right
// and works the screen with two rigid bones that turn only at the MCP and IP hinges.
export const D2R = Math.PI / 180;
export const bone = (p: Vec, a: number, markup: string): string => `<g transform="translate(${f(p[0])} ${f(p[1])}) rotate(${f(a)})">${markup}</g>`;
export const fwd = (p: Vec, a: number, l: number): Vec => [p[0] + Math.cos(a * D2R) * l, p[1] + Math.sin(a * D2R) * l];
export const angOf = (a: Vec, b: Vec): number => Math.atan2(b[1] - a[1], b[0] - a[0]) / D2R;
export const wrinkle = (x: number, w: number, op = 0.55): string => `<path d="M${f(x - 3)} ${f(-w * 0.3)} q6 ${f(w * 0.13)} 1 ${f(w * 0.28)} M${f(x + 7)} ${f(-w * 0.2)} q5 ${f(w * 0.1)} 1 ${f(w * 0.2)}" stroke="${ST.ink}" stroke-width="2" fill="none" stroke-linecap="round" opacity="${op}"/>`;
export const HL = { prox: 172, dist: 138, wp: 92, wd: 84 };
export const HAND_HOME: Vec = [255, 575];
const THUMB_MCP: Vec = [392, 642];
// Each digit is drawn as ONE silhouette: all its pieces are stroked first (outline pass), then filled
// on top (fill pass), so joints show as skin creases, not as stacked outlines.
export const phalanxD = (len: number, w0: number, w1: number): string => {
  const r0 = w0 / 2, r1 = w1 / 2, b = (r0 + r1) * 0.06;
  return `M0 ${f(-r0)} Q${f(len / 2)} ${f(-(r0 + r1) / 2 - b)} ${f(len)} ${f(-r1)} A${f(r1)} ${f(r1)} 0 0 1 ${f(len)} ${f(r1)} Q${f(len / 2)} ${f((r0 + r1) / 2 + b)} 0 ${f(r0)} A${f(r0)} ${f(r0)} 0 0 1 0 ${f(-r0)}Z`;
};
export type Piece = { tf: string; d: string };
export const at = (p: Vec, a: number, dx = 0, dy = 0): string => `translate(${f(p[0])} ${f(p[1])}) rotate(${f(a)}) translate(${f(dx)} ${f(dy)})`;
export const union = (pieces: Piece[], ow = 3.2): string =>
  pieces.map((q) => `<path transform="${q.tf}" d="${q.d}" fill="${ST.ink}" stroke="${ST.ink}" stroke-width="${f(ow * 2)}" stroke-linejoin="round"/>`).join('')
  + pieces.map((q) => `<path transform="${q.tf}" d="${q.d}" fill="${ST.skin}"/>`).join('');
const NAILC = '#f8d2c8', NAILL = '#b98d80';
/** nail on a distal piece whose tip cap is centred at x = len (radius w1/2): about half the width,
 *  oval, curved cuticle, free edge just inside the fingertip, small highlight */
export const nail = (len: number, w1: number, nl: number): string => {
  const h = w1 * 0.25, a = len - nl, e = len + w1 * 0.24;
  return `<path d="M${f(a)} ${f(-h)} L${f(e - h * 0.8)} ${f(-h * 0.98)} Q${f(e)} ${f(-h * 0.8)} ${f(e)} 0 Q${f(e)} ${f(h * 0.8)} ${f(e - h * 0.8)} ${f(h * 0.98)} L${f(a)} ${f(h)} Q${f(a - h * 0.6)} 0 ${f(a)} ${f(-h)}Z" fill="${NAILC}" stroke="${NAILL}" stroke-width="1.8" stroke-linejoin="round"/>`
    + `<path d="M${f(e - h * 0.5)} ${f(-h * 0.75)} Q${f(e - h * 0.15)} 0 ${f(e - h * 0.5)} ${f(h * 0.75)}" stroke="#fff3ee" stroke-width="2" fill="none"/>`
    + `<path d="M${f(a + 5)} ${f(-h * 0.45)} q${f(nl * 0.3)} -2 ${f(nl * 0.5)} -1" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round" opacity="0.85"/>`;
};
const crease2 = (tf: string, x: number, w: number, op = 0.5): string => `<g transform="${tf}">${wrinkle(x, w, op)}</g>`;
/** a finger round the phone's left edge at height y: the bent middle knuckle shows just outside the
 *  edge (the middle phalanx is foreshortened, pointing at us), the distal phalanx lies on the bezel
 *  pointing in, nail up. One silhouette. */
export function edgeTip(y: number, w: number, ld: number, tilt: number): string {
  // the fingertip ends ON the phone frame (x <= -4; the screen starts at x = 0), never over the screen:
  // the whole finger shifts out so its tip cap (ld - 0.24 w from the knuckle origin) stops at the frame
  const dx = -4 - (ld - w * 0.24);
  const g = `translate(${f(dx)} ${f(y)}) rotate(${f(tilt)})`;
  const L0 = ld - w * 0.44;
  const knuckle: Piece = { tf: g, d: `M${f(-w * 0.82)} 0 A${f(w * 0.52)} ${f(w * 0.5)} 0 1 0 ${f(w * 0.22)} 0 A${f(w * 0.52)} ${f(w * 0.5)} 0 1 0 ${f(-w * 0.82)} 0Z` };
  const dist: Piece = { tf: `${g} translate(${f(-w * 0.22)} 0)`, d: phalanxD(L0, w * 0.9, w * 0.84) };
  return union([knuckle, dist]) + `<g transform="${g} translate(${f(-w * 0.22)} 0)">${nail(L0, w * 0.84, ld * 0.36)}${wrinkle(6, w * 0.88, 0.4)}</g>`
    + `<path transform="${g}" d="M${f(-w * 0.7)} ${f(-w * 0.16)} q-4 ${f(w * 0.16)} 0 ${f(w * 0.32)}" stroke="${ST.ink}" stroke-width="1.8" fill="none" opacity="0.4" stroke-linecap="round"/>`;
}
/** behind the phone: palm (palm side towards us), heel of the hand, wrist and the pink sleeve */
export function handBehind(): string {
  let o = sleeve([640, 1260], [400, 905], 250);
  o += ol('M-20 420 Q160 380 320 470 Q430 540 446 700 Q456 820 430 912 Q330 940 236 900 Q150 850 70 760 Q-10 660 -30 540Z', ST.skin, 3.4);
  o += `<path d="M120 770 Q230 860 380 880 M200 720 Q290 800 410 812" stroke="${ST.ink}" stroke-width="2.4" fill="none" opacity="0.4" stroke-linecap="round"/>`;
  o += `<path d="M250 900 Q330 926 420 900" stroke="${ST.skinShade}" stroke-width="12" fill="none" stroke-linecap="round" opacity="0.55"/>`;
  return o;
}
/** in front of the phone: the four fingertips on the left edge, the thumb mound and the hinged thumb */
export function handFrontP(tip: Vec, press = 0): string {
  // fingertips: index (top) to little finger (bottom); draw little finger first
  let o = edgeTip(664, 56, 62, 10) + edgeTip(596, 64, 72, 5) + edgeTip(526, 68, 78, 0) + edgeTip(452, 66, 76, -5);
  // hand shift: the whole hand slides a little towards a far key; the thumb stays bent, never stretched
  const T: Vec = [tip[0], tip[1] + press * 4];
  let mcp: Vec = [THUMB_MCP[0] + (T[0] - HAND_HOME[0]) * 0.3, THUMB_MCP[1] + (T[1] - HAND_HOME[1]) * 0.25];
  let d = Math.hypot(T[0] - mcp[0], T[1] - mcp[1]);
  const dMin = Math.sqrt(HL.prox ** 2 + HL.dist ** 2 + 2 * HL.prox * HL.dist * Math.cos(50 * D2R)), dMax = HL.prox + HL.dist - 4;
  if (d < dMin || d > dMax) { const k = (d < dMin ? dMin : dMax) / (d || 1); mcp = [T[0] + (mcp[0] - T[0]) * k, T[1] + (mcp[1] - T[1]) * k]; d = d < dMin ? dMin : dMax; }
  // IP hinge: thumb IP flexes only towards the palm (distal turns counter-clockwise on screen, 0..50 deg);
  // of the two IK solutions take the one with that flexion sign, never a backward bend
  const ux = (T[0] - mcp[0]) / d, uy = (T[1] - mcp[1]) / d;
  const a = (HL.prox * HL.prox - HL.dist * HL.dist + d * d) / (2 * d), h = Math.sqrt(Math.max(0, HL.prox * HL.prox - a * a));
  const c1: Vec = [mcp[0] + ux * a - uy * h, mcp[1] + uy * a + ux * h], c2: Vec = [mcp[0] + ux * a + uy * h, mcp[1] + uy * a - ux * h];
  const rel = (c: Vec): number => { let r = angOf(c, T) - angOf(mcp, c); while (r > 180) r -= 360; while (r < -180) r += 360; return r; };
  const ip = rel(c1) <= 0 ? c1 : c2;
  const aP = angOf(mcp, ip), aD = angOf(ip, T);
  // thumb mound (thenar) from the wrist up to the MCP hinge, then the two phalanges: one silhouette
  const cmc: Vec = [432, 868];
  const aM = angOf(cmc, mcp), lm = Math.hypot(mcp[0] - cmc[0], mcp[1] - cmc[1]);
  const LD = HL.dist - HL.wd * 0.42;
  const pieces: Piece[] = [
    { tf: at(cmc, aM), d: `M-20 -70 Q${f(lm * 0.45)} -100 ${f(lm)} ${f(-HL.wp * 0.5)} A${f(HL.wp * 0.5)} ${f(HL.wp * 0.5)} 0 0 1 ${f(lm)} ${f(HL.wp * 0.5)} Q${f(lm * 0.5)} 70 -20 84 Q-70 0 -20 -70Z` },
    { tf: at(mcp, aP), d: phalanxD(HL.prox, HL.wp, HL.wd) },
    { tf: at(ip, aD), d: phalanxD(LD, HL.wd, HL.wd * 0.9) },
  ];
  o += union(pieces);
  o += `<path transform="${at(cmc, aM)}" d="M0 50 Q${f(lm * 0.5)} 58 ${f(lm - 14)} 34" stroke="${ST.skinShade}" stroke-width="13" fill="none" stroke-linecap="round" opacity="0.45"/>`;
  o += `<path transform="${at(mcp, aP)}" d="M14 ${HL.wp * 0.3} Q${HL.prox * 0.55} ${HL.wp * 0.38} ${HL.prox - 10} ${HL.wd * 0.32}" stroke="${ST.skinShade}" stroke-width="9" fill="none" stroke-linecap="round" opacity="0.45"/>`;
  o += crease2(at(mcp, aP), 0, HL.wp, 0.35) + crease2(at(ip, aD), 0, HL.wd, 0.55);
  o += `<g transform="${at(ip, aD)}">${nail(LD, HL.wd * 0.9, 50)}</g>`;
  return o;
}
