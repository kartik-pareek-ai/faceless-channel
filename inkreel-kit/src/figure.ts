// The two kids (original characters), in profile, in a Korean-webtoon style: dot eyes, pink blush, small mouths, dark hair with highlights.
//  - her: long wavy hair, red bow headband, yellow cardigan, white turtleneck,
//    pale-blue plaid skirt, ribbed white knee socks, white sneakers
//  - him: side-swept dark hair, periwinkle plaid overshirt over a white tee,
//    white trousers, white sneakers
// Figure space: origin = where the hip meets the seat, facing +x, ~95 units standing.
// The floor is at y = SEAT.
import { el, pen, shape, paint, limb, solid, joint, f, pt, PAPER, type Vec } from '../lib/ink.ts';
import { spring, clamp, lerp } from '../lib/motion.ts';

export const SEAT = 27;
const RAD = Math.PI / 180;
const add = (a: Vec, b: Vec): Vec => [a[0] + b[0], a[1] + b[1]];
const rot = (p: Vec, deg: number): Vec => { const r = deg * RAD, c = Math.cos(r), s = Math.sin(r); return [p[0] * c - p[1] * s, p[0] * s + p[1] * c]; };
export const oval = (cx: number, cy: number, rx: number, ry: number) => `M${f(cx - rx)} ${f(cy)} A${f(rx)} ${f(ry)} 0 1 0 ${f(cx + rx)} ${f(cy)} A${f(rx)} ${f(ry)} 0 1 0 ${f(cx - rx)} ${f(cy)}Z`;

/**
 * Elbow for an arm from shoulder s to hand h, in figure space facing +x. Of the two IK
 * solutions, take the one that hangs DOWN and BACK: elbows fold toward the body and the
 * floor, never up and out in a hoop.
 */
export function elbow(s: Vec, h: Vec, l1: number, l2: number): Vec {
  const a = joint(s, h, l1, l2, 1), b = joint(s, h, l1, l2, -1);
  const score = (e: Vec) => (e[1] - s[1]) - 0.8 * (e[0] - s[0]);
  return score(a) >= score(b) ? a : b;
}

export const SKIN = '#ffd9c2', BLUSH = '#f4a39b', HAIR = '#4e4440', HAIR_HI = '#a59c96';
const CARDIGAN = '#efd391', PLAID = '#bcc6dc', PLAID_LINE = '#8a9bc8', BAND = '#d9654a', MOUTH = '#9a4038';

export interface Pose {
  pitch: number;          // head pitch, degrees (+ looks down)
  lean: number;           // torso tilt, degrees (+ forward)
  handN: Vec; handF: Vec; // hand targets in figure space
  shake?: number;         // laughing: 0..1 shoulder bounce
  smile?: number;         // 0 neutral, 0.5 smile, 1 open laugh
  happy?: number;         // 0 open eyes … 1 closed happy eyes (^ ^)
  /** standing/walking: legs from gait(), relative to the hip (origin). Omit to sit. */
  legs?: { feet: { ankle: Vec; knee: Vec; pitch: number }[]; front: number };
}

