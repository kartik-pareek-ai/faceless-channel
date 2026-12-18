// motionlayer.ts — additive 2D motion layer for inkreel (live path).
// Stickman-Studio (MIT, Atharv Hatwar) inspired: per-scene choreographies,
// style packs, procedural objects, backdrop, camera pan/zoom/dolly.
import { el, pen, shape, f } from '../lib/ink.ts';
import { smooth, wobble, clamp } from '../lib/motion.ts';

const W = 1080, H = 1920;

// ---- stylepack selection (ink-friendly palette/line weight/theming) ----
// camera pan/zoom/dolly handled below
interface StylePack { ink: string; lineMul: number; cloudOpacity: number }
const STYLE_PACKS: StylePack[] = [
  { ink: '#1c1c1c', lineMul: 1.0, cloudOpacity: 0.25 },
  { ink: '#2b3a55', lineMul: 1.05, cloudOpacity: 0.22 },
  { ink: '#3a2e1f', lineMul: 0.95, cloudOpacity: 0.20 },
  { ink: '#1f2a1f', lineMul: 1.0, cloudOpacity: 0.18 },
];
function stylePackFor(sceneId: string, t: number): StylePack {
  let idx = 0;
  if (sceneId.includes('library') || sceneId.includes('book') || sceneId.includes('textbook')) idx = 1;
  else if (sceneId.includes('street') || sceneId.includes('door')) idx = 2;
  else if (sceneId.includes('class') || sceneId.includes('room')) idx = 3;
  idx = (idx + Math.floor(t / 12)) % STYLE_PACKS.length;
  return STYLE_PACKS[idx];
}

// ---- choreography: pose chosen per scene ----
type Pose = 'stand' | 'walk' | 'sit' | 'wave' | 'read' | 'point' | 'talk';
const SCENE_POSE: Record<string, Pose> = {
  locker: 'walk', note: 'read', class: 'sit', textbook: 'read', library: 'sit',
  book: 'read', door: 'walk', room: 'sit', laugh: 'talk', street: 'walk',
  tally: 'point', twist: 'talk', black: 'stand', back: 'walk',
};
function poseForScene(sceneId: string, t: number): Pose {
  const base = SCENE_POSE[sceneId] || 'stand';
  // gentle variation over time
  const cycle: Pose[] = [base, base, 'wave', base, 'talk'];
  const i = Math.floor(t * 0.25) % cycle.length;
  return cycle[i];
}

export interface MotionLayer { update(t: number, dt: number, sceneId?: string): void; group: SVGGElement }

function drawStickman(g: SVGGElement, cx: number, cy: number, scale: number, pose: Pose, t: number, ink: string) {
  while (g.firstChild) g.removeChild(g.firstChild);
  const s = scale;
  const phase = (t * 1.6) % (Math.PI * 2);
  const bob = (pose === 'walk') ? Math.sin(phase * 2) * 2 * s : 0;
  const y = cy + bob;
  const head = shape(g, 1.2); head.setAttribute('stroke', ink); head.setAttribute('fill', 'none');
  head.setAttribute('d', `M ${f(cx)} ${f(y - 16*s)} A ${f(9*s)} ${f(9*s)} 0 1 0 ${f(cx+0.01)} ${f(y - 16*s)} Z`);
  const body = pen(g, 1.6); body.setAttribute('stroke', ink);
  body.setAttribute('d', `M ${f(cx)} ${f(y - 7*s)} L ${f(cx)} ${f(y + 12*s)}`);
  let la = -30, ra = 30;
  if (pose === 'wave') { ra = -60 + Math.sin(t*3)*20; la = 20; }
  if (pose === 'read') { la = -20; ra = 20; }
  if (pose === 'point') { ra = -40; la = 10; }
  if (pose === 'talk') { la = -10 + Math.sin(t*4)*8; ra = 10 - Math.sin(t*4)*8; }
  if (pose === 'walk') { la = -20 + Math.sin(phase)*22; ra = 20 - Math.sin(phase)*22; }
  if (pose === 'sit') { la = 10; ra = -10; }
  const armL = pen(g, 1.3); armL.setAttribute('stroke', ink);
  armL.setAttribute('d', `M ${f(cx)} ${f(y - 5*s)} L ${f(cx - 12*s)} ${f(y + la*s/3)}`);
  const armR = pen(g, 1.3); armR.setAttribute('stroke', ink);
  armR.setAttribute('d', `M ${f(cx)} ${f(y - 5*s)} L ${f(cx + 12*s)} ${f(y + ra*s/3)}`);
  let ll = 0, rl = 0;
  if (pose === 'walk') { ll = Math.sin(phase)*20; rl = -Math.sin(phase)*20; }
  if (pose === 'sit') { ll = 60; rl = 60; }
  const legL = pen(g, 1.5); legL.setAttribute('stroke', ink);
  legL.setAttribute('d', `M ${f(cx)} ${f(y + 12*s)} L ${f(cx - 6*s + ll*0.1*s)} ${f(y + 26*s + Math.abs(ll)*0.2*s)}`);
  const legR = pen(g, 1.5); legR.setAttribute('stroke', ink);
  legR.setAttribute('d', `M ${f(cx)} ${f(y + 12*s)} L ${f(cx + 6*s + rl*0.1*s)} ${f(y + 26*s + Math.abs(rl)*0.2*s)}`);
}

