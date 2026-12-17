// Reading under the sakura — a boy reads a picture book to his shiba in a Japanese
// park, from mid-afternoon into golden hour. A 24-second scripted scene for video.
//   ?debug          exact stepping (window.__step) for capture
//   ?t=12           freeze at a moment
import { el, pen, shape, blot, paint, inkDefs, run, f, pt, PAPER, type Vec } from '../lib/ink.ts';
import { pointerWind, seeded, smooth, ease, lerp, clamp } from '../lib/motion.ts';
import { palette, applyPalette, rgb } from '../lib/daynight.ts';
import { buildPark, W, H, GROUND, SP, oval } from './bg.ts';
import { createKid, KPEN } from './kid.ts';
import { createDog } from './dog.ts';

const DUR = 24, FS = 3.2, KX = 150, DX = 268;
const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Ink drawing of a boy reading a picture book to his shiba inu under a cherry tree in a Japanese park' });
document.querySelector('#stage')!.appendChild(svg);
const { defs, filter } = inkDefs(svg, 'k');
const stripes = el('pattern', { id: 'kstripes', width: 4, height: 1.9, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(-6)' }, defs);
el('rect', { width: 4, height: 1.9, fill: PAPER }, stripes);
el('rect', { width: 4, height: 0.8, fill: '#3c5374' }, stripes);

const root = el('g', {}, svg);
const scene = el('g', { filter }, root);
const L = (name: string) => el('g', { 'data-layer': name }, scene);
const sky = L('sky'), far = L('far'), mid = L('mid'), tree = L('tree'), near = L('near'), front = L('front'), figs = L('figures'), birds = L('birds'), petalL = L('petals');
const glow = el('g', { style: 'mix-blend-mode:screen;pointer-events:none' }, root);
const park = buildPark({ sky, far, mid, tree, near, front, glow }, defs);

const dog = createDog(figs);
dog.g.setAttribute('transform', `translate(${DX} ${GROUND}) scale(${-FS} ${FS})`);
const kid = createKid(figs, 'url(#kstripes)');
kid.g.setAttribute('transform', `translate(${KX} ${GROUND}) scale(${FS})`);
const kidToScene = (p: Vec): Vec => [KX + p[0] * FS, GROUND + p[1] * FS];

// ---------------------------------------------------------------- timeline helpers
const win = (t: number, a: number, b: number, fi = 0.6, fo = 0.6) => smooth(a, a + fi, t) * (1 - smooth(b - fo, b, t));
const TURNS = [3.4, 7.6, 14.6, 20.9], TURN_LEN = 0.95;
const TAPS = [1.6, 6.0, 12.2, 16.2, 23.0];
const pulse = (t: number, at: number[], len: number) => { for (const a of at) if (t >= a && t < a + len) return Math.sin(Math.PI * (t - a) / len); return 0; };

// ---------------------------------------------------------------- petals
const rr = seeded(5);
const blooms = park.blooms;
interface Petal { x: number; y: number; vx: number; vy: number; r: number; ph: number; land: number; rest: number; n: SVGPathElement }
const petals: Petal[] = [];
const addPetal = (x?: number, y?: number) => {
  const b = blooms[Math.floor(rr(0, blooms.length))];
  petals.push({ x: x ?? b[0], y: y ?? b[1], vx: rr(-8, 8), vy: rr(4, 14), r: rr(0, 6), ph: rr(0, 6), land: rr(788, 955), rest: 0,
    n: el('path', { fill: '#f3cfd7', stroke: 'currentColor', 'stroke-width': SP * 0.28 }, petalL) });
};
function stepPetals(t: number, dt: number, wind: number) {
  if (rr() < dt * 2.6) addPetal();
  for (let i = petals.length - 1; i >= 0; i--) {
    const p = petals[i];
    if (p.y < p.land) {
      p.vy = lerp(p.vy, 46, dt * 1.2);
      p.x += (p.vx + wind * 30 + Math.sin(t * 2.2 + p.ph) * 16) * dt; p.y += p.vy * dt; p.r += dt * 3;
    } else p.rest += dt;
    const op = p.rest > 5 ? Math.max(0, 1 - (p.rest - 5) / 1.5) : 1;
    const sx = Math.abs(Math.cos(p.r * 1.3)) * 0.8 + 0.25, s = 2.3;
    p.n.setAttribute('d', `M${f(p.x - s * sx)} ${f(p.y)} Q${f(p.x)} ${f(p.y - s * 0.8)} ${f(p.x + s * sx)} ${f(p.y)} L${f(p.x + s * 0.6 * sx)} ${f(p.y + s * 0.25)} L${f(p.x + s * sx)} ${f(p.y + s * 0.5)} Q${f(p.x)} ${f(p.y + s * 0.95)} ${f(p.x - s * sx)} ${f(p.y)}Z`);
    p.n.setAttribute('transform', `rotate(${f(p.rest > 0 ? 20 : Math.sin(p.r) * 70)} ${f(p.x)} ${f(p.y)})`);
    p.n.setAttribute('opacity', f(op));
    if (op <= 0 || p.x < -30 || p.x > W + 30) { p.n.remove(); petals.splice(i, 1); }
  }
}
// pre-warm so petals are already in the air on frame one
for (let i = 0; i < 12 * 30; i++) stepPetals(i / 30 - 12, 1 / 30, 0.3);
// the one petal that lands on the book
const bookPetal = { n: el('path', { fill: '#f3cfd7', stroke: 'currentColor', 'stroke-width': SP * 0.3 }, petalL), from: [214, 300] as Vec };

// ---------------------------------------------------------------- sparrow
const spG = el('g', {}, birds);
const sp = { tail: pen(spG, SP * 0.6), body: shape(spG, SP * 0.55), cap: paint(spG, '#7a5a3c', 0), cheek: blot(spG), beak: blot(spG), wing: paint(spG, '#9a7650', SP * 0.4), legs: pen(spG, SP * 0.35), wings: pen(spG, SP * 0.6) };
const LAND: Vec = [238, 838];
const bez = (p0: Vec, c1: Vec, c2: Vec, p1: Vec, u: number): Vec => { const a = 1 - u; return [0, 1].map((k) => a * a * a * p0[k] + 3 * a * a * u * c1[k] + 3 * a * u * u * c2[k] + u * u * u * p1[k]) as Vec; };
function drawSparrow(t: number) {
  const IN = 15.8, LANDED = 16.9, OFF = 19.7, GONE = 21.4;
  if (t < IN || t > GONE) { spG.setAttribute('opacity', '0'); return; }
  spG.setAttribute('opacity', '1');
  let x: number, y: number, flying = false, dir = -1, hop = 0, peck = 0;
  if (t < LANDED) {
    const u = ease((t - IN) / (LANDED - IN));
    [x, y] = bez([580, 520], [470, 520], [300, 720], LAND, u); flying = u < 0.94;
  } else if (t < OFF) {
    const h1 = clamp((t - 17.6) / 0.24, 0, 1), h2 = clamp((t - 18.5) / 0.24, 0, 1);
    x = LAND[0] - 10 * ease(h1) + 4 * ease(h2); y = LAND[1];
    hop = Math.sin(Math.PI * h1) * 6 + Math.sin(Math.PI * h2) * 6;
    if (t > 18.5 && t < 18.75) dir = 1;
    peck = pulse(t, [18.0, 18.95, 19.3], 0.22);
  } else {
    const u = ease((t - OFF) / (GONE - OFF));
    [x, y] = bez([LAND[0] - 6, LAND[1]], [200, 760], [120, 560], [-40, 430], u); flying = true;
  }
  y -= hop;
  const s = 2.5, d = dir, X = (dx: number) => f(x + dx * d * s), Y = (dy: number) => f(y + dy * s), pk = peck * 1.8;
  sp.body.setAttribute('d', oval(x, y - 2.8 * s, 3.3 * s, 2.5 * s));
  sp.wing.setAttribute('d', flying ? '' : `M${X(-2.6)} ${Y(-3.6)} Q${X(0.8)} ${Y(-4.4)} ${X(1.4)} ${Y(-2.6)} Q${X(-1)} ${Y(-1.2)} ${X(-3.6)} ${Y(-2.2)}Z`);
  sp.cap.setAttribute('d', `M${X(0.8)} ${Y(-5.6 + pk)} a${f(2 * s)} ${f(1.8 * s)} 0 0 ${d > 0 ? 1 : 0} ${f(3.6 * s * d)} 0Z`);
  sp.cheek.setAttribute('d', oval(x + 2.6 * d * s, y + (-4.4 + pk) * s, 0.6 * s, 0.6 * s));
  sp.beak.setAttribute('d', `M${X(4.4)} ${Y(-5.2 + pk)} L${X(6)} ${Y(-4.8 + pk)} L${X(4.4)} ${Y(-4.3 + pk)}Z`);
  sp.tail.setAttribute('d', `M${X(-2.6)} ${Y(-2.6)} L${X(-6.4)} ${Y(-1 - peck)}`);
  sp.legs.setAttribute('d', flying ? '' : `M${X(-0.4)} ${Y(-0.5)} l0 ${f(1.4 * s)} M${X(0.8)} ${Y(-0.5)} l0 ${f(1.4 * s)}`);
  const fl = Math.sin(t * 34) * 4.6 * s;
  sp.wings.setAttribute('d', flying ? `M${X(0)} ${Y(-3.6)} L${X(-2.4)} ${f(y - 3.6 * s - fl)} M${X(0.6)} ${Y(-3)} L${X(2.6)} ${f(y - 3 * s - fl * 0.8)}` : '');
}

// ---------------------------------------------------------------- crows heading home at golden hour
const crows = [0, 1, 2].map((i) => ({ n: blot(birds), y: 440 + i * 18, start: 18.2 + i * 0.7, sp: 52 - i * 6 }));
function drawCrows(t: number) {
  crows.forEach((c, i) => {
    const x = W + 30 - (t - c.start) * c.sp;
    if (t < c.start || x < -30) { c.n.setAttribute('d', ''); return; }
    const flap = Math.sin(t * 9 + i * 2), y = c.y + Math.sin(t * 1.3 + i) * 4;
    c.n.setAttribute('d', `M${f(x - 4)} ${f(y)} Q${f(x)} ${f(y - 1.6)} ${f(x + 4)} ${f(y + 0.4)} L${f(x + 1)} ${f(y + 1.2)}Z M${f(x - 1)} ${f(y)} Q${f(x + 2)} ${f(y - 6 * flap)} ${f(x + 6)} ${f(y - 7 * flap)} Q${f(x + 2)} ${f(y - 2 * flap)} ${f(x + 1.4)} ${f(y + 0.4)}Z`);
    c.n.setAttribute('opacity', '0.7');
  });
}

// ---------------------------------------------------------------- frame
const wind = pointerWind(svg, 0.3);
run((t, dt) => {
  const T = Math.min(t, DUR);
  wind.step(t);
  const tau = lerp(0.63, 0.726, smooth(0, DUR, T));
  const Pal = palette(tau);
  applyPalette(svg, Pal);
  park.setSky(rgb(Pal.top), rgb(Pal.bottom));
  const lampOn = smooth(17.5, 21.5, T);
  park.draw(t, dt, wind.value, Pal.sunset, lampOn);

  // slow push-in toward the two of them
  const z = 1 + 0.2 * ease(T / DUR);
  root.setAttribute('transform', `translate(240 760) scale(${z.toFixed(4)}) translate(-240 -760)`);

  // ---- the kid
  let turn = -1, page = 0;
  TURNS.forEach((a, i) => { if (T >= a) page = i + 1; if (T >= a && T < a + TURN_LEN) { turn = (T - a) / TURN_LEN; page = i; } });
  const lastTurn = [0, ...TURNS.map((a) => a + TURN_LEN)].filter((a) => a <= T).pop() ?? 0;
  const reading = 16 + 6 * smooth(0, 4, T - lastTurn);
  const show = win(T, 9.9, 13.8, 0.8, 0.8);
  const sparrowLook = win(T, 17.3, 19.9, 0.5, 0.5);
  const lookUp = smooth(22.6, 23.4, T);
  let pitch = lerp(reading, -3, show);
  pitch = lerp(pitch, 27, sparrowLook);
  pitch = lerp(pitch, -24, lookUp);
  kid.draw(t, dt, { pitch, show, turn, page, tap: pulse(T, TAPS, 0.4) });

  // ---- the dog
  const lean = win(T, 10.3, 13.3, 0.6, 0.6);
  const down = win(T, 17.0, 19.8, 0.45, 0.35) - 0.55 * win(T, 19.75, 20.9, 0.3, 0.5);
  const tilt = 17 * win(T, 5.3, 7.1, 0.35, 0.45) - 9 * win(T, 15.0, 16.3, 0.3, 0.4) + 6 * smooth(22.8, 23.6, T);
  const wag = 0.15 + 0.85 * win(T, 10.2, 14.4, 0.5, 1.0) + 0.4 * win(T, 22.4, 24.5, 0.6, 0.6);
  const ears = 0.25 + 0.75 * Math.max(win(T, 5.2, 7.2, 0.3, 0.6), win(T, 9.9, 13.8), win(T, 16.6, 20.8, 0.3, 0.6));
  dog.draw(t, dt, { tilt, lean, down, wag, tongue: win(T, 10.8, 13.4, 0.4, 0.4), ears });

  drawSparrow(T);
  drawCrows(T);
  stepPetals(t, dt, wind.value);

  // ---- a petal drifts down and settles on the open page
  const bp = kidToScene(kid.bookPoint);
  const u = clamp((T - 21.4) / 1.6, 0, 1);
  if (T < 21.4) bookPetal.n.setAttribute('d', '');
  else {
    const x = lerp(bookPetal.from[0], bp[0], ease(u)) + Math.sin(u * 9) * 14 * (1 - u), y = lerp(bookPetal.from[1], bp[1], u);
    const s = 2.4, sx = u < 1 ? Math.abs(Math.cos(u * 11)) * 0.8 + 0.25 : 1;
    bookPetal.n.setAttribute('d', `M${f(x - s * sx)} ${f(y)} Q${f(x)} ${f(y - s * 0.8)} ${f(x + s * sx)} ${f(y)} L${f(x + s * 0.6 * sx)} ${f(y + s * 0.25)} L${f(x + s * sx)} ${f(y + s * 0.5)} Q${f(x)} ${f(y + s * 0.95)} ${f(x - s * sx)} ${f(y)}Z`);
  }
});

(window as unknown as { __park: unknown }).__park = { kid, dog };
