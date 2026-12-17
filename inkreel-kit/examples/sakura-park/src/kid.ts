// A first-grader in a yellow school cap, sitting on the mat with his back to the
// cherry trunk, knees up, a picture book open on them. Drawn in his own space:
// origin where he sits on the ground, facing +x, figure units.
import { el, pen, shape, blot, paint, limb, shoe, joint, f, pt, PAPER, type Vec } from '../lib/ink.ts';
import { spring, ease, lerp, clamp } from '../lib/motion.ts';
import { oval } from './bg.ts';

export const KPEN = 0.7;
const RAD = Math.PI / 180;
const add = (a: Vec, b: Vec): Vec => [a[0] + b[0], a[1] + b[1]];
const mul = (a: Vec, k: number): Vec => [a[0] * k, a[1] * k];
const L2 = (a: Vec, b: Vec, t: number): Vec => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)];

export interface KidCue {
  pitch: number;   // head pitch, degrees (+ looks down)
  show: number;    // 0 reading … 1 book turned to show the dog
  turn: number;    // -1 no page turn, else 0..1 progress
  page: number;    // which spread is open (picks the drawings)
  tap: number;     // 0..1 toe tap
}

export function createKid(parent: Element, stripes: string) {
  const g = el('g', {}, parent);
  const farArm = limb(g, 3.3, KPEN);
  const farHand = shape(g, KPEN);
  const legsFar = limb(g, 4.0, KPEN), shoeFar = blot(g);
  const shirt = el('path', { fill: stripes, stroke: 'currentColor', 'stroke-width': KPEN, 'stroke-linejoin': 'round' }, g);
  const legsNear = limb(g, 4.0, KPEN), shoeNear = blot(g);
  const shorts = paint(g, '#33465e', KPEN);
  const sock = pen(g, KPEN * 0.6);
  const neck = pen(g, KPEN);
  const headG = el('g', {}, g);
  const head = el('ellipse', { cx: 1.4, cy: -7.6, rx: 6, ry: 6.6, fill: PAPER, stroke: 'currentColor', 'stroke-width': KPEN }, headG);
  const hair = blot(headG);
  const ear = pen(headG, KPEN * 0.7);
  const cap = paint(headG, '#e9c34a', KPEN * 0.9);
  const capLine = pen(headG, KPEN * 0.5);
  // book
  const bookG = el('g', {}, g);
  const halves = [0, 1].map(() => ({ cover: paint(bookG, '#b3412d', KPEN * 0.9), page: shape(bookG, KPEN * 0.8), ink: pen(bookG, KPEN * 0.45), art: paint(bookG, '#e9c34a', KPEN * 0.45) }));
  const flip = { page: shape(bookG, KPEN * 0.8), curl: pen(bookG, KPEN * 0.45) };
  const nearArm = limb(g, 3.3, KPEN);
  const nearHand = shape(g, KPEN);

  const breatheS = spring(8, 3);
  let breathe = 0;

  return {
    g,
    /** scene-independent: where the book's open pages are, in kid space (for a petal to land on). */
    bookPoint: [9, -22] as Vec,
    draw(t: number, dt: number, c: KidCue) {
      breathe = breatheS.step(Math.sin(t * 1.7) * 0.35, dt);
      const show = ease(clamp(c.show, 0, 1));

      // ---- legs: knees up, feet flat on the mat, a toe tap now and then
      const H: Vec = [0, -3.5];
      const sway = Math.sin(t * 0.9) * 0.35;
      const K1: Vec = [10.5 + sway, -14 - show * 0.6], A1: Vec = [18.2, -1.6];
      const K2: Vec = [11.6 + sway * 0.6, -13.2], A2: Vec = [20.2, -1.6];
      legsFar.draw([H, K2, A2], [0.2, 0.5]); shoe(shoeFar, A2, 0);
      legsNear.draw([H, K1, A1], [0.2, 0.5]); shoe(shoeNear, A1, -14 * c.tap);
      sock.setAttribute('d', `M${f(A1[0] - 2.1)} ${f(A1[1] - 2.6)} L${f(A1[0] + 2.2)} ${f(A1[1] - 3)}`);
      const d: Vec = [(K1[0] - H[0]) / 14.8, (K1[1] - H[1]) / 14.8], n: Vec = [-d[1], d[0]];
      const hs = add(H, mul(d, 8.6));
      shorts.setAttribute('d', `M-6.6 -4.8 L-6.8 -0.2 L1 -0.4 L${pt(add(hs, mul(n, 2.7)))} L${pt(add(hs, mul(n, -2.6)))} L2.6 -6.4Z`);

      // ---- torso leans back on the trunk; toward the dog when showing
      const Sh: Vec = [-4.4 + show * 2.6, -23.4 - breathe + show * 0.4];
      shirt.setAttribute('d', `M-6.6 -4 Q-7.8 -14 ${f(Sh[0] - 3.2)} ${f(Sh[1] + 1.2)} Q${f(Sh[0])} ${f(Sh[1] - 2.4)} ${f(Sh[0] + 3.6)} ${f(Sh[1] + 1.2)} Q${f(Sh[0] + 6)} ${f(Sh[1] + 8)} 4.6 -8 L4 -4Z`);
      const nk: Vec = [Sh[0] + 0.8, Sh[1] - 1];
      neck.setAttribute('d', `M${f(nk[0] - 1.6)} ${f(nk[1] + 0.6)} l0.2 -2.4 M${f(nk[0] + 1.6)} ${f(nk[1] + 0.8)} l0.1 -2.4`);
      headG.setAttribute('transform', `translate(${pt(nk)}) rotate(${f(c.pitch)} 0 -2)`);
      hair.setAttribute('d', 'M-4.6 -3.2 Q-6.4 -7 -5 -11 L-0.6 -11.4 Q-3.6 -8 -2.6 -3.6 Q-3.6 -2.6 -4.6 -3.2Z');
      ear.setAttribute('d', 'M-0.6 -9.2 Q1.4 -8.6 0.8 -6.6 Q0.4 -5.6 -0.8 -5.8');
      cap.setAttribute('d', 'M-5.8 -9.4 Q-5.6 -15.6 1.2 -15.8 Q7.6 -15.4 7.4 -10 L12.4 -9.2 Q12.6 -8.2 11.4 -8.1 L6.8 -8.6 Q0.6 -10.8 -5.8 -9.4Z');
      capLine.setAttribute('d', 'M-5.4 -10.6 Q0.6 -12 7.2 -10.4 M1.2 -15.8 l0 -0.9');

      // ---- the book: a hinge in 3-D, cheated toward camera so we see the spread
      const ac = lerp(120, 18, show) * RAD;
      const B: Vec = [11.2 + show * 2.6 + Math.sin(t * 0.7) * 0.15, -12.6 - show * 4.4 - breathe * 0.4];
      const V: Vec = L2([-2.4, -10], [0.6, -10.4], show);
      const w = 7.6;
      const E = (a: number): Vec => [w * Math.cos(a), w * Math.sin(a) * 0.3];
      const M = (e: Vec, u: number, v: number): Vec => add(add(B, mul(V, v)), mul(e, u));
      const quad = (e: Vec, k = 1, v0 = 0, v1 = 1, bulge = 0.9) => {
        const a = M(e, 0, v0), b = M(e, k, v0), cc = M(e, k, v1), dd = M(e, 0, v1);
        const mid = M(e, k * 0.5, v1 + 0.04 * bulge);
        return `M${pt(a)} L${pt(b)} L${pt(cc)} Q${pt(mid)} ${pt(dd)}Z`;
      };
      const al = [ac - 64 * RAD, ac + 64 * RAD];
      const order = Math.sin(al[0]) < Math.sin(al[1]) ? [0, 1] : [1, 0];
      order.forEach((idx, k) => {
        const h = halves[k], a = al[idx], e = E(a);
        const normal = idx === 0 ? a + Math.PI / 2 : a - Math.PI / 2;
        const pagesVisible = Math.sin(normal) > -0.05;
        h.cover.setAttribute('d', quad(e, 1.05, -0.03, 1.03, 0.4));
        h.page.setAttribute('d', pagesVisible ? quad(e, 0.97, 0.03, 0.97) : '');
        // page drawings: text lines on one side, a little picture on the other
        if (!pagesVisible) { h.ink.setAttribute('d', ''); h.art.setAttribute('d', ''); return; }
        const lines: string[] = [];
        const pic = (c.page + idx) % 2 === 0;
        if (pic) {
          // a hill, a sun and (on alternate spreads) a dog's head
          lines.push(`M${pt(M(e, 0.12, 0.22))} Q${pt(M(e, 0.45, 0.52))} ${pt(M(e, 0.88, 0.3))}`);
          const sc = M(e, 0.7, 0.74);
          h.art.setAttribute('d', oval(sc[0], sc[1], Math.max(0.5, Math.abs(e[0]) * 0.11), 1.1));
          if (c.page % 3 === 1) lines.push(`M${pt(M(e, 0.28, 0.42))} l0.8 -1.6 l0.8 1.2 l0.8 -1.2 l0.6 1.6`);
        } else {
          h.art.setAttribute('d', '');
          for (let i = 0; i < 5; i++) { const v = 0.78 - i * 0.12; lines.push(`M${pt(M(e, 0.16, v))} L${pt(M(e, i === 4 ? 0.52 : 0.84, v))}`); }
        }
        h.ink.setAttribute('d', lines.join(' '));
      });

      // ---- the page being turned: its loose corner leads, so it curls
      let pageTip: Vec | null = null;
      if (c.turn >= 0) {
        const u = ease(c.turn);
        const a0 = lerp(al[0], al[1], u), aTop = a0 + Math.sin(Math.PI * u) * 0.5;
        const e0 = E(a0), eT = E(Math.min(aTop, al[1]));
        const p0 = M(e0, 0.03, 0.03), p1 = M(e0, 0.97, 0.03), p2 = M(eT, 0.95, 0.97), p3 = M(eT, 0.03, 0.97);
        const bow = M(E(a0 + 0.25 * Math.sin(Math.PI * u)), 1.12, 0.5);
        flip.page.setAttribute('d', `M${pt(p0)} L${pt(p1)} Q${pt(bow)} ${pt(p2)} L${pt(p3)}Z`);
        flip.curl.setAttribute('d', `M${pt(L2(p1, p2, 0.15))} Q${pt(L2(bow, p0, 0.35))} ${pt(L2(p1, p2, 0.8))}`);
        pageTip = L2(p1, bow, 0.6);
      } else { flip.page.setAttribute('d', ''); flip.curl.setAttribute('d', ''); }

      // ---- arms: far hand on the kid-side corner, near hand on the far corner (or the turning page)
      const cornerFar = M(E(al[1]), 0.92, 0.12), cornerNear = M(E(al[0]), 0.9, 0.1);
      const shF: Vec = [Sh[0] + 0.6, Sh[1] + 2], shN: Vec = [Sh[0] + 1.6, Sh[1] + 2.4];
      let handN = cornerNear;
      if (pageTip && c.turn >= 0) { const k = Math.sin(Math.PI * clamp(c.turn * 1.15 - 0.05, 0, 1)); handN = L2(cornerNear, pageTip, k); }
      const reach = (s: Vec, h: Vec): Vec => { const dd = Math.hypot(h[0] - s[0], h[1] - s[1]); return dd > 18.6 ? add(s, mul([h[0] - s[0], h[1] - s[1]], 18.6 / dd)) : h; };
      const hF = reach(shF, cornerFar), hN = reach(shN, handN);
      farArm.draw([shF, joint(shF, hF, 9.6, 9.6, -1), hF], [0.2, 0.4]);
      nearArm.draw([shN, joint(shN, hN, 9.6, 9.6, -1), hN], [0.2, 0.4]);
      farHand.setAttribute('d', oval(hF[0], hF[1], 1.9, 1.6));
      nearHand.setAttribute('d', oval(hN[0], hN[1], 1.9, 1.6));
      this.bookPoint = M(E(al[1]), 0.5, 0.55);
    },
  };
}