// ---- procedural objects ----
function drawTree(parent: SVGGElement, x: number, y: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const sway = wobble(t, 1) * 4;
  const trunk = pen(g, 2.0 * s); trunk.setAttribute('stroke', ink);
  trunk.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y - 50*s)}`);
  for (let i = 0; i < 6; i++) {
    const ang = -60 + i * 24 + sway;
    const len = 18 * s + (i % 2) * 6 * s;
    const x2 = x + Math.cos(ang * Math.PI / 180) * len;
    const y2 = y - 50 * s + Math.sin(ang * Math.PI / 180) * len;
    const b = pen(g, 1.2 * s); b.setAttribute('stroke', ink);
    b.setAttribute('d', `M ${f(x)} ${f(y - 50*s)} L ${f(x2)} ${f(y2)}`);
  }
  return g;
}

function drawWatch(parent: SVGGElement, cx: number, cy: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const r = 16 * s;
  const face = shape(g, 1.4); face.setAttribute('stroke', ink); face.setAttribute('fill', 'none');
  face.setAttribute('d', `M ${f(cx-r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx+r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx-r)} ${f(cy)}Z`);
  const ha = (t * 0.4) % (Math.PI * 2);
  const ma = (t * 2.2) % (Math.PI * 2);
  const h = pen(g, 1.6); h.setAttribute('stroke', ink);
  h.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ha)*r*0.5)} ${f(cy + Math.sin(ha)*r*0.5)}`);
  const m = pen(g, 1.0); m.setAttribute('stroke', ink);
  m.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ma)*r*0.85)} ${f(cy + Math.sin(ma)*r*0.85)}`);
  return g;
}

function drawBook(parent: SVGGElement, x: number, y: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const r = pen(g, 1.4); r.setAttribute('stroke', ink);
  r.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+40*s)} ${f(y)} L ${f(x+40*s)} ${f(y+28*s)} L ${f(x)} ${f(y+28*s)}Z`);
  for (let i = 0; i < 3; i++) {
    const l = pen(g, 0.8); l.setAttribute('stroke', ink);
    l.setAttribute('d', `M ${f(x+4*s)} ${f(y+6*s+i*7*s)} L ${f(x+36*s)} ${f(y+6*s+i*7*s)}`);
  }
  g.setAttribute('transform', `rotate(${f(Math.sin(t*0.8)*3)} ${f(x+20*s)} ${f(y+14*s)})`);
  return g;
}

