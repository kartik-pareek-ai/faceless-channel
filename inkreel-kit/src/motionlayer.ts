// motionlayer.ts — a small additive 2D motion layer drawn on top of every scene.
// Stickman-Studio (MIT, Atharv Hatwar) inspired: ink stickman with walk/hand
// motion, swaying tree, ticking watch, subtle backdrop. Drawn as ink on paper.
import { el, pen, shape, f, PAPER } from '../lib/ink.ts';
import { smooth, wobble } from '../lib/motion.ts';

const INK = '#1c1c1c';
const W = 1080, H = 1920;

export interface MotionLayer { update(t: number, dt: number): void; group: SVGGElement }

export function createMotionLayer(parent: Element): MotionLayer {
  const g = el('g', { opacity: '0.55' }, parent) as SVGGElement;

  // --- swaying tree (bottom-left) ---
  const tree = el('g', {}, g) as SVGGElement;
  const trunk = pen(tree, 2.2); trunk.setAttribute('stroke', INK);
  trunk.setAttribute('d', `M 90 ${H-60} L 90 ${H-150}`);
  const branches: SVGPathElement[] = [];
  for (let i = 0; i < 5; i++) {
    const b = pen(tree, 1.4); b.setAttribute('stroke', INK);
    branches.push(b);
  }

  // --- ticking watch (top-right) ---
  const watchG = el('g', {}, g) as SVGGElement;
  const wcx = W - 110, wcy = 260;
  const wface = shape(watchG, 1.6); wface.setAttribute('stroke', INK); wface.setAttribute('fill', 'none');
  wface.setAttribute('d', `M ${wcx-26} ${wcy} A 26 26 0 1 0 ${wcx+26} ${wcy} A 26 26 0 1 0 ${wcx-26} ${wcy}Z`);
  const whour = pen(watchG, 2.0); whour.setAttribute('stroke', INK);
  const wmin = pen(watchG, 1.2); wmin.setAttribute('stroke', INK);

  // --- ink stickman (bottom-right), walks in place ---
  const man = el('g', {}, g) as SVGGElement;
  const head = shape(man, 1.4); head.setAttribute('stroke', INK); head.setAttribute('fill', 'none');
  head.setAttribute('d', `M 0 -16 A 10 10 0 1 0 0.01 -16 Z`);
  const body = pen(man, 2.0); body.setAttribute('stroke', INK);
  const armL = pen(man, 1.6); armL.setAttribute('stroke', INK);
  const armR = pen(man, 1.6); armR.setAttribute('stroke', INK);
  const legL = pen(man, 1.8); legL.setAttribute('stroke', INK);
  const legR = pen(man, 1.8); legR.setAttribute('stroke', INK);

  const baseX = 930, baseY = H - 90;

  function update(t: number, _dt: number) {
    // tree sway
    const sway = wobble(t, 1) * 3;
    tree.setAttribute('transform', `rotate(${f(sway)} 90 ${H-150})`);
    let i = 0;
    for (const b of branches) {
      const ang = -60 + i * 30 + sway * 0.6;
      const len = 26 + (i % 3) * 6;
      const x2 = 90 + Math.cos(ang * Math.PI / 180) * len;
      const y2 = (H - 150) + Math.sin(ang * Math.PI / 180) * len;
      b.setAttribute('d', `M 90 ${H-150} L ${f(x2)} ${f(y2)}`);
      i++;
    }

    // watch hands
    const ha = (t * 0.4) % (Math.PI * 2);
    const ma = (t * 2.2) % (Math.PI * 2);
    whour.setAttribute('d', `M ${wcx} ${wcy} L ${f(wcx + Math.cos(ha) * 12)} ${f(wcy + Math.sin(ha) * 12)}`);
    wmin.setAttribute('d', `M ${wcx} ${wcy} L ${f(wcx + Math.cos(ma) * 18)} ${f(wcy + Math.sin(ma) * 18)}`);

    // stickman walk cycle
    const phase = (t * 1.6) % (Math.PI * 2);
    const bob = Math.sin(phase * 2) * 2;
    const armSwing = Math.sin(phase) * 22;
    const legSwing = Math.sin(phase) * 26;
    man.setAttribute('transform', `translate(${baseX} ${baseY + bob})`);
    head.setAttribute('transform', `translate(0 ${-62})`);
    body.setAttribute('d', `M 0 -52 L 0 -20`);
    armL.setAttribute('d', `M 0 -46 L ${f(-14 - Math.sin(phase) * 6)} ${f(-30 + armSwing * 0.4)}`);
    armR.setAttribute('d', `M 0 -46 L ${f(14 + Math.sin(phase) * 6)} ${f(-30 - armSwing * 0.4)}`);
    legL.setAttribute('d', `M 0 -20 L ${f(-8 - legSwing * 0.3)} ${f(0 - Math.abs(legSwing) * 0.15)} L ${f(-10 + Math.sin(phase + Math.PI) * 8)} 14`);
    legR.setAttribute('d', `M 0 -20 L ${f(8 + legSwing * 0.3)} ${f(0 - Math.abs(Math.sin(phase + Math.PI)) * 4)} L ${f(10 - Math.sin(phase) * 8)} 14`);
  }

  return { group: g, update };
}
PY