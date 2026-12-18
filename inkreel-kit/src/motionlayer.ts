// motionlayer.ts — additive 2D motion layer for inkreel (live path).
// Stickman-Studio (MIT, Atharv Hatwar) inspired: ink stickman with multiple
// choreographies (stand, walk, sit, wave, read, point, talk), camera pan/zoom,
// procedural objects (tree, watch, book, desk, chair, lamp, cup, plant) and a
// backdrop (ground + drifting clouds). Drawn as ink on paper on top of scenes.
import { el, pen, shape, f } from '../lib/ink.ts';
import { smooth, wobble, clamp } from '../lib/motion.ts';

const INK = '#1c1c1c';
const W = 1080, H = 1920;

export interface MotionLayer { update(t: number, dt: number): void; group: SVGGElement }

// ---- choreography: cycles of poses over time ----
const POSES = ['stand', 'walk', 'stand', 'wave', 'read', 'point', 'talk', 'sit'] as const;
type Pose = typeof POSES[number];

function poseAt(t: number, speed = 0.5): Pose {
  const i = Math.floor(t * speed) % POSES.length;
  return POSES[(i + POSES.length) % POSES.length];
}

// ---- helpers to draw a stickman in a group, pose-driven ----
function drawStickman(g: SVGGElement, cx: number, cy: number, scale: number, pose: Pose, t: number) {
  // clear
  while (g.firstChild) g.removeChild(g.firstChild);
  const s = scale;
  const phase = (t * 1.6) % (Math.PI * 2);
  const bob = (pose === 'walk') ? Math.sin(phase * 2) * 2 * s : 0;
  const y = cy + bob;
  // head
  const head = shape(g, 1.2); head.setAttribute('stroke', INK); head.setAttribute('fill', 'none');
  head.setAttribute('d', `M ${f(cx)} ${f(y - 16*s)} A ${f(9*s)} ${f(9*s)} 0 1 0 ${f(cx+0.01)} ${f(y - 16*s)} Z`);
  // body
  const body = pen(g, 1.6); body.setAttribute('stroke', INK);
  body.setAttribute('d', `M ${f(cx)} ${f(y - 7*s)} L ${f(cx)} ${f(y + 12*s)}`);
  // arms
  let la = -30, ra = 30;
  if (pose === 'wave') { ra = -60 + Math.sin(t*3)*20; la = 20; }
  if (pose === 'read') { la = -20; ra = 20; }
  if (pose === 'point') { ra = -40; la = 10; }
  if (pose === 'talk') { la = -10 + Math.sin(t*4)*8; ra = 10 - Math.sin(t*4)*8; }
  if (pose === 'walk') { la = -20 + Math.sin(phase)*22; ra = 20 - Math.sin(phase)*22; }
  if (pose === 'sit') { la = 10; ra = -10; }
  const armL = pen(g, 1.3); armL.setAttribute('stroke', INK);
  armL.setAttribute('d', `M ${f(cx)} ${f(y - 5*s)} L ${f(cx - 12*s)} ${f(y + la*s/3)}`);
  const armR = pen(g, 1.3); armR.setAttribute('stroke', INK);
  armR.setAttribute('d', `M ${f(cx)} ${f(y - 5*s)} L ${f(cx + 12*s)} ${f(y + ra*s/3)}`);
  // legs
  let ll = 0, rl = 0;
  if (pose === 'walk') { ll = Math.sin(phase)*20; rl = -Math.sin(phase)*20; }
  if (pose === 'sit') { ll = 60; rl = 60; }
  const legL = pen(g, 1.5); legL.setAttribute('stroke', INK);
  legL.setAttribute('d', `M ${f(cx)} ${f(y + 12*s)} L ${f(cx - 6*s + ll*0.1*s)} ${f(y + 26*s + Math.abs(ll)*0.2*s)}`);
  const legR = pen(g, 1.5); legR.setAttribute('stroke', INK);
  legR.setAttribute('d', `M ${f(cx)} ${f(y + 12*s)} L ${f(cx + 6*s + rl*0.1*s)} ${f(y + 26*s + Math.abs(rl)*0.2*s)}`);
}