function drawChair(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const seat = pen(g, 1.6); seat.setAttribute('stroke', ink);
  seat.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+24*s)} ${f(y)} L ${f(x+24*s)} ${f(y+3*s)} L ${f(x)} ${f(y+3*s)}Z`);
  const back = pen(g, 1.6); back.setAttribute('stroke', ink);
  back.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-20*s)}`);
  const leg1 = pen(g, 1.4); leg1.setAttribute('stroke', ink);
  leg1.setAttribute('d', `M ${f(x+2*s)} ${f(y+3*s)} L ${f(x+2*s)} ${f(y+18*s)}`);
  const leg2 = pen(g, 1.4); leg2.setAttribute('stroke', ink);
  leg2.setAttribute('d', `M ${f(x+22*s)} ${f(y+3*s)} L ${f(x+22*s)} ${f(y+18*s)}`);
  return g;
}

function drawLamp(parent: SVGGElement, x: number, y: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const stand = pen(g, 1.4); stand.setAttribute('stroke', ink);
  stand.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-30*s)}`);
  const shade = pen(g, 1.4); shade.setAttribute('stroke', ink);
  shade.setAttribute('d', `M ${f(x-10*s)} ${f(y-30*s)} L ${f(x+10*s)} ${f(y-30*s)} L ${f(x+6*s)} ${f(y-22*s)} L ${f(x-6*s)} ${f(y-22*s)}Z`);
  g.setAttribute('transform', `rotate(${f(Math.sin(t*0.7)*2)} ${f(x)} ${f(y)})`);
  return g;
}

function drawCup(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const cup = pen(g, 1.4); cup.setAttribute('stroke', ink);
  cup.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+12*s)} ${f(y)} L ${f(x+10*s)} ${f(y+14*s)} L ${f(x+2*s)} ${f(y+14*s)}Z`);
  const handle = pen(g, 1.2); handle.setAttribute('stroke', ink);
  handle.setAttribute('d', `M ${f(x+12*s)} ${f(y+3*s)} Q ${f(x+18*s)} ${f(y+7*s)} ${f(x+12*s)} ${f(y+11*s)}`);
  return g;
}

function drawPlant(parent: SVGGElement, x: number, y: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const pot = pen(g, 1.4); pot.setAttribute('stroke', ink);
  pot.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+14*s)} ${f(y)} L ${f(x+12*s)} ${f(y+10*s)} L ${f(x+2*s)} ${f(y+10*s)}Z`);
  const sway = wobble(t, 0.8) * 3;
  const stem = pen(g, 1.2); stem.setAttribute('stroke', ink);
  stem.setAttribute('d', `M ${f(x+7*s)} ${f(y)} Q ${f(x+7*s+sway)} ${f(y-16*s)} ${f(x+7*s)} ${f(y-26*s)}`);
  const leaf = pen(g, 1.0); leaf.setAttribute('stroke', ink);
  leaf.setAttribute('d', `M ${f(x+7*s)} ${f(y-26*s)} Q ${f(x-2*s)} ${f(y-30*s)} ${f(x+7*s)} ${f(y-20*s)}`);
  return g;
}

function drawDoor(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const frame = pen(g, 1.6); frame.setAttribute('stroke', ink);
  frame.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-40*s)} L ${f(x+26*s)} ${f(y-40*s)} L ${f(x+26*s)} ${f(y)} Z`);
  const handle = pen(g, 1.2); handle.setAttribute('stroke', ink);
  handle.setAttribute('d', `M ${f(x+20*s)} ${f(y-20*s)} L ${f(x+22*s)} ${f(y-20*s)}`);
  return g;
}