/** plaid and knit fills, made once per drawing */
function fills(svg: SVGSVGElement) {
  if (svg.querySelector('#plaid')) return;
  const defs = svg.querySelector('defs') ?? el('defs', {}, svg);
  const pl = el('pattern', { id: 'plaid', width: 7, height: 7, patternUnits: 'userSpaceOnUse' }, defs);
  el('rect', { width: 7, height: 7, fill: PLAID }, pl);
  el('path', { d: 'M0 2 L7 2 M0 2.9 L7 2.9 M2 0 L2 7 M2.9 0 L2.9 7', stroke: PLAID_LINE, 'stroke-width': 0.42, fill: 'none' }, pl);
  el('path', { d: 'M0 5.4 L7 5.4 M5.4 0 L5.4 7', stroke: '#eef1f8', 'stroke-width': 0.5, fill: 'none' }, pl);
  const kn = el('pattern', { id: 'knit', width: 3.2, height: 3.6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(8)' }, defs);
  el('rect', { width: 3.2, height: 3.6, fill: CARDIGAN }, kn);
  el('path', { d: 'M0.8 0.6 l0 0.9 M2.4 2.4 l0 0.9', stroke: '#c9a25a', 'stroke-width': 0.38, 'stroke-linecap': 'round' }, kn);
}

/** chunky white sneaker at the ankle */
function sneaker(node: SVGPathElement, a: Pt) {
  node.setAttribute('d', `M${f(a[0] - 2.2)} ${f(a[1] - 1.6)} Q${f(a[0] + 1)} ${f(a[1] - 2.6)} ${f(a[0] + 3.6)} ${f(a[1] - 0.6)} Q${f(a[0] + 7.4)} ${f(a[1] - 0.2)} ${f(a[0] + 7.2)} ${f(a[1] + 1.6)} L${f(a[0] + 7)} ${f(a[1] + 2.6)} L${f(a[0] - 2.6)} ${f(a[1] + 2.6)} Q${f(a[0] - 3)} ${f(a[1])} ${f(a[0] - 2.2)} ${f(a[1] - 1.6)}Z`);
}
type Pt = readonly number[];

export function createSitter(parent: Element, who: 'boy' | 'girl', pw = 1.35) {
  const svg = (parent as SVGElement).ownerSVGElement as SVGSVGElement;
  fills(svg);
  const g = el('g', {}, parent);
  const girl = who === 'girl';
  const top = girl ? 'url(#knit)' : 'url(#plaid)';
  const lw = pw * 0.85;                                     // a touch lighter than the scenery pen
  const longHair = paint(g, HAIR, lw);                     // her hair falls behind the body
  const farArm = solid(limb(g, girl ? 4.2 : 4.0, lw), top);
  const farHand = paint(g, SKIN, lw);
  const farLeg = girl ? solid(limb(g, 3.6, lw), SKIN) : limb(g, 4.8, lw);
  const farSock = girl ? limb(g, 4.3, lw * 0.8) : null;
  const farShoe = shape(g, lw);
  const torso = paint(g, top, lw);
  const tee = shape(g, lw * 0.8);                          // white tee / turtleneck at the chest
  const trim = pen(g, lw * 0.6);
  const nearLeg = girl ? solid(limb(g, 3.6, lw), SKIN) : limb(g, 4.8, lw);
  const nearSock = girl ? limb(g, 4.3, lw * 0.8) : null;
  const ribs = pen(g, lw * 0.35);
  ribs.setAttribute('opacity', '0.45');
  const nearShoe = shape(g, lw);
  const soles = pen(g, lw * 0.5);
  const skirt = girl ? paint(g, 'url(#plaid)', lw) : null;
  const neck = paint(g, SKIN, lw);
  const headG = el('g', {}, g);
  const head = paint(headG, SKIN, lw);
  const ear = paint(headG, SKIN, lw * 0.8);
  const blush = el('ellipse', { rx: 1.7, ry: 1.0, fill: BLUSH, opacity: 0.85 }, headG);
  const eye = el('path', { fill: '#2a2321', stroke: '#2a2321', 'stroke-width': 0, 'stroke-linecap': 'round' }, headG);
  const brow = pen(headG, lw * 0.7);
  const nose = pen(headG, lw * 0.6);
  const mouth = el('path', { fill: 'none', stroke: '#2a2321', 'stroke-width': lw * 0.7, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }, headG);
  const hair = paint(headG, HAIR, lw);
  const hi = el('path', { fill: 'none', stroke: HAIR_HI, 'stroke-width': lw * 0.7, 'stroke-linecap': 'round' }, headG);
  const band = girl ? paint(headG, BAND, lw * 0.8) : null;
  const prop = el('g', {}, g);
  const nearArm = solid(limb(g, girl ? 4.2 : 4.0, lw), top);
  const cuff = pen(g, lw * 0.6);
  const nearHand = paint(g, SKIN, lw);
  const breathe = spring(10, 4), hairS = spring(30, 3.2), pitchS = spring(26, 7.5), smileS = spring(40, 9), happyS = spring(40, 9);
  let pitch0: number | null = null;

  // face parts in head space (head centre ~ (1.6, -8.6), facing +x)
  const HC: Vec = [1.6, -8.6], HRX = 7.0, HRY = 8.0;
  head.setAttribute('d', oval(HC[0], HC[1], HRX, HRY));
  ear.setAttribute('d', oval(-0.4, -7.4, 1.5, 2.1));
  blush.setAttribute('cx', '5.0'); blush.setAttribute('cy', '-5.4');
  nose.setAttribute('d', 'M8.55 -7.2 q0.9 0.8 0.05 1.4');
  if (girl) {
    hair.setAttribute('d', 'M-5.8 -2.4 Q-7.6 -9.4 -4.8 -14.2 Q0.6 -18.6 6.4 -15.6 Q9.4 -13.6 9.0 -10.6 Q7.4 -12.4 6.6 -10.2 Q5.6 -12.2 4.4 -10.2 Q3.6 -12.4 1.6 -11.6 Q0.4 -9.4 0.8 -6.4 Q-0.6 -4.2 -2.4 -3.8 Q-4 -1.8 -5.8 -2.4Z');
    hi.setAttribute('d', 'M-1.6 -15.2 q1.6 -0.8 3.2 -0.6 M-3.4 -12.8 q0.6 -1 1.4 -1.4');
    // red bow headband: band over the crown, knot with two loops on top
    band!.setAttribute('d', 'M-2.6 -15.6 Q2.4 -18.2 7.2 -15 L6.6 -13.8 Q2.2 -16.6 -2.2 -14.2Z M1.4 -16.9 Q-1.4 -21.4 -3.6 -19.6 Q-2.2 -17.6 0.6 -16.6Z M1.8 -17 Q3 -21.8 5.8 -20.6 Q4.6 -18.4 2.6 -16.6Z');
  } else {
    hair.setAttribute('d', 'M-5.4 -4.4 Q-7.6 -10.6 -4.2 -15.2 Q1.2 -19 7 -15.8 Q10 -13.8 9.4 -10.4 Q8.4 -11.6 7.4 -10.6 Q6.6 -12.6 5.2 -11 Q4 -12.8 2.4 -11.4 Q1.2 -9.4 1.2 -7 Q-0.2 -5.6 -1.6 -6.2 Q-3 -4 -5.4 -4.4Z');
    hi.setAttribute('d', 'M0.2 -16.6 q1.6 -0.6 3 -0.2 M1 -15.4 q1.2 -0.4 2.2 -0.1 M-4 -12 q0.4 -1.2 1.2 -1.8');
  }

  return {
    g, prop,
    draw(t: number, dt: number, p: Pose) {
      if (pitch0 === null) { pitch0 = p.pitch; pitchS.x = p.pitch; smileS.x = p.smile ?? 0; happyS.x = p.happy ?? 0; }
      const b = breathe.step(Math.sin(t * 1.6) * 0.4, dt);
      const shake = p.shake ?? 0;
      const bounce = shake * Math.abs(Math.sin(t * 2 * Math.PI * 4.2)) * 1.6;
      const pit = pitchS.step(p.pitch, dt);
      const sm = clamp(smileS.step(p.smile ?? 0, dt), 0, 1), hp = clamp(happyS.step(p.happy ?? 0, dt), 0, 1);

      // ---- legs
      let H: Vec = [0, -2];
      let KF: Vec = [16.2, -1.2], AF: Vec = [16.8, SEAT - 3.2];
      let KN: Vec = [17.6, -1.6], AN: Vec = [18.8, SEAT - 3.2];
      if (p.legs) {
        // walking: the leading foot is the near leg, so it draws over the trailing one
        const fr = p.legs.feet[p.legs.front], bk = p.legs.feet[1 - p.legs.front];
        H = [0, 0]; KN = fr.knee; AN = fr.ankle; KF = bk.knee; AF = bk.ankle;
      }
      farLeg.draw([H, KF, AF], [0.2, 0.5]); sneaker(farShoe, AF);
      nearLeg.draw([H, KN, AN], [0.2, 0.5]); sneaker(nearShoe, AN);
      const mid = (k: Vec, a: Vec, u: number): Vec => [lerp(k[0], a[0], u), lerp(k[1], a[1], u)];
      if (girl) {
        farSock!.draw([mid(KF, AF, 0.42), AF], [0.1, 0.2]);
        nearSock!.draw([mid(KN, AN, 0.42), AN], [0.1, 0.2]);
        const r0 = mid(KN, AN, 0.5);
        ribs.setAttribute('d', [0, 1].map((i) => `M${f(r0[0] - 0.5 + i * 1.1)} ${f(r0[1])} l0.1 ${f(AN[1] - r0[1] - 1.6)}`).join(' '));
        if (p.legs) {
          const fx = Math.max(9.6, KN[0] + 3.4), bx = Math.min(-8.4, KF[0] - 3.2);
          skirt!.setAttribute('d', `M-6.4 -6.4 L${f(bx)} 10.6 Q${f((bx + fx) / 2)} 12.6 ${f(fx)} 10.4 L6.8 -6.6 Q0 -7.4 -6.4 -6.4Z`);
        } else skirt!.setAttribute('d', 'M-6.6 -5.6 L-7 1.8 Q3 4.6 12.8 3.2 L13.4 -3.4 Q4 -6.6 -1 -6.8Z');
      } else {
        ribs.setAttribute('d', `M${f(AN[0] - 1.8)} ${f(AN[1] - 2.2)} l3.6 -0.3`);  // trouser cuff
      }
      soles.setAttribute('d', `M${f(AN[0] - 2.6)} ${f(AN[1] + 1.4)} L${f(AN[0] + 7)} ${f(AN[1] + 1.4)} M${f(AN[0] + 1)} ${f(AN[1] - 1)} l1.2 0.6 M${f(AN[0] + 2.4)} ${f(AN[1] - 1.4)} l1.2 0.6`);

      // ---- torso
      const Sh = add(rot([0, -29 - b * 0.5], p.lean), [0, -bounce]);
      const back: Vec = add(Sh, rot([-6.6, 2.4], p.lean)), front: Vec = add(Sh, rot([5.8, 1.6], p.lean));
      const waistF: Vec = girl ? [7.0, -6.6] : [7.6, -1.4];
      torso.setAttribute('d', `M-7 ${girl ? -5.2 : 0.6} Q${f(back[0] - 3)} ${f(back[1] / 2)} ${pt(back)} Q${f(Sh[0])} ${f(Sh[1] - 2.8)} ${pt(front)} Q${f(front[0] + 2.6)} ${f(front[1] + 10)} ${pt(waistF)} L${f(waistF[0] - 1)} ${f(waistF[1] + 2)} Q0 ${girl ? -3.2 : 2.6} -7 ${girl ? -3.2 : 1.6}Z`);
      // white tee down his open shirt / her turtleneck
      const tA = add(front, rot([-2.8, -1.2], p.lean)), tB = add(front, rot([0.6, -0.6], p.lean));
      if (girl) tee.setAttribute('d', `M${pt(add(tA, [0.4, -1.6]))} L${pt(add(tB, [0, -1.4]))} L${pt(add(tB, [0.4, 3.4]))} L${pt(add(tA, [-0.4, 2.8]))}Z`);
      else tee.setAttribute('d', `M${pt(tA)} L${pt(tB)} Q${f(front[0] + 1.6)} ${f(front[1] + 12)} 6.4 -1.6 L4.8 -1.4 Q${f(front[0] - 1.4)} ${f(front[1] + 12)} ${pt(tA)}Z`);
      trim.setAttribute('d', girl
        ? `M${f(waistF[0] - 1.2)} ${f(waistF[1] + 0.4)} Q0 -4.6 -6.8 -4.2 M${pt(add(front, rot([-0.6, 4], p.lean)))} L${pt(add(front, rot([0.2, 9], p.lean)))}`
        : `M${pt(add(front, rot([-3.2, 3], p.lean)))} Q${f(front[0] - 2)} ${f(front[1] + 12)} 4.4 -1.4`);
      const nk: Vec = add(Sh, rot([0.6, -1.2], p.lean));
      neck.setAttribute('d', `M${f(nk[0] - 1.8)} ${f(nk[1] + 1)} L${f(nk[0] - 1.6)} ${f(nk[1] - 2.8)} L${f(nk[0] + 1.8)} ${f(nk[1] - 2.8)} L${f(nk[0] + 2)} ${f(nk[1] + 1.2)}Z`);
      const hAng = pit + p.lean * 0.4;
      headG.setAttribute('transform', `translate(${pt(nk)}) rotate(${f(hAng)} 0 -2)`);

      // ---- face: eye open (dot) or happy (arc), mouth neutral → smile → open laugh
      const ex = 5.4, ey = -8.4;
      eye.setAttribute('d', hp > 0.5
        ? `M${f(ex - 1.1)} ${f(ey + 0.3)} Q${f(ex)} ${f(ey - 1.1)} ${f(ex + 1.1)} ${f(ey + 0.3)}`
        : oval(ex, ey, 0.7, 1.05));
      eye.setAttribute('fill', hp > 0.5 ? 'none' : '#2a2321');
      eye.setAttribute('stroke-width', hp > 0.5 ? String(lw * 0.75) : '0');
      brow.setAttribute('d', `M${f(ex - 1.4)} ${f(ey - 2.6 - sm * 0.4)} q1.4 -0.6 2.6 0`);
      const mx = 6.6, my = -3.6;
      if (sm > 0.75) {
        mouth.setAttribute('d', `M${f(mx - 1.2)} ${f(my - 0.4)} Q${f(mx + 0.2)} ${f(my + 2.4)} ${f(mx + 1.6)} ${f(my - 0.6)}Z`);
        mouth.setAttribute('fill', MOUTH);
      } else {
        mouth.setAttribute('d', `M${f(mx - 1.1 - sm * 0.3)} ${f(my - sm * 0.5)} Q${f(mx + 0.2)} ${f(my + 0.2 + sm * 2.6)} ${f(mx + 1.4 + sm * 0.3)} ${f(my - 0.2 - sm * 1.2)}`);
        mouth.setAttribute('fill', 'none');
      }

      // ---- her long wavy hair, falling behind the shoulders, swaying on a spring
      if (girl) {
        const sw = hairS.step(-(pit - pitch0) * 0.1 - bounce * 1.6 + Math.sin(t * 1.3) * 0.3, dt);
        const H2S = (x: number, y: number): Vec => add(nk, rot([x, y], hAng));
        const r0 = H2S(-5.6, -13.6), r1 = H2S(0.6, -4);
        const tip: Vec = add(back, [-1.6 + sw * 0.8, 9]);
        longHair.setAttribute('d', `M${pt(r0)} Q${f(r0[0] - 4.6)} ${f(r0[1] + 6)} ${f(back[0] - 3.2 + sw * 0.3)} ${f(back[1])} Q${f(back[0] - 4.6 + sw * 0.5)} ${f(back[1] + 4)} ${f(tip[0] - 1.4)} ${f(tip[1] - 1)} Q${f(tip[0])} ${f(tip[1] + 1.4)} ${f(tip[0] + 1.6)} ${f(tip[1])} Q${f(back[0] + 0.6)} ${f(back[1] + 3)} ${f(back[0] + 1.6)} ${f(back[1] - 1)} Q${f(r1[0] - 2)} ${f(r1[1] + 1)} ${pt(r1)}Z`);
      } else longHair.setAttribute('d', '');

      // ---- arms by two-bone IK
      const shF: Vec = add(Sh, rot([-0.6, 2.4], p.lean)), shN: Vec = add(Sh, rot([0.8, 2.8], p.lean));
      const reach = (s: Vec, h: Vec): Vec => { const d = Math.hypot(h[0] - s[0], h[1] - s[1]); return d > 26.6 ? add(s, [(h[0] - s[0]) * 26.6 / d, (h[1] - s[1]) * 26.6 / d]) : h; };
      const hF = reach(shF, add(p.handF, [0, -bounce * 0.6])), hN = reach(shN, add(p.handN, [0, -bounce * 0.6]));
      farArm.draw([shF, elbow(shF, hF, 13.6, 13.4), hF], [0.2, 0.4]);
      nearArm.draw([shN, elbow(shN, hN, 13.6, 13.4), hN], [0.2, 0.4]);
      farHand.setAttribute('d', oval(hF[0], hF[1], 2, 1.7));
      nearHand.setAttribute('d', oval(hN[0], hN[1], 2, 1.7));
      const cd = [hN[0] - shN[0], hN[1] - shN[1]], cl = Math.hypot(cd[0], cd[1]) || 1;
      const c0: Vec = [hN[0] - cd[0] / cl * 2.8, hN[1] - cd[1] / cl * 2.8];
      cuff.setAttribute('d', `M${f(c0[0] - cd[1] / cl * 2)} ${f(c0[1] + cd[0] / cl * 2)} L${f(c0[0] + cd[1] / cl * 2)} ${f(c0[1] - cd[0] / cl * 2)}`);
    },
  };
}

export const clamp01 = (x: number) => clamp(x, 0, 1);
void PAPER;