// ---- procedural objects ----
function drawTree(parent: SVGGElement, x: number, y: number, t: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const sway = wobble(t, 1) * 4;
  const trunk = pen(g, 2.0 * s); trunk.setAttribute('stroke', INK);
  trunk.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y - 50*s)}`);
  for (let i = 0; i < 6; i++) {
    const ang = -60 + i * 24 + sway;
    const len = 18 * s + (i % 2) * 6 * s;
    const x2 = x + Math.cos(ang * Math.PI / 180) * len;
    const y2 = y - 50 * s + Math.sin(ang * Math.PI / 180) * len;
    const b = pen(g, 1.2 * s); b.setAttribute('stroke', INK);
    b.setAttribute('d', `M ${f(x)} ${f(y - 50*s)} L ${f(x2)} ${f(y2)}`);
  }
  return g;
}

function drawWatch(parent: SVGGElement, cx: number, cy: number, t: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const r = 16 * s;
  const face = shape(g, 1.4); face.setAttribute('stroke', INK); face.setAttribute('fill', 'none');
  face.setAttribute('d', `M ${f(cx-r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx+r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx-r)} ${f(cy)}Z`);
  const ha = (t * 0.4) % (Math.PI * 2);
  const ma = (t * 2.2) % (Math.PI * 2);
  const h = pen(g, 1.6); h.setAttribute('stroke', INK);
  h.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ha)*r*0.5)} ${f(cy + Math.sin(ha)*r*0.5)}`);
  const m = pen(g, 1.0); m.setAttribute('stroke', INK);
  m.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ma)*r*0.85)} ${f(cy + Math.sin(ma)*r*0.85)}`);
  return g;
}

function drawBook(parent: SVGGElement, x: number, y: number, t: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const r = pen(g, 1.4); r.setAttribute('stroke', INK);
  r.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+40*s)} ${f(y)} L ${f(x+40*s)} ${f(y+28*s)} L ${f(x)} ${f(y+28*s)}Z`);
  // page lines
  for (let i = 0; i < 3; i++) {
    const l = pen(g, 0.8); l.setAttribute('stroke', INK);
    l.setAttribute('d', `M ${f(x+4*s)} ${f(y+6*s+i*7*s)} L ${f(x+36*s)} ${f(y+6*s+i*7*s)}`);
  }
  // subtle open/close
  g.setAttribute('transform', `rotate(${f(Math.sin(t*0.8)*3)} ${f(x+20*s)} ${f(y+14*s)})`);
  return g;
}

function drawChair(parent: SVGGElement, x: number, y: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const seat = pen(g, 1.6); seat.setAttribute('stroke', INK);
  seat.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+24*s)} ${f(y)} L ${f(x+24*s)} ${f(y+3*s)} L ${f(x)} ${f(y+3*s)}Z`);
  const back = pen(g, 1.6); back.setAttribute('stroke', INK);
  back.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-20*s)}`);
  const leg1 = pen(g, 1.4); leg1.setAttribute('stroke', INK);
  leg1.setAttribute('d', `M ${f(x+2*s)} ${f(y+3*s)} L ${f(x+2*s)} ${f(y+18*s)}`);
  const leg2 = pen(g, 1.4); leg2.setAttribute('stroke', INK);
  leg2.setAttribute('d', `M ${f(x+22*s)} ${f(y+3*s)} L ${f(x+22*s)} ${f(y+18*s)}`);
  return g;
}

function drawLamp(parent: SVGGElement, x: number, y: number, t: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const stand = pen(g, 1.4); stand.setAttribute('stroke', INK);
  stand.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-30*s)}`);
  const shade = pen(g, 1.4); shade.setAttribute('stroke', INK);
  shade.setAttribute('d', `M ${f(x-10*s)} ${f(y-30*s)} L ${f(x+10*s)} ${f(y-30*s)} L ${f(x+6*s)} ${f(y-22*s)} L ${f(x-6*s)} ${f(y-22*s)}Z`);
  // gentle sway
  g.setAttribute('transform', `rotate(${f(Math.sin(t*0.7)*2)} ${f(x)} ${f(y)})`);
  return g;
}

function drawCup(parent: SVGGElement, x: number, y: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const cup = pen(g, 1.4); cup.setAttribute('stroke', INK);
  cup.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+12*s)} ${f(y)} L ${f(x+10*s)} ${f(y+14*s)} L ${f(x+2*s)} ${f(y+14*s)}Z`);
  const handle = pen(g, 1.2); handle.setAttribute('stroke', INK);
  handle.setAttribute('d', `M ${f(x+12*s)} ${f(y+3*s)} Q ${f(x+18*s)} ${f(y+7*s)} ${f(x+12*s)} ${f(y+11*s)}`);
  return g;
}