function drawDesk(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const top = pen(g, 1.6); top.setAttribute('stroke', ink);
  top.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x+40*s)} ${f(y)} L ${f(x+40*s)} ${f(y+4*s)} L ${f(x)} ${f(y+4*s)}Z`);
  const leg1 = pen(g, 1.4); leg1.setAttribute('stroke', ink);
  leg1.setAttribute('d', `M ${f(x+4*s)} ${f(y+4*s)} L ${f(x+4*s)} ${f(y+18*s)}`);
  const leg2 = pen(g, 1.4); leg2.setAttribute('stroke', ink);
  leg2.setAttribute('d', `M ${f(x+36*s)} ${f(y+4*s)} L ${f(x+36*s)} ${f(y+18*s)}`);
  return g;
}

function drawWindow(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const frame = pen(g, 1.4); frame.setAttribute('stroke', ink);
  frame.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-30*s)} L ${f(x+36*s)} ${f(y-30*s)} L ${f(x+36*s)} ${f(y)} Z`);
  const midV = pen(g, 1.0); midV.setAttribute('stroke', ink);
  midV.setAttribute('d', `M ${f(x+18*s)} ${f(y-30*s)} L ${f(x+18*s)} ${f(y)}`);
  const midH = pen(g, 1.0); midH.setAttribute('stroke', ink);
  midH.setAttribute('d', `M ${f(x)} ${f(y-15*s)} L ${f(x+36*s)} ${f(y-15*s)}`);
  return g;
}

function drawBookshelf(parent: SVGGElement, x: number, y: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const frame = pen(g, 1.4); frame.setAttribute('stroke', ink);
  frame.setAttribute('d', `M ${f(x)} ${f(y)} L ${f(x)} ${f(y-40*s)} L ${f(x+30*s)} ${f(y-40*s)} L ${f(x+30*s)} ${f(y)} Z`);
  for (let i = 0; i < 3; i++) {
    const sh = pen(g, 1.0); sh.setAttribute('stroke', ink);
    sh.setAttribute('d', `M ${f(x)} ${f(y-12*s-i*12*s)} L ${f(x+30*s)} ${f(y-12*s-i*12*s)}`);
  }
  return g;
}

function drawClock(parent: SVGGElement, cx: number, cy: number, t: number, scale: number, ink: string) {
  const g = el('g', {}, parent) as SVGGElement;
  const s = scale;
  const r = 14 * s;
  const face = shape(g, 1.2); face.setAttribute('stroke', ink); face.setAttribute('fill', 'none');
  face.setAttribute('d', `M ${f(cx-r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx+r)} ${f(cy)} A ${f(r)} ${f(r)} 0 1 0 ${f(cx-r)} ${f(cy)}Z`);
  const ha = (t * 0.3) % (Math.PI * 2);
  const ma = (t * 1.8) % (Math.PI * 2);
  const h = pen(g, 1.4); h.setAttribute('stroke', ink);
  h.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ha)*r*0.5)} ${f(cy + Math.sin(ha)*r*0.5)}`);
  const m = pen(g, 1.0); m.setAttribute('stroke', ink);
  m.setAttribute('d', `M ${f(cx)} ${f(cy)} L ${f(cx + Math.cos(ma)*r*0.8)} ${f(cy + Math.sin(ma)*r*0.8)}`);
  return g;
}

export function createMotionLayer(parent: Element): MotionLayer {
  const g = el('g', { opacity: '0.55' }, parent) as SVGGElement;

  // backdrop: ground line + drifting clouds
  const ground = pen(g, 1.4); ground.setAttribute('stroke', '#1c1c1c');
  ground.setAttribute('d', `M 0 ${H-40} L ${W} ${H-40}`);
  const clouds: SVGGElement[] = [];
  for (let i = 0; i < 4; i++) {
    const c = el('g', {}, g) as SVGGElement;
    const p = pen(c, 1.0); p.setAttribute('stroke', '#1c1c1c');
    const cx = 120 + i * 260;
    const cy = 110 + (i % 2) * 30;
    p.setAttribute('d', `M ${f(cx-26)} ${f(cy)} Q ${f(cx)} ${f(cy-10)} ${f(cx+26)} ${f(cy)} Q ${f(cx+13)} ${f(cy+6)} ${f(cx-13)} ${f(cy+6)}Z`);
    clouds.push(c);
  }

  // procedural objects (bottom half, text-safe)
  const tree1 = drawTree(g, 90, H - 50, 0, 1.0, '#1c1c1c');
  const tree2 = drawTree(g, W - 110, H - 50, 0.5, 0.85, '#1c1c1c');
  const watch = drawWatch(g, 160, H - 120, 0, 0.9, '#1c1c1c');
  const book = drawBook(g, 260, H - 110, 0, 0.9, '#1c1c1c');
  const chair1 = drawChair(g, 360, H - 80, 0.9, '#1c1c1c');
  const desk = drawDesk(g, 470, H - 95, 0.9, '#1c1c1c');
  const lamp = drawLamp(g, 600, H - 80, 0, 0.9, '#1c1c1c');
  const cup = drawCup(g, 720, H - 95, 0.9, '#1c1c1c');
  const plant = drawPlant(g, 820, H - 80, 0, 0.9, '#1c1c1c');
  const door = drawDoor(g, 920, H - 50, 0.9, '#1c1c1c');
  const window1 = drawWindow(g, 100, 820, 0.8, '#1c1c1c');
  const shelf = drawBookshelf(g, 900, 820, 0.8, '#1c1c1c');
  const clock = drawClock(g, 540, 800, 0, 0.9, '#1c1c1c');

  // stickmen
  const men: { g: SVGGElement; x: number; y: number; s: number; speed: number; offset: number }[] = [
    { g: el('g', {}, g) as SVGGElement, x: 900, y: H - 80, s: 0.85, speed: 0.4, offset: 0 },
    { g: el('g', {}, g) as SVGGElement, x: 760, y: H - 80, s: 0.7, speed: 0.35, offset: 1.2 },
    { g: el('g', {}, g) as SVGGElement, x: 200, y: H - 80, s: 0.7, speed: 0.4, offset: 2.4 },
  ];

  function update(t: number, _dt: number, sceneId?: string) {
    const sid = sceneId || '';
    const pack = stylePackFor(sid, t);
    const ink = pack.ink;
    // apply ink color to ground
    ground.setAttribute('stroke', ink);

    // backdrop clouds drift
    for (let i = 0; i < clouds.length; i++) {
      const c = clouds[i];
      const dx = (t * 6 + i * 40) % (W + 120);
      c.setAttribute('transform', `translate(${f(dx - 60)} 0)`);
      // fade clouds per style pack
      c.setAttribute('opacity', String(pack.cloudOpacity));
    }

    // procedural objects: subtle motion
    tree1.setAttribute('transform', `rotate(${f(wobble(t, 1) * 2)} 90 ${H - 100})`);
    tree2.setAttribute('transform', `rotate(${f(wobble(t + 1, 1) * 2)} ${W - 110} ${H - 100})`);
    watch.setAttribute('transform', `rotate(${f(Math.sin(t*0.5)*2)} 160 ${H-120})`);
    book.setAttribute('transform', `rotate(${f(Math.sin(t * 0.8) * 3)} 280 ${H - 96})`);
    lamp.setAttribute('transform', `rotate(${f(Math.sin(t * 0.7) * 2)} 600 ${H - 80})`);
    plant.setAttribute('transform', `rotate(${f(wobble(t, 0.8) * 2)} 827 ${H - 80})`);
    clock.setAttribute('transform', `rotate(${f(Math.sin(t*0.3)*1)} 540 800)`);

    // stickmen choreography per scene
    const pose = poseForScene(sid, t);
    for (const m of men) {
      const p = poseForScene(sid, t + m.offset);
      drawStickman(m.g, m.x, m.y, m.s, p, t + m.offset, ink);
    }

    // camera: pan + dolly (zoom)
    const panX = Math.sin(t * 0.15) * 10;
    const panY = Math.cos(t * 0.12) * 5;
    const zoom = 1 + Math.sin(t * 0.18) * 0.02 + 0.005 * Math.sin(t * 0.07);
    g.setAttribute('transform', `translate(${f(panX)} ${f(panY)}) scale(${f(zoom)})`);
    g.setAttribute('opacity', '0.6');
  }

  return { group: g, update };
}