function drawPlant(parent: SVGGElement, x: number, y: number, t: number, scale = 1) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const pot = pen(g, 1.4); pot.setAttribute('stroke', INK);
  pot.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+14*s)} ${f(y)} L ${f(x+12*s)} ${f(y+10*s)} L ${f(x+2*s)} ${f(y+10*s)}Z`);
  const sway = wobble(t, 0.8) * 3;
  const stem = pen(g, 1.2); stem.setAttribute('stroke', INK);
  stem.setAttribute('d', `M ${f(x+7*s)} ${f(y)} Q ${f(x+7*s+sway)} ${f(y-16*s)} ${f(x+7*s)} ${f(y-26*s)}`);
  const leaf = pen(g, 1.0); leaf.setAttribute('stroke', INK);
  leaf.setAttribute('d', `M ${f(x+7*s)} ${f(y-26*s)} Q ${f(x-2*s)} ${f(y-30*s)} ${f(x+7*s)} ${f(y-20*s)}`);
  return g;
}

export function createMotionLayer(parent: Element): MotionLayer {
  const g = el('g', { opacity: '0.6' }, parent) as SVGGElement;

  // backdrop: ground line + drifting clouds
  const ground = pen(g, 1.4); ground.setAttribute('stroke', INK);
  ground.setAttribute('d', `M 0 ${H-40} L ${W} ${H-40}`);
  const clouds: SVGGElement[] = [];
  for (let i = 0; i < 4; i++) {
    const c = el('g', {}, g) as SVGGElement;
    const p = pen(c, 1.0); p.setAttribute('stroke', INK);
    const cx = 120 + i * 260;
    const cy = 120 + (i % 2) * 40;
    p.setAttribute('d', `M ${f(cx-30)} ${f(cy)} Q ${f(cx)} ${f(cy-12)} ${f(cx+30)} ${f(cy)} Q ${f(cx+15)} ${f(cy+8)} ${f(cx-15)} ${f(cy+8)}Z`);
    clouds.push(c);
  }

  // procedural objects scattered
  const tree1 = drawTree(g, 110, H - 60, 0, 1.1);
  const tree2 = drawTree(g, W - 130, H - 60, 0.5, 0.9);
  const watch = drawWatch(g, W - 120, 260, 0, 1.0);
  const book = drawBook(g, 140, H - 120, 0, 1.0);
  const chair1 = drawChair(g, 260, H - 90, 1.0);
  const lamp = drawLamp(g, 400, H - 90, 0, 1.0);
  const cup = drawCup(g, 520, H - 100, 1.0);
  const plant = drawPlant(g, 640, H - 90, 0, 1.0);

  // multiple stickmen with different choreographies
  const men: { g: SVGGElement; x: number; y: number; s: number; speed: number; offset: number }[] = [
    { g: el('g', {}, g) as SVGGElement, x: 900, y: H - 90, s: 0.9, speed: 0.45, offset: 0 },
    { g: el('g', {}, g) as SVGGElement, x: 780, y: H - 90, s: 0.75, speed: 0.35, offset: 1.2 },
    { g: el('g', {}, g) as SVGGElement, x: 100, y: H - 90, s: 0.7, speed: 0.4, offset: 2.4 },
  ];

  function update(t: number, _dt: number) {
    // backdrop clouds drift
    for (let i = 0; i < clouds.length; i++) {
      const c = clouds[i];
      const dx = (t * 6 + i * 40) % (W + 120);
      c.setAttribute('transform', `translate(${f(dx - 60)} 0)`);
    }

    // procedural objects update
    // (re-draw via transform where supported)
    tree1.setAttribute('transform', `rotate(${f(wobble(t, 1) * 2)} 110 ${H - 110})`);
    tree2.setAttribute('transform', `rotate(${f(wobble(t + 1, 1) * 2)} ${W - 130} ${H - 110})`);
    watch.setAttribute('transform', `rotate(0 0 0)`);
    // watch hands already drawn at creation; redraw by recreating? Simpler: update not needed beyond initial; keep static angle via transform of a hand group (not separated). Accept initial.
    book.setAttribute('transform', `rotate(${f(Math.sin(t * 0.8) * 3)} 160 ${H - 106})`);
    lamp.setAttribute('transform', `rotate(${f(Math.sin(t * 0.7) * 2)} 400 ${H - 90})`);
    plant.setAttribute('transform', `rotate(${f(wobble(t, 0.8) * 2)} 647 ${H - 90})`);

    // stickmen choreography
    for (const m of men) {
      const pose = poseAt(t + m.offset, m.speed);
      drawStickman(m.g, m.x, m.y, m.s, pose, t + m.offset);
    }

    // camera: slow pan/zoom on the whole overlay group
    const panX = Math.sin(t * 0.15) * 8;
    const panY = Math.cos(t * 0.12) * 4;
    const zoom = 1 + Math.sin(t * 0.18) * 0.015;
    g.setAttribute('transform', `translate(${f(panX)} ${f(panY)}) scale(${f(zoom)})`);
  }

  return { group: g, update };
}
