// Hana's eleven scenes (builders prefixed hana_, see SKILL.md). Same contract as scenes.ts: draw once, then
// update per frame from the beats and TL.phone (all times come from timeline.json), pure functions of t.
// Layers: bg (flat background), ink (unused: Hana is never wobbled), plain (Hana and the props, clean), top (light, dimming).
// The caption band (y 170-730) keeps a lit, low-detail warm wall or sky so dark ink reads (the dimming never touches it).
import { el, f, type Vec } from '../lib/ink.ts';
import { smooth, clamp, lerp, minJerk, seeded } from '../lib/motion.ts';
import { gait } from '../lib/gait.ts';
import { TL } from './timeline.ts';
import * as H from './hana.ts';
import { handBehind, handFrontP, HAND_HOME } from './hands.ts';
import type { Layers, Built } from './scenes.ts';

type Builder = (L: Layers, B: Record<string, number>, start: number, end: number) => Built;

const W = 1080, HT = 1920;
const INK = '#2a2321', OL = 4;
const UI = '-apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif';
const CREAM = '#fff0d4';
const BANDWALL = '#c9996c';                               // the lit wall behind the captions in the room scenes

// ---------------------------------------------------------------- helpers
function bezier(x1: number, y1: number, x2: number, y2: number) {
  const Bz = (a: number, b: number, s: number) => 3 * a * s * (1 - s) * (1 - s) + 3 * b * s * s * (1 - s) + s * s * s;
  return (x: number) => { x = clamp(x, 0, 1); let lo = 0, hi = 1; for (let i = 0; i < 24; i++) { const m = (lo + hi) / 2; if (Bz(x1, x2, m) < x) lo = m; else hi = m; } return Bz(y1, y2, (lo + hi) / 2); };
}
const camEase = bezier(0.22, 1, 0.36, 1);
const glide = (a: number, b: number, t: number): number => camEase((t - a) / (b - a));
const ease = (a: number, b: number, t: number): number => minJerk(clamp((t - a) / (b - a), 0, 1));
const ramp = (a: number, b: number, t: number): number => smooth(a, b, t);
const tri = (a: number, b: number, c: number, d: number, t: number): number => ramp(a, b, t) * (1 - ramp(c, d, t));   // up a..b, down c..d

const rect = (x: number, y: number, w: number, h: number, fill: string, extra = ''): string => `<rect x="${f(x)}" y="${f(y)}" width="${f(w)}" height="${f(h)}" fill="${fill}" ${extra}/>`;
const circ = (x: number, y: number, r: number, fill: string, extra = ''): string => `<circle cx="${f(x)}" cy="${f(y)}" r="${f(r)}" fill="${fill}" ${extra}/>`;
const ell = (x: number, y: number, rx: number, ry: number, fill: string, extra = ''): string => `<ellipse cx="${f(x)}" cy="${f(y)}" rx="${f(rx)}" ry="${f(ry)}" fill="${fill}" ${extra}/>`;
const ol = (d: string, fill: string, w = OL, extra = ''): string => `<path d="${d}" fill="${fill}" stroke="${INK}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
const capsule = (a: Vec, b: Vec, w: number, fill: string, ow = OL): string => {
  const d = `M${f(a[0])} ${f(a[1])} L${f(b[0])} ${f(b[1])}`;
  return `<path d="${d}" stroke="${INK}" stroke-width="${f(w + ow * 2)}" stroke-linecap="round" fill="none"/><path d="${d}" stroke="${fill}" stroke-width="${f(w)}" stroke-linecap="round" fill="none"/>`;
};
const set = (g: SVGElement, markup: string): void => { g.innerHTML = markup; };
const group = (parent: Element, attrs: Record<string, string | number> = {}): SVGGElement => el('g', attrs, parent);
const defsAdd = (L: Layers, markup: string): void => { L.defs.insertAdjacentHTML('beforeend', markup); };
const lin = (id: string, stops: [number, string, number?][], x1 = 0, y1 = 0, x2 = 0, y2 = 1, units = ''): string =>
  `<linearGradient id="${id}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${units}>${stops.map(([o, c, a]) => `<stop offset="${o}" stop-color="${c}" stop-opacity="${a ?? 1}"/>`).join('')}</linearGradient>`;
const rad = (id: string, stops: [number, string, number?][], cx = 0.5, cy = 0.5, r = 0.5, units = ''): string =>
  `<radialGradient id="${id}" cx="${cx}" cy="${cy}" r="${r}" ${units}>${stops.map(([o, c, a]) => `<stop offset="${o}" stop-color="${c}" stop-opacity="${a ?? 1}"/>`).join('')}</radialGradient>`;
const blur = (id: string, sd: number): string => `<filter id="${id}" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="${sd}"/></filter>`;
const phoneData = (id: string) => TL.phone.find((x: { id: string }) => x.id === id);

/** the room-and-light dimming: nothing over the caption band, about 22% down below it */
function dimBelow(L: Layers, amount = 0.22, from = 760, to = 1000, color = '#1a0c04'): void {
  defsAdd(L, lin(`${L.id}-dim`, [[0, color, 0], [1, color, amount]]));
  const r = el('rect', { x: -50, y: from, width: W + 100, height: HT - from + 50, fill: `url(#${L.id}-dim)` }, L.top);
  r.setAttribute('height', String(HT - from + 50));
  void to;
}

// ---------------------------------------------------------------- the phone (chat UI) in screen-local units: 360 x 700
const SW = 360, SH = 700;
const KEY_Y = [484, 536, 588, 640];
interface KeyBox { x: number; y: number; w: number; h: number }
function keyBox(c: string): KeyBox | null {
  const r1 = 'qwertyuiop', r2 = "asdfghjkl'", r3 = 'zxcvbnm';
  let i = r1.indexOf(c);
  if (i >= 0) return { x: 12 + i * 34, y: KEY_Y[0], w: 30, h: 42 };
  i = r2.indexOf(c);
  if (i >= 0) return { x: 12 + i * 34, y: KEY_Y[1], w: 30, h: 42 };
  i = r3.indexOf(c);
  if (i >= 0) return { x: 12 + 44 + 4 + i * 34, y: KEY_Y[2], w: 30, h: 42 };
  if (c === ' ') return { x: 70, y: KEY_Y[3], w: 220, h: 42 };
  if (c === '<') return { x: 298, y: KEY_Y[2], w: 44, h: 42 };            // backspace
  return null;
}
const keyBoxes = (): Record<string, KeyBox> => {
  const o: Record<string, KeyBox> = {};
  for (const c of "qwertyuiopasdfghjkl'zxcvbnm <") { const k = keyBox(c); if (k) o[c] = k; }
  return o;
};
const KEYS = keyBoxes();

interface PhoneState {
  screen: number;                                   // 0 dark .. 1 fully lit
  bubble1: number;                                  // pop progress of "you home?" (0..1)
  bubble2: number;                                  // pop progress of "hey... you there?"
  status: number;                                   // 0..1 for the "you . offline" line
  keyboard: boolean;
  text: string;                                     // what is in the message box
  caret: boolean;
  lit: Record<string, number>;                      // key -> 0..1
  send: number;                                     // 0 off .. 1 lit
  sendGlow: number;                                 // a soft halo around the send arrow (T4)
  active: boolean;                                  // the message box looks focused
  lift?: number;                                    // extra screen light (the phone is the brightest thing in a dim room)
}
const EM: Record<string, number> = { a: 0.556, b: 0.556, c: 0.5, d: 0.556, e: 0.556, f: 0.278, g: 0.556, h: 0.556, i: 0.222, j: 0.222, k: 0.5, l: 0.222, m: 0.833, n: 0.556, o: 0.556, p: 0.556, q: 0.556, r: 0.333, s: 0.5, t: 0.278, u: 0.556, v: 0.5, w: 0.722, x: 0.5, y: 0.5, z: 0.5, ' ': 0.278, "'": 0.191 };
const textW = (s: string, px = 21): number => [...s].reduce((a, c) => a + (EM[c] ?? 0.55) * px, 0);
const wrapW = (s: string, maxW: number): string[] => {
  const words = s.split(' '), lines: string[] = [];
  let cur = '';
  for (const w of words) { if (cur && textW(cur + ' ' + w) > maxW) { lines.push(cur); cur = w; } else cur = cur ? cur + ' ' + w : w; }
  if (cur || !lines.length) lines.push(cur);
  return lines;
};
const wrap = (s: string, n: number): string[] => {
  const words = s.split(' '), lines: string[] = [];
  let cur = '';
  for (const w of words) { if ((cur + ' ' + w).trim().length > n && cur) { lines.push(cur); cur = w; } else cur = (cur + ' ' + w).trim(); }
  if (cur) lines.push(cur);
  return lines.length ? lines : [''];
};
const sendArrow = (x: number, y: number, c: string): string => `<path d="M${x - 8} ${y} H${x + 8} M${x + 1} ${y - 8} L${x + 9} ${y} L${x + 1} ${y + 8}" fill="none" stroke="${c}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;

function phoneScreen(id: string, s: PhoneState): string {
  const m1 = phoneData('m1'), m2 = phoneData('m2');
  let o = '';
  o += rect(0, 0, SW, SH, '#2b221d');
  // header: back chevron, blurred avatar, name
  o += rect(0, 0, SW, 74, '#352a23');
  o += `<path d="M24 28 L14 38 L24 48" fill="none" stroke="${CREAM}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;
  o += `<circle cx="58" cy="38" r="20" fill="url(#${id}-av)" filter="url(#${id}-avb)"/>`;
  o += `<text x="88" y="45" font-family='${UI}' font-size="20" font-weight="600" fill="${CREAM}">moonwalker_07</text>`;
  // her own status (end scene): a grey dot and "you . offline"
  if (s.status > 0.01) {
    const st = phoneData('st');
    o += `<g opacity="${f(s.status)}"><rect x="96" y="86" width="168" height="34" rx="17" fill="#3d322b"/><circle cx="116" cy="103" r="6" fill="#8d857d"/>`
      + `<text x="130" y="110" font-family='${UI}' font-size="19" fill="${CREAM}">${st?.text ?? ''}</text></g>`;
  }
  // received bubbles
  const bubble = (txt: string, y: number, k: number): string => {
    const w = txt.length * 11.2 + 34, sc = 0.9 + 0.1 * k;
    return `<g opacity="${f(clamp(k * 1.6, 0, 1))}" transform="translate(16 ${y + 20}) scale(${f(sc)}) translate(-16 -${y + 20})">`
      + `<path d="M16 ${y} H${16 + w - 20} A20 20 0 0 1 ${16 + w - 20} ${y + 40} H36 A20 20 0 0 1 16 ${y + 20} Z" fill="${CREAM}"/>`
      + `<path d="M16 ${y + 30} L8 ${y + 44} L28 ${y + 38}Z" fill="${CREAM}"/>`
      + `<text x="32" y="${y + 27}" font-family='${UI}' font-size="21" fill="${INK}">${txt}</text></g>`;
  };
  const yBase = s.status > 0.01 ? 140 : 100;
  if (m1 && s.bubble1 > 0) o += bubble(m1.text, yBase, s.bubble1);
  if (m2 && s.bubble2 > 0) o += bubble(m2.text, yBase + 60, s.bubble2);
  // message box and keyboard
  if (s.keyboard) {
    o += rect(0, 470, SW, SH - 470, '#3a2f28');
    const lines = wrapW(s.text, 246);
    o += `<rect x="14" y="384" width="292" height="76" rx="24" fill="#4a3d34" stroke="${s.active ? '#ffd27a' : '#5d4d42'}" stroke-width="2"/>`;
    lines.slice(-2).forEach((ln, i, a) => { o += `<text x="30" y="${a.length === 1 ? 429 : 414 + i * 27}" font-family='${UI}' font-size="21" fill="${CREAM}">${ln}</text>`; });
    if (s.caret) {
      const last = lines.slice(-2), li = last.length - 1, tx = 30 + textW(last[li]) + 3, ty = last.length === 1 ? 429 : 414 + li * 27;
      o += `<rect x="${f(tx)}" y="${ty - 20}" width="2.4" height="25" fill="#ffd27a"/>`;
    }
    const sx = 336, sy = 422;
    if (s.sendGlow > 0.01) o += `<circle cx="${sx}" cy="${sy}" r="${f(26 + 8 * s.sendGlow)}" fill="#ffd27a" opacity="${f(0.28 * s.sendGlow)}"/>`;
    o += `<circle cx="${sx}" cy="${sy}" r="19" fill="${s.send > 0.5 ? '#ffd27a' : '#57483d'}"/>` + sendArrow(sx, sy, s.send > 0.5 ? INK : '#9b8b7c');
    for (const c of Object.keys(KEYS)) {
      const k = KEYS[c], lit = s.lit[c] ?? 0, fill = lit > 0.02 ? mix('#57483d', '#ffd27a', lit) : '#57483d';
      o += `<rect x="${f(k.x)}" y="${f(k.y + 2 * lit)}" width="${f(k.w)}" height="${f(k.h)}" rx="7" fill="${fill}"/>`;
      if (c === '<') o += `<path d="M${k.x + 12} ${k.y + 21} L${k.x + 21} ${k.y + 12} H${k.x + 36} V${k.y + 30} H${k.x + 21}Z M${k.x + 24} ${k.y + 17} L${k.x + 32} ${k.y + 25} M${k.x + 32} ${k.y + 17} L${k.x + 24} ${k.y + 25}" fill="none" stroke="${lit > 0.5 ? INK : CREAM}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>`;
      else if (c !== ' ') o += `<text x="${f(k.x + k.w / 2)}" y="${f(k.y + 28 + 2 * lit)}" text-anchor="middle" font-family='${UI}' font-size="21" fill="${lit > 0.5 ? INK : CREAM}">${c}</text>`;
    }
    // shift key (a drawn arrow, not a glyph)
    o += `<rect x="12" y="${KEY_Y[2]}" width="44" height="42" rx="7" fill="#4a3d34"/><path d="M34 ${KEY_Y[2] + 11} L24 ${KEY_Y[2] + 23} H30 V${KEY_Y[2] + 32} H38 V${KEY_Y[2] + 23} H44Z" fill="none" stroke="${CREAM}" stroke-width="2" stroke-linejoin="round" opacity="0.8"/>`;
  } else {
    o += `<rect x="14" y="628" width="292" height="56" rx="22" fill="#4a3d34" stroke="#5d4d42" stroke-width="2"/>`;
    o += `<circle cx="336" cy="656" r="19" fill="#57483d"/>` + sendArrow(336, 656, '#9b8b7c');
  }
  // the screen light level
  o += rect(0, 0, SW, SH, '#120c08', `opacity="${f(1 - s.screen)}"`);
  if (s.lift) o += rect(0, 0, SW, SH, '#ffe8c0', `opacity="${f(s.lift)}"`);
  return o;
}
const mix = (a: string, b: string, k: number): string => {
  const pa = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16)), pb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
  return '#' + pa.map((v, i) => Math.round(lerp(v, pb[i], k)).toString(16).padStart(2, '0')).join('');
};
function phoneDefs(L: Layers): string {
  const id = L.id;
  return `<clipPath id="${id}-scr"><rect x="0" y="0" width="${SW}" height="${SH}" rx="26"/></clipPath>`
    + rad(`${id}-av`, [[0, '#f0c79a'], [0.6, '#c58f9f'], [1, '#7d6a9a']])
    + blur(`${id}-avb`, 3.2);
}
/** phone body + screen. Local origin = screen top-left; place with a transform. */
function phoneMarkup(id: string, s: PhoneState, glow = 0): string {
  return `<g>`
    + (glow > 0 ? `<rect x="-26" y="-26" width="${SW + 52}" height="${SH + 52}" rx="52" fill="#ffd27a" opacity="${f(0.16 * glow)}"/>` : '')
    + `<rect x="-14" y="-14" width="${SW + 28}" height="${SH + 28}" rx="40" fill="#1b1917" stroke="${INK}" stroke-width="3"/>`
    + `<g clip-path="url(#${id}-scr)">${phoneScreen(id, s)}</g></g>`;
}
interface TypeEv { t: number; key: string }
function typedEvents(): { ev: TypeEv[]; msgs: { id: string; text: string; ct: number[]; dt: number[]; type_from: number; type_to: number; del_from: number; del_to: number; slow: boolean }[] } {
  const msgs = TL.phone.filter((x: { kind: string }) => x.kind === 'typed');
  const ev: TypeEv[] = [];
  for (const m of msgs) m.text.split('').forEach((c: string, k: number) => ev.push({ t: m.ct[k], key: c }));
  return { ev, msgs };
}
function boxText(t: number, msgs: ReturnType<typeof typedEvents>['msgs']): { text: string; active: boolean; msg: (typeof msgs)[number] | null } {
  for (const m of msgs) {
    if (t >= m.type_from - 0.001 && t < m.del_to + 0.02) {
      const n = m.ct.filter((c: number) => c <= t).length, d = m.dt.filter((c: number) => c <= t).length;
      return { text: m.text.slice(0, Math.max(0, n - d)), active: true, msg: m };
    }
  }
  return { text: '', active: false, msg: null };
}

// ---------------------------------------------------------------- the crowd (scene 1)
interface Walker { x0: number; dir: number; speed: number; y: number; sc: number; ph: number; col: string; op: number }
function crowd(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  defsAdd(L, lin(`${id}-sky`, [[0, '#f6d29f'], [0.5, '#f1bd8c'], [1, '#e6a173']]) + blur(`${id}-b40`, 40) + blur(`${id}-b14`, 14) + blur(`${id}-b6`, 6) + blur(`${id}-b3`, 3)
    + lin(`${id}-road`, [[0, '#8a6a55'], [1, '#5e4639']]));
  let bg = rect(-60, -60, W + 120, 1370, `url(#${id}-sky)`);
  bg += circ(740, 1070, 300, '#ffe2ac', `opacity="0.75" filter="url(#${id}-b40)"`) + circ(740, 1070, 100, '#fff2cf', `opacity="0.9" filter="url(#${id}-b14)"`);
  // far haze of buildings and the street's shop row
  const r = seeded(21);
  let x = -20;
  while (x < W + 20) { const w = r(110, 200), h = r(160, 330), top = 1180 - h; bg += rect(x, top, w, 1180 - top, mix('#b98a6a', '#d2a07a', r(0, 1)), 'opacity="0.55"'); for (let k = 0; k < 6; k++) bg += rect(x + r(10, w - 30), top + r(20, h - 30), 14, 20, '#ffd890', 'opacity="0.5"'); x += w + r(0, 20); }
  // near shop fronts left and right, awnings and warm signs
  const shops: [number, number, number, string][] = [[-20, 360, 220, '#8f5f4a'], [340, 250, 160, '#a8745a'], [700, 400, 250, '#8f5f4a']];
  for (const [sx, sw, sh, c] of shops) {
    const top = 1250 - sh; bg += rect(sx, top, sw, sh, c, 'opacity="0.9"');
    for (let k = 0; k < 4; k++) bg += rect(sx + 24 + k * (sw / 4), 1250 - sh + 36 + (k % 2) * 6, sw / 4 - 30, sh - 100, '#ffd27a', 'opacity="0.78"');
    bg += rect(sx, 1250 - 64, sw, 18, '#d9654a', 'opacity="0.8"');
  }
  for (let k = 0; k < 16; k++) bg += circ(r(0, W), r(1000, 1230), r(14, 34), k % 3 ? '#ffd27a' : '#ffb27a', `opacity="${f(r(0.25, 0.5))}" filter="url(#${id}-b6)"`);
  // road and crosswalk
  bg += rect(-60, 1250, W + 120, 700, `url(#${id}-road)`) + rect(-60, 1250, W + 120, 70, '#a8876f', 'opacity="0.9"');
  for (let i = -7; i <= 7; i++) { const x1 = 540 + i * 150, x0 = 540 + i * 150 * 0.5; bg += `<path d="M${f(x0 - 24)} 1380 L${f(x0 + 24)} 1380 L${f(x1 + 46)} 1960 L${f(x1 - 46)} 1960Z" fill="#efe0c8" opacity="0.8"/>`; }
  set(group(L.bg), bg);
  dimBelow(L, 0.2);
  const wr = seeded(33);
  const walkers: Walker[] = [];
  const spec: [number, number, number, number, string][] = [   // y, scale, speed, count, colour
    [1330, 3.4, 52, 4, '#d6b898'], [1420, 4.3, 80, 3, '#d9b896'], [1500, 5.0, 100, 3, '#dcb48c'], [1565, 5.7, 120, 2, '#d9b087']];
  for (const [y, sc, sp, n, col] of spec) for (let i = 0; i < n; i++) walkers.push({ x0: wr(0, 1600), dir: (i + n) % 2 ? 1 : -1, speed: sp * wr(0.85, 1.15), y, sc, ph: wr(0, 6.28), col, op: 0.9 });
  const back = group(L.plain), brushG = group(L.plain), hanaG = group(L.plain);
  const span = W + 500;
  const sway = { x: 0, v: 0 };
  let lastT = -Infinity;
  return {
    draw(t, dt) {
      let m = '';
      for (const w of walkers.slice().sort((a, b) => a.y - b.y)) {
        const x = ((((w.x0 + w.dir * w.speed * t) % span) + span) % span) - 250;
        const step = t * (w.speed / (w.sc * 9)) * 2 + w.ph;
        m += H.ghost(x, w.y - Math.abs(Math.sin(step)) * w.sc * 0.5, w.sc, w.dir, step, w.col, w.op);
      }
      set(back, m);
      // she sways when a shoulder brushes her at about 6 s
      if (lastT < B.brush && t >= B.brush) sway.v += 30;      // one push, on the frame that crosses the beat
      lastT = t;
      sway.v += (-sway.x * 90 - sway.v * 9) * dt; sway.x += sway.v * dt;
      const br = 1 + 0.14 * Math.sin(t * 1.6);
      set(hanaG, `<g transform="translate(540 1640) rotate(${f(sway.x)}) scale(6)">${H.front({ arms: 'pocket', hunch: br, pigeon: true })}</g>`);
      const bx = 540 + (t - B.brush) * 200 - 78, by = 1640;
      const on = bx > -200 && bx < W + 200 && t > B.brush - 4.5 && t < B.brush + 4.5;
      set(brushG, on ? H.ghost(bx, by - Math.abs(Math.sin(t * 7)) * 3, 6.2, 1, t * 7, '#d9b087', 0.97) : '');
      void start; void end;
    },
    cam: (t) => [1 + 0.08 * glide(0, B.brush * 0 + 11.3, t), 540, 1250],
  };
}

// ---------------------------------------------------------------- phone close-up (scene 2) and typing (scene 4)
function dusk(L: Layers): void {
  const id = L.id;
  defsAdd(L, lin(`${id}-dk`, [[0, '#f4cf9e'], [0.45, '#efb98a'], [1, '#c98a62']]) + blur(`${id}-b8`, 8) + blur(`${id}-b3`, 3) + phoneDefs(L));
}
function phoneScene(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  dusk(L);
  const r = seeded(5);
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-dk)`);
  for (let k = 0; k < 20; k++) bg += circ(r(0, W), r(900, 1500), r(20, 60), k % 2 ? '#ffd890' : '#ffb27a', `opacity="${f(r(0.18, 0.4))}" filter="url(#${id}-b8)"`);
  set(group(L.bg), bg);
  dimBelow(L, 0.18);
  const body = group(L.plain);
  const S = 1.2, OX = 250, OY = 760;
  const hover = (t: number): number => ramp(B.hover - 0.1, B.hover + 0.5, t);
  return {
    draw(t) {
      const pop = ease(B.pop + 0.05, B.pop + 0.4, t);
      const shake = t >= B.pop && t < B.pop + 0.5 ? Math.sin((t - B.pop) * 70) * 2.2 * (1 - (t - B.pop) / 0.5) : 0;
      const st: PhoneState = { screen: 0.35 + 0.65 * ramp(B.pop, B.pop + 0.3, t), bubble1: pop, bubble2: 0, status: 0, keyboard: false, text: '', caret: false, lit: {}, send: 0, sendGlow: 0, active: false };
      const rot = -6 + shake * 0.5 + Math.sin(t * 0.9) * 0.3;
      // thumb: resting low on the screen, lifts and hovers over his message when he writes
      const h = hover(t);
      const tip: Vec = [lerp(250, 205, h), lerp(600, 520 + Math.sin(t * 2.2) * 4, h)];
      const sw = Math.sin(t * 1.7) * 6 + shake * 2;
      const strap = `<path d="M30 690 Q-10 740 ${f(-20 + sw)} 800" fill="none" stroke="${INK}" stroke-width="7" stroke-linecap="round"/><path d="M30 690 Q-10 740 ${f(-20 + sw)} 800" fill="none" stroke="#fff0d4" stroke-width="2.8" stroke-linecap="round"/>`
        + `<g transform="translate(${f(-20 + sw)} 800) rotate(${f(80 + sw * 2)}) scale(9)">${H.P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', H.C.red, 0.45)}${H.P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`;
      const shadow = h > 0.02 ? `<ellipse cx="${f(tip[0] + 10)}" cy="${f(tip[1] + 34)}" rx="40" ry="14" fill="#1a0c04" opacity="${f(0.16 * h)}"/>` : '';
      set(body, `<g transform="translate(${f(OX + shake)} ${f(OY)}) rotate(${f(rot)} ${SW / 2} ${SH / 2}) scale(${S})">${handBehind()}${phoneMarkup(id, st, 0.5 * st.screen)}${strap}${shadow}${handFrontP(tip)}</g>`);
    },
    cam: (t) => [1 + 0.03 * glide(start, end, t), 540, 1300],
  };
}

function phone2(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  dusk(L);
  defsAdd(L, lin(`${id}-wall`, [[0, '#cfa072'], [1, '#b9855a']]) + blur(`${id}-b10`, 10));
  const r = seeded(9);
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-wall)`);
  for (let k = 0; k < 16; k++) bg += circ(r(0, W), r(780, 1500), r(24, 70), k % 2 ? '#ffd890' : '#ffb87a', `opacity="${f(r(0.14, 0.3))}" filter="url(#${id}-b10)"`);
  set(group(L.bg), bg);
  dimBelow(L, 0.2);
  const body = group(L.plain);
  const S = 1.2, OX = 250, OY = 760;
  const { ev, msgs } = typedEvents();
  const home: Vec = [...HAND_HOME];
  let tip: Vec = [...home];
  const center = (kb: KeyBox): Vec => [kb.x + kb.w / 2, kb.y + kb.h / 2];
  const lit = (key: string, t: number): number => {
    let v = 0;
    for (const e of ev) if (e.key === key) { const d = t - e.t; v = Math.max(v, d < -0.03 ? 0 : d < 0 ? 1 + d / 0.03 : d <= 0.1 ? 1 : d < 0.2 ? 1 - (d - 0.1) / 0.1 : 0); }
    return v;
  };
  return {
    draw(t, dt) {
      const { text, active, msg } = boxText(t, msgs);
      const l: Record<string, number> = {};
      for (const c of Object.keys(KEYS)) { if (c === '<') continue; const v = lit(c, t); if (v > 0) l[c] = v; }
      let sendGlow = 0, bk = 0;
      if (msg) {
        bk = tri(msg.del_from - 0.03, msg.del_from, msg.del_to, msg.del_to + 0.12, t);
        if (bk > 0) l['<'] = bk;
        if (msg.slow) sendGlow = tri(msg.type_to - 0.7, msg.type_to - 0.2, msg.del_from, msg.del_from + 0.1, t) * (0.7 + 0.3 * Math.sin(t * 9));
      }
      const st: PhoneState = { screen: 1, bubble1: 1, bubble2: 0, status: 0, keyboard: true, text, caret: Math.floor(t * 2.2) % 2 === 0 || text.length > 0, lit: l, send: text.length ? 1 : 0, sendGlow, active };
      // one thumb types every key: it goes to the latest key pressed (or hovers over Send / holds delete)
      let target: Vec = home, press = 0, best: TypeEv | null = null;
      for (const e of ev) if (KEYS[e.key] && e.t <= t + 0.05 && t - e.t < 0.9) best = e;
      if (best) { target = center(KEYS[best.key]); press = Math.max(0, 1 - Math.abs(t - best.t) / 0.06); }
      if (msg && (bk > 0 || (msg.slow && t > msg.type_to - 0.6 && t < msg.del_from))) {
        target = bk > 0 ? center(KEYS['<']) : [336, 396];
        press = bk > 0 ? 0.6 : 0;
      }
      const k = 1 - Math.exp(-dt / 0.05);
      tip = [tip[0] + (target[0] - tip[0]) * k, tip[1] + (target[1] - tip[1]) * k];
      const sway = Math.sin(t * 0.8) * 3;
      set(body, `<g transform="translate(${f(OX)} ${f(OY + sway)}) rotate(-6 ${SW / 2} ${SH / 2}) scale(${S})">${handBehind()}${phoneMarkup(id, st, 0.3)}${handFrontP(tip, press)}</g>`);
    },
    cam: (t) => [1 + 0.025 * glide(start, end, t), 540, 1300],
  };
}

// ---------------------------------------------------------------- the night room (scene 3 and its return)
function room(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  const second = L.id === 'room2';
  defsAdd(L, lin(`${id}-wall`, [[0, '#d2a276'], [0.55, BANDWALL], [1, '#a87a56']]) + blur(`${id}-b2`, 2.4) + blur(`${id}-b6`, 6) + blur(`${id}-b14`, 14)
    + rad(`${id}-glow`, [[0, '#ffd27a', 0.5], [1, '#ffd27a', 0]]) + rad(`${id}-cg`, [[0, '#ffb347', 0.6], [1, '#ffb347', 0]]));
  const r = seeded(17);
  let bg = rect(-60, -60, W + 120, 1600, `url(#${id}-wall)`);
  // fairy lights along the top edge (kept above the captions)
  bg += `<path d="M-20 60 Q270 140 540 70 Q800 12 1100 110" stroke="#5a3a22" stroke-width="3" fill="none"/>`;
  for (let i = 0; i < 12; i++) { const u = i / 11, x = -10 + u * 1090, y = 64 + Math.sin(u * 5.2) * -10 + u * 38 + (Math.sin(u * 3.1) * 36 + 36) * 0.9; bg += circ(x, y + 6, 20, '#ffe39a', `opacity="0.4" filter="url(#${id}-b6)"`) + circ(x, y + 6, 6, '#fff6d4'); }
  // the window with night bokeh, amber curtains
  bg += rect(80, 790, 340, 460, '#1b1f2c') + `<g filter="url(#${id}-b2)">`;
  for (let k = 0; k < 26; k++) bg += circ(100 + r(0, 300), 810 + r(0, 420), r(8, 20), r(0, 1) > 0.5 ? '#ffcf7a' : '#ffa94d', `opacity="${f(r(0.3, 0.7))}"`);
  bg += `</g>` + `<path d="M250 790 V1250 M80 1020 H420" stroke="#3a2a20" stroke-width="10"/>` + `<rect x="80" y="790" width="340" height="460" fill="none" stroke="${INK}" stroke-width="6"/>`;
  bg += ol('M40 770 Q80 1000 56 1290 L150 1290 Q130 1000 150 770Z', '#c98a45') + ol('M360 770 Q400 1000 372 1290 L470 1290 Q450 1000 470 770Z', '#d99a52');
  // shelf with candles (the right)
  bg += rect(640, 1190, 380, 26, '#5a3a24', `stroke="${INK}" stroke-width="4"`);
  // bed: mattress and the blanket
  bg += rect(-20, 1520, W + 40, 330, '#5e4438') + `<path d="M-20 1520 Q540 1506 1100 1526" stroke="${INK}" stroke-width="5" fill="none"/>`;
  bg += ol('M40 1430 Q40 1390 120 1390 H400 Q470 1390 470 1450 Q470 1530 400 1540 H120 Q40 1540 40 1480Z', '#e8d6bd');      // pillow
  bg += rect(-20, 1790, W + 40, 200, '#8a5d52') + `<path d="M-20 1790 Q540 1776 1100 1796" stroke="${INK}" stroke-width="5" fill="none"/>`;
  for (let k = 0; k < 24; k++) bg += `<path d="M${k * 48 - 10} 1820 q12 34 0 70 M${k * 48 + 14} 1840 q-8 30 0 60" stroke="#a57b6c" stroke-width="5" fill="none" opacity="0.8"/>`;
  bg += ol('M780 1530 Q860 1440 960 1490 Q1040 1520 1100 1530Z', '#8a5d52');
  set(group(L.bg), bg);
  const candles = group(L.plain), glowG = group(L.top), body = group(L.plain);
  dimBelow(L, 0.24);
  const O: Vec = [1030, 1560], S = 9;
  return {
    draw(t) {
      const flick = (k: number): number => 1 + 0.12 * Math.sin(t * 9 + k * 2) + 0.07 * Math.sin(t * 17 + k * 5);
      let cm = '';
      for (const [cx, h, k] of [[740, 70, 0], [800, 46, 1], [870, 58, 2]] as [number, number, number][]) {
        const fl = flick(k);
        cm += rect(cx - 15, 1190 - h, 30, h, '#f6dcb0', `stroke="${INK}" stroke-width="4" rx="4"`)
          + circ(cx, 1190 - h - 16, 46 * fl, '#ffb347', `opacity="0.38" filter="url(#${id}-b14)"`)
          + `<path d="M${cx} ${1190 - h - 34 * fl} q12 16 0 26 q-12 -10 0 -26Z" fill="#ffd27a" stroke="${INK}" stroke-width="3"/>`;
      }
      set(candles, cm);
      // her: bangs fall back, then a sigh (chest, eyes close and reopen); in the second visit she lowers the phone and closes her eyes
      let fringe = 0, eyes: H.Eyes = 'glint', chest = 0, phoneUp = 1, screen = 1;
      if (!second) {
        fringe = 1 - ramp(B.eyes - 0.5, B.eyes + 0.1, t);
        const sg = B.sigh;
        chest = tri(sg, sg + 0.9, sg + 0.9, sg + 1.8, t);
        if (t > sg + 0.7 && t < sg + 1.5) eyes = 'closed';
      } else {
        phoneUp = 1 - ease(B.lower, B.lower + 0.8, t);
        screen = 1 - 0.8 * ramp(B.lower + 0.3, B.lower + 1.0, t);
        if (t > B.lower + 0.5) eyes = 'closed';
        chest = 0.5 + 0.5 * Math.sin(t * 2);
      }
      set(body, `<g transform="translate(${O[0]} ${O[1]}) scale(${S}) rotate(-90)">${H.side({ pose: 'lie', eyes, mouth: second ? 'soft' : 'press', fringe, chest, phoneUp, screen })}</g>`);
      const px = O[0] - (-79 + 0) * 0;
      void px;
      // light from the phone on her face
      const gx = O[0] - 86 * S + 40, gy = O[1] - 13.4 * S * lerp(0.74, 1, phoneUp);
      set(glowG, `<ellipse cx="${f(gx)}" cy="${f(gy)}" rx="${f(300 * (0.6 + 0.4 * screen))}" ry="${f(200 * (0.6 + 0.4 * screen))}" fill="url(#${id}-glow)"/>`);
    },
    cam: (t) => [1 + 0.04 * glide(start, end, t), 380, 1400],
  };
}

// ---------------------------------------------------------------- her face, close (scene 4 cuts)
function face1(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id, second = id === 'face2';
  defsAdd(L, lin(`${id}-wall`, [[0, '#d2a276'], [1, '#b98a5e']]) + blur(`${id}-b10`, 10)
    + rad(`${id}-up`, [[0, '#ffd27a', 0.3], [0.7, '#ffd27a', 0.06], [1, '#ffd27a', 0]]));
  const r = seeded(41);
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-wall)`);
  for (let k = 0; k < 14; k++) bg += circ(r(0, W), r(800, 1500), r(30, 80), k % 2 ? '#ffd890' : '#ffb27a', `opacity="${f(r(0.12, 0.26))}" filter="url(#${id}-b10)"`);
  set(group(L.bg), bg);
  const fig = group(L.plain), lightG = group(L.top);
  dimBelow(L, 0.05);
  const SC = 15, CY = 1170;
  return {
    draw(t) {
      const u = t - start;
      let look = 0, bite = 0, mouth: H.Mouth = 'press', eyes: H.Eyes = 'open', blush = 1.35;
      if (!second) {
        bite = ramp(0.3, 0.7, u);
        look = 0.9 * ramp(1.15, 1.3, u) * (1 - ramp(1.9, 2.05, u));
      } else {
        mouth = u > 1.0 ? 'smile' : 'soft'; eyes = 'glint'; blush = 1.4;
        look = -0.2 * ramp(0.2, 0.6, u);
      }
      const tilt = (second ? -3 : 2) + Math.sin(t * 0.9) * 0.8;
      const bob = Math.sin(t * 1.4) * 2;
      set(fig, `<g transform="translate(540 ${f(CY + 86 * SC + bob)}) scale(${SC})">${H.front({ arms: 'down', hunch: 0.4, bangs: 'swept', eyes, mouth, blush, look, bite, tilt, sway: Math.sin(t * 1.3) * 0.5 })}</g>`);
      set(lightG, `<ellipse cx="540" cy="1700" rx="640" ry="520" fill="url(#${id}-up)"/>`);
    },
    cam: (t) => [1 + 0.04 * glide(start, end, t), 540, 1150],
  };
}

// ---------------------------------------------------------------- the daydream: golden window room
function windowRoom(L: Layers, win: { x: number; y: number; w: number; h: number }, id: string): string {
  const { x, y, w, h } = win;
  let o = rect(-60, -60, W + 120, HT + 120, `url(#${id}-plaster)`);
  o += rect(x, y, w, h, `url(#${id}-sun)`);
  // tree silhouette outside
  o += `<g fill="#8a3a16" opacity="0.6">` + `<path d="M${x + w * 0.62} ${y + h} L${x + w * 0.63} ${y + h * 0.5} L${x + w * 0.66} ${y + h * 0.5} L${x + w * 0.68} ${y + h}Z"/>`;
  for (const [cx, cy, rr] of [[0.55, 0.52, 0.16], [0.7, 0.44, 0.19], [0.82, 0.58, 0.15], [0.62, 0.64, 0.13]]) o += circ(x + w * cx, y + h * cy, w * rr, '#8a3a16');
  o += `</g>`;
  o += `<path d="M${x + w / 2} ${y} V${y + h} M${x} ${y + h * 0.42} H${x + w}" stroke="${INK}" stroke-width="8"/>` + `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="${INK}" stroke-width="8"/>`;
  o += rect(x - 30, y + h, w + 60, 24, '#c8763a', `stroke="${INK}" stroke-width="5"`);
  return o;
}
function golden(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  defsAdd(L, lin(`${id}-plaster`, [[0, '#e0aa6c'], [0.5, '#d49a5c'], [1, '#a8582a']]) + lin(`${id}-sun`, [[0, '#ffd27e'], [0.55, '#ffb858'], [1, '#f08a3a']])
    + blur(`${id}-b3`, 3) + blur(`${id}-b10`, 10) + rad(`${id}-spot`, [[0, '#1a0c04', 0], [0.7, '#1a0c04', 0.06], [1, '#1a0c04', 0.4]], 0.5, 0.55, 0.85)
    + lin(`${id}-beam`, [[0, '#fff1c9', 0.34], [1, '#fff1c9', 0.02]]));
  const win = { x: 150, y: 740, w: 780, h: 700 };
  let bg = windowRoom(L, win, id);
  bg += rect(-60, 1500, W + 120, 500, '#a8582a') + [0, 1, 2, 3, 4, 5].map((i) => `<path d="M-60 ${1540 + i * 70} H${W + 60}" stroke="#7e3f1c" stroke-width="3"/>`).join('');
  bg += ell(540, 1790, 380, 64, '#5c2c18', `stroke="${INK}" stroke-width="5"`);
  bg += `<path d="M${win.x + 120} ${win.y + 40} L${win.x + win.w - 80} ${win.y + 40} L1000 1900 L40 1900Z" fill="url(#${id}-beam)" opacity="0.9"/>`;
  set(group(L.bg), bg);
  const dustG = group(L.plain), figG = group(L.plain), planeG = group(L.plain), topG = group(L.top);
  topG.innerHTML = `<rect x="-50" y="-50" width="1180" height="2020" fill="url(#${id}-spot)"/>`;
  dimBelow(L, 0.2);
  const r = seeded(7);
  const motes = Array.from({ length: 46 }, () => ({ x: r(60, 1020), y: r(300, 1800), ph: r(0, 6.28), sp: r(6, 16), s: r(2, 4.4) }));
  const FY = 1720, SC = 6.6;
  const strapAt = (t: number): Vec => [540 + 8.2 * SC, FY - (51.8 + 3.4 * ramp(B.rise, B.rise + 2.6, t) * 0) * SC];
  return {
    draw(t) {
      let m = '';
      for (const q of motes) { const y = 300 + (((q.y - 300 - t * q.sp) % 1500) + 1500) % 1500; m += circ(q.x + Math.sin(t * 0.5 + q.ph) * 18, y, q.s, '#fff6d8', 'opacity="0.55"'); }
      set(dustG, m);
      const rise = ease(B.rise, B.rise + 2.4, t) * (1 - ramp(B.open + 1.6, B.open + 2.6, t) * 0.0);
      const spread = ease(B.open, B.open + 1.1, t);
      const slipped = t >= B.plane;
      const eyes: H.Eyes = t > B.open - 0.4 ? 'closed' : 'glint';
      const tilt = 9 * ramp(B.open, B.open + 0.9, t);
      const lift = 3.4 * rise * SC * 0;
      set(figG, `<g transform="translate(540 ${f(FY - lift)}) scale(${SC})">${H.front({ arms: 'down', spread, rise, toes: false, tilt, eyes, mouth: spread > 0.3 ? 'soft' : 'small', blush: 1 + 0.25 * spread, flare: 2 * spread, strap: !slipped, bangs: 'swept', sway: spread * Math.sin(t * 2.1) * 1.1 })}</g>`);
      if (!slipped) set(planeG, '');
      else {
        const u = (t - B.plane) / (end - B.plane);
        const sx = strapAt(B.plane)[0], sy = FY - (51.8 + 3.4) * SC;
        const x = sx + 20 + 220 * minJerk(u), y = sy + 40 * Math.sin(u * Math.PI * 0.8) - 360 * ease(0, 1, u) * u;
        set(planeG, `<g transform="translate(${f(x)} ${f(y)}) rotate(${f(30 - 70 * ramp(0, 0.7, u))}) scale(${f(5.5 + 2 * u)})">${H.P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', H.C.red, 0.45)}${H.P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`);
      }
    },
    cam: (t) => [1 + 0.05 * glide(start, end, t), 540, 1300],
  };
}

// ---------------------------------------------------------------- the window close-up
function sill(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  defsAdd(L, lin(`${id}-sun`, [[0, '#ffd88a'], [0.55, '#ffbf62'], [1, '#f39a4a']]) + blur(`${id}-b10`, 10) + lin(`${id}-wall`, [[0, '#e0aa6c'], [1, '#c68648']]));
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-wall)`);
  const wx = 130, wy = 760, ww = 820, wh = 760;
  bg += rect(wx, wy, ww, wh, `url(#${id}-sun)`);
  defsAdd(L, `<clipPath id="${id}-win"><rect x="${wx}" y="${wy}" width="${ww}" height="${wh}"/></clipPath>`);
  bg += `<g clip-path="url(#${id}-win)" fill="#8a3a16" opacity="0.55"><path d="M760 ${wy + wh} L772 ${wy + 330} L800 ${wy + 330} L812 ${wy + wh}Z"/>${[[700, 340, 110], [830, 290, 130], [900, 400, 100], [740, 450, 90]].map(([cx, cy, rr]) => circ(cx, wy + cy, rr, '#8a3a16')).join('')}</g>`;
  bg += circ(380, 960, 120, '#fff0c0', `opacity="0.7" filter="url(#${id}-b10)"`);
  bg += `<rect x="${wx}" y="${wy}" width="${ww}" height="${wh}" fill="none" stroke="${INK}" stroke-width="10"/>` + `<path d="M${wx} ${wy} L${wx + 260} ${wy + 40} L${wx + 260} ${wy + wh - 40} L${wx} ${wy + wh}Z" fill="#c98a45" stroke="${INK}" stroke-width="6" opacity="0.0"/>`;
  bg += rect(wx - 50, wy + wh, ww + 100, 34, '#c8763a', `stroke="${INK}" stroke-width="6"`) + rect(-60, wy + wh + 34, W + 120, 500, '#a8582a');
  set(group(L.bg), bg);
  const dust = group(L.plain), pl = group(L.plain), curtain = group(L.plain);
  dimBelow(L, 0.18);
  const r = seeded(13);
  const motes = Array.from({ length: 30 }, () => ({ x: r(150, 950), y: r(780, 1500), ph: r(0, 6.28), sp: r(8, 18), s: r(2, 4) }));
  return {
    draw(t) {
      let m = '';
      for (const q of motes) m += circ(q.x + Math.sin(t * 0.7 + q.ph) * 16, 780 + (((q.y - 780 - t * q.sp) % 700) + 700) % 700, q.s, '#fff6d8', 'opacity="0.6"');
      set(dust, m);
      const u = ease(start, end, t);
      const x = lerp(250, 840, u), y = lerp(1420, 940, u) - 90 * Math.sin(u * Math.PI) , s = lerp(13, 7.5, u);
      set(pl, `<g transform="translate(${f(x)} ${f(y)}) rotate(${f(-26 + 10 * Math.sin(u * 5))}) scale(${f(s)})">${H.P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', H.C.red, 0.45)}${H.P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`);
      const fl = Math.sin(t * 1.9) * 14;
      set(curtain, ol(`M-20 700 L${150 + fl * 0.3} 700 Q${210 + fl} 1100 ${160 + fl * 0.5} 1520 L-20 1520Z`, '#d99a52') + `<path d="M${40} 720 Q${70 + fl * 0.4} 1100 ${50} 1500 M${100} 720 Q${130 + fl * 0.5} 1100 ${112} 1500" stroke="#b8793a" stroke-width="6" fill="none" opacity="0.7"/>`);
    },
    cam: (t) => [1 + 0.06 * glide(start, end, t), 540, 1250],
  };
}

// ---------------------------------------------------------------- the plane over sunset clouds
function clouds(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  defsAdd(L, lin(`${id}-sky`, [[0, '#f8d6a4'], [0.35, '#f4b88a'], [0.7, '#ee8f6e'], [1, '#c7567a']]) + blur(`${id}-b6`, 6) + rad(`${id}-sunr`, [[0, '#fff3cf', 0.9], [1, '#fff3cf', 0]]));
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-sky)`) + circ(760, 1020, 340, `url(#${id}-sunr)`);
  set(group(L.bg), bg);
  const layers: { g: SVGGElement; sp: number; y: number; col: string; sc: number; seed: number }[] = [
    { g: group(L.plain), sp: 12, y: 1060, col: '#f8c79e', sc: 0.8, seed: 3 },
    { g: group(L.plain), sp: 30, y: 1280, col: '#f2a07c', sc: 1.1, seed: 4 },
    { g: group(L.plain), sp: 60, y: 1500, col: '#dc7080', sc: 1.5, seed: 5 },
  ];
  const cloudMarkup = (seed: number, col: string, sc: number): string => {
    const r = seeded(seed);
    let m = '';
    for (let i = 0; i < 5; i++) {
      const cx = i * 340 * sc * 0.7 + r(0, 60), cy = r(-30, 30);
      m += ell(cx, cy + 40 * sc, 210 * sc, 46 * sc, col) + circ(cx - 70 * sc, cy, 70 * sc, col) + circ(cx + 40 * sc, cy - 20 * sc, 90 * sc, col) + circ(cx + 130 * sc, cy + 6 * sc, 60 * sc, col);
    }
    return m;
  };
  layers.forEach((ly) => set(ly.g, ''));
  const strips = layers.map((ly) => cloudMarkup(ly.seed, ly.col, ly.sc));
  const planeG = group(L.plain);
  const frontG = group(L.plain);
  dimBelow(L, 0.14);
  return {
    draw(t) {
      layers.forEach((ly, i) => {
        const off = -((t * ly.sp) % 1700);
        set(ly.g, `<g transform="translate(${f(off)} ${ly.y})">${strips[i]}<g transform="translate(1700 0)">${strips[i]}</g></g>`);
      });
      const u = ease(start, end, t);
      const x = lerp(130, 880, u), y = lerp(1500, 1080, u) + 30 * Math.sin(u * 7), s = lerp(6, 10, u);
      set(planeG, `<g transform="translate(${f(x)} ${f(y)}) rotate(${f(-14 + 12 * Math.sin(u * 7 + 1))}) scale(${f(s)})">${H.P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', H.C.red, 0.45)}${H.P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`);
      set(frontG, '');
    },
    cam: (t) => [1 + 0.05 * glide(start, end, t), 540, 1250],
  };
}

// ---------------------------------------------------------------- the dusk city: walking to him, then the hug
interface CityBits { far: SVGGElement; mid: SVGGElement; lamps: SVGGElement; ground: SVGGElement; people: SVGGElement; defsId: string }
function cityBase(L: Layers): CityBits {
  const id = L.id;
  defsAdd(L, lin(`${id}-sky`, [[0, '#f7d2a2'], [0.5, '#f1b58c'], [1, '#e0907a']]) + lin(`${id}-st`, [[0, '#8a6a58'], [1, '#5f463b']])
    + blur(`${id}-b4`, 4) + blur(`${id}-b10`, 10) + blur(`${id}-b16`, 16) + blur(`${id}-b6`, 6));
  set(group(L.bg), rect(-60, -60, W + 120, 1480, `url(#${id}-sky)`) + rect(-60, 1530, W + 120, 500, `url(#${id}-st)`) + rect(-60, 1500, W + 120, 40, '#a8876f') + `<path d="M-60 1500 H${W + 60}" stroke="${INK}" stroke-width="4"/>`);
  return { far: group(L.bg), mid: group(L.bg), lamps: group(L.bg), ground: group(L.bg), people: group(L.plain), defsId: id };
}
function cityScroll(bits: CityBits, off: number): void {
  const id = bits.defsId;
  const tile = (period: number, seed: number, col: string, hMin: number, hMax: number, op: number, litCol: string): string => {
    const r = seeded(seed);
    let m = '', x = 0;
    while (x < period) { const w = r(120, 220), h = r(hMin, hMax); m += rect(x, 1500 - h, w, h, col, `opacity="${op}"`); for (let k = 0; k < 7; k++) m += rect(x + r(10, w - 34), 1500 - h + r(16, h - 40), 20, 26, litCol, `opacity="${f(r(0.4, 0.85))}"`); x += w + r(0, 12); }
    return m;
  };
  const key = `tile${id}`;
  const store = (bits as unknown as Record<string, string>);
  if (!store[key]) store[key] = tile(1300, 71, '#b98a6a', 430, 720, 0.5, '#ffd890') + '|' + tile(1300, 72, '#9a6a52', 380, 640, 0.9, '#ffd27a');
  const [t1, t2] = store[key].split('|');
  const shift = (k: number, period: number): number => -((off * k) % period);
  const o1 = shift(0.16, 1300), o2 = shift(0.4, 1300);
  set(bits.far, `<g transform="translate(${f(o1)} 0)">${t1}<g transform="translate(1300 0)">${t1}</g><g transform="translate(2600 0)">${t1}</g></g>`);
  set(bits.mid, `<g transform="translate(${f(o2)} 0)">${t2}<g transform="translate(1300 0)">${t2}</g><g transform="translate(2600 0)">${t2}</g></g>`);
  let lamps = '';
  const lr = seeded(81);
  for (let i = 0; i < 10; i++) { const x0 = i * 260 + lr(0, 50), x = ((x0 - off * 0.75) % 2600 + 2600) % 2600 - 200; lamps += circ(x, 1090 + lr(-60, 60), lr(26, 52), i % 3 ? '#ffd27a' : '#ffb27a', `opacity="0.5" filter="url(#${id}-b10)"`) + circ(x, 1090, 8, '#fff3cf', 'opacity="0.8"'); }
  set(bits.lamps, lamps);
  // pavement joints, moving at the speed of her feet
  let gm = '';
  for (let k = -2; k < 9; k++) { const x = ((k * 170 - off) % 1700 + 1700) % 1700 - 150; gm += `<path d="M${f(x)} 1545 L${f(x + (x - 540) * 0.3)} 1930" stroke="#4a362d" stroke-width="3" opacity="0.5"/>`; }
  gm += `<path d="M-60 1700 H1140" stroke="#4a362d" stroke-width="3" opacity="0.28"/>`;
  set(bits.ground, gm);
}
function lightFigure(x: number, y: number, s: number, glow: number): string {
  const body = `M-9 -74 Q-12 -50 -10 -40 L-5 -40 L-5.4 0 L-0.4 0 L0 -36 L0.6 0 L5.6 0 L5.2 -40 L10 -40 Q12 -52 9 -74 Q0 -77 -9 -74Z`;
  return `<g transform="translate(${f(x)} ${f(y)}) scale(${f(s)})">`
    + `<ellipse cx="0" cy="-48" rx="${f(52 * glow)}" ry="${f(82 * glow)}" fill="#ffd27a" opacity="0.4" filter="url(#cityglowb)"/>`
    + `<g filter="url(#cityglow2)"><ellipse cx="0" cy="-86" rx="6.8" ry="7.8" fill="#ffeab0"/><path d="${body}" fill="#fff0c0"/></g>`
    + `<g filter="url(#cityglow1)" opacity="0.9"><ellipse cx="0" cy="-86" rx="5" ry="6" fill="#fffbe6"/><path d="${body}" fill="#fff8de" transform="scale(0.8 0.97) translate(0 -1)"/></g></g>`;
}
function cityDefsExtra(L: Layers): void {
  defsAdd(L, `<filter id="cityglowb" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="7"/></filter><filter id="cityglow2" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="1.6"/></filter><filter id="cityglow1" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="0.8"/></filter>`);
}
const WALK = gait({ kind: 'walk', thigh: 18, shin: 18, ankleY: 115.6, ground: 120, period: 1.0, stride: 17, lift: 3, heelOff: 14 });
function walkLegs(phase: number, go = 1): { legs: { leg: readonly [Vec, Vec, Vec]; pitch: number }[]; swing: number; bob: number } {
  const p = WALK.pose(phase, go);
  const legs = ([1, 0] as const).map((i) => {
    const ft = p.feet[i], hx = p.hip[0] - 40 + (i === 0 ? 0.8 : -0.6);
    return { leg: [[hx, p.hip[1] - 120], [ft.knee[0] - 40, ft.knee[1] - 120], [ft.ankle[0] - 40, ft.ankle[1] - 120]] as [Vec, Vec, Vec], pitch: ft.pitch };
  });
  return { legs, swing: (p.feet[0].ankle[0] - 40) / (WALK.stride / 2), bob: p.bob };
}
function city(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const bits = cityBase(L);
  cityDefsExtra(L);
  const lightG = group(L.plain), hanaG = group(L.plain);
  dimBelow(L, 0.2);
  let phase = 0, dist = 0;
  const pr = seeded(91);
  const people = Array.from({ length: 5 }, () => ({ x: pr(100, 1000), s: pr(2.2, 3.2), dir: pr(0, 1) > 0.5 ? 1 : -1, sp: pr(10, 22), ph: pr(0, 6) }));
  return {
    draw(t, dt) {
      const sp = ramp(B.speed - 0.2, B.speed + 0.8, t);
      const period = lerp(1.0, 0.76, sp);
      phase += dt / period;
      dist += (dt / period) * (17 / 0.62) * 6.4;                       // ground covered, in pixels
      const hx = lerp(250, 480, ease(start, end, t));
      cityScroll(bits, dist - (hx - 250));
      const w = walkLegs(phase);
      const smile = ramp(B.speed, B.speed + 0.5, t);
      const sw = w.swing * lerp(5.5, 8, sp);
      const hand: Vec = [3.4 - sw, -51.5 + 1.2 * Math.abs(w.swing)];
      const hair = Math.sin(phase * Math.PI * 4 + 0.6) * 1.1 + 0.8 * sp;
      set(hanaG, `<g transform="translate(${f(hx)} 1650) scale(6.4)">${H.side({ pose: 'walk', legs: w.legs, handN: hand, eyes: 'open', mouth: smile > 0.5 ? 'smile' : 'small', bangs: 'swept', swing: hair, bob: w.bob * 0.7 })}</g>`);
      let pm = '';
      for (const p of people) { const x = ((p.x + p.dir * p.sp * t) % 1300 + 1300) % 1300 - 100; pm += H.ghost(x, 1480, p.s, p.dir, t * 3 + p.ph, '#d9b896', 0.55); }
      set(bits.people, pm);
      const u = ease(start, end, t);
      const s = lerp(2.4, 5.8, u), y = lerp(1470, 1650, u);
      set(lightG, lightFigure(lerp(900, 790, u), y, s, lerp(0.8, 1.35, u)));
    },
    cam: (t) => [1 + 0.05 * glide(start, end, t), 540, 1300],
  };
}

function hug(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const bits = cityBase(L);
  cityDefsExtra(L);
  defsAdd(L, `<linearGradient id="${L.id}-erg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="140"><stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient>`
    + `<mask id="${L.id}-erode" maskUnits="userSpaceOnUse" x="-400" y="500" width="1900" height="1600"><rect x="-400" y="500" width="1900" height="1600" fill="url(#${L.id}-erg)"/></mask>` + rad(`${L.id}-bloom`, [[0, '#fff0c0', 0.9], [0.5, '#ffd27a', 0.35], [1, '#ffd27a', 0]]));
  const bloomB = group(L.plain), farL = group(L.plain), herL = group(L.plain), armL = group(L.plain), hisL = group(L.plain), hisO = group(L.plain), dustL = group(L.plain), planeL = group(L.plain), bloomL = group(L.top);
  dimBelow(L, 0.2);
  let phase = 0.3;
  const HX = 470, HS = 6.4, GY = 1650;
  const r = seeded(5);
  const inv = (frac: number): number => { let lo = 0, hi = 1; for (let i = 0; i < 14; i++) { const m = (lo + hi) / 2; if (m * m * (3 - 2 * m) < frac) lo = m; else hi = m; } return (lo + hi) / 2; };
  const parts = Array.from({ length: 300 }, () => { const u = r(0, 1); return { u, dx: r(-55, 55), v: r(40, 130), dr: r(-60, 60), s: r(2, 6), life: r(1.4, 2.8), born: inv((200 + 700 * u) / 940) }; });
  let dist = 0;
  return {
    draw(t, dt) {
      const emb = ease(start, start + 2.1, t);
      const walkIn = 1 - emb;
      phase += dt / 1.0 * walkIn;
      dist += dt * 175 * walkIn;
      cityScroll(bits, dist);
      set(bits.people, '');
      const dis = ramp(B.dissolve, B.dissolve + 2.4, t);
      const lx = lerp(HX - 130, HX, emb), pose = 'hug' as const;
      const w = walkLegs(phase, clamp(walkIn * 1.2, 0, 1));
      const handN: Vec = lerp2([3.4 - 4, -51.5], [22.5, -66], emb);
      const handF: Vec = lerp2([3.4 - 4, -51.5], [22, -58], emb);
      // his light: a faceless silhouette; she is wrapped by it more and more
      const hisX = lerp(HX + 330, HX + 72, emb), hisS = 6.9;
      set(hisL, `<g opacity="${f(lerp(1, 0.78, emb))}">${lightFigure(hisX, GY, hisS, 1.2 + 0.5 * emb)}</g>`);
      set(hisO, '');
      // her (far arm, then she with her near arm)
      const frontier = lerp(GY - 840, GY + 100, dis);
      const mg = document.getElementById(`${L.id}-erg`);
      if (mg) { mg.setAttribute('y1', f(frontier)); mg.setAttribute('y2', f(frontier + 140)); }
      const opacity = 1 - 0 * dis;
      const T = `translate(${f(lx)} ${GY}) scale(${HS})`;
      const body = `<g transform="${T}">${H.side({ pose, legs: w.legs, handN, eyes: 'closed', mouth: 'smile', bangs: 'swept', bob: 0, strap: false, swing: 0.4 * Math.sin(t * 2), noArm: true })}</g>`;
      set(herL, `<g mask="url(#${L.id}-erode)" opacity="${f(opacity)}">${body}</g>`);
      // her arms wrap around him: drawn after her, under his light, so they read as going round his back
      set(armL, `<g mask="url(#${L.id}-erode)"><g transform="${T}">${H.sideArmMarkup(handF, 0, true)}${H.sideArmMarkup(handN, 0)}</g></g>`);
      set(farL, '');
      void armL;
      // the dissolving: gold dust leaves her, rising and drifting
      let dm = '';
      if (dis > 0) for (const p of parts) {
        const born = B.dissolve + p.born * 2.4, age = t - born;
        if (age < 0 || age > p.life) continue;
        const k = age / p.life, x = lx + p.dx * 0.7 + p.dr * k + Math.sin(age * 3 + p.u * 9) * 10, y = (GY - 640 + p.u * 700) - p.v * age * 1.4;
        dm += circ(x, y, p.s * (1 - 0.5 * k), mix('#ffe9a8', '#ffd27a', p.u), `opacity="${f(0.8 * (1 - k))}"`);
      }
      set(dustL, dm);
      // the plane drops to the pavement
      const pu = ease(B.drop, B.drop + 0.8, t);
      if (t >= B.drop) {
        const x = lerp(lx + 150, lx + 60, pu) + Math.sin(pu * 9) * 20 * (1 - pu), y = lerp(1060, 1640, pu * pu * 0.6 + pu * 0.4);
        set(planeL, `<g transform="translate(${f(x)} ${f(y)}) rotate(${f(lerp(-30, 12, pu) + Math.sin(pu * 9) * 25 * (1 - pu))}) scale(${f(lerp(7, 6.2, pu))})">${H.P('M0 0 L6 2.2 L0 4.4 L1.6 2.2Z', H.C.red, 0.45)}${H.P('M1.6 2.2 L6 2.2', 'none', 0.35)}</g>`);
      }
      const bl = (a: number): string => `<ellipse cx="${f(lerp(HX + 100, HX + 60, emb))}" cy="1330" rx="${f(520 * emb)}" ry="${f(640 * emb)}" fill="url(#${L.id}-bloom)" opacity="${f(a * emb * (1 - 0.4 * dis))}"/>`;
      set(bloomB, bl(0.8));
      set(bloomL, bl(0.14));
    },
    cam: (t) => [1 + 0.05 * glide(start, end, t), 540, 1350],
  };
}
const lerp2 = (a: Vec, b: Vec, k: number): Vec => [lerp(a[0], b[0], k), lerp(a[1], b[1], k)];

// ---------------------------------------------------------------- the empty room, the phone, the status
function endScene(L: Layers, B: Record<string, number>, start: number, end: number): Built {
  const id = L.id;
  defsAdd(L, lin(`${id}-wall`, [[0, '#c79a70'], [0.6, '#b98a62'], [1, '#8a6246']]) + blur(`${id}-b4`, 4) + blur(`${id}-b10`, 10) + phoneDefs(L)
    + rad(`${id}-pg`, [[0, '#ffd27a', 0.5], [1, '#ffd27a', 0]]));
  let bg = rect(-60, -60, W + 120, HT + 120, `url(#${id}-wall)`);
  bg += rect(-60, 1180, W + 120, 800, '#4e3a33') + `<path d="M-60 1180 Q540 1166 1140 1186" stroke="${INK}" stroke-width="5" fill="none"/>`;
  // the empty bed: a pillow with a dent, a bunched blanket, knit texture
  bg += ol('M60 1250 Q60 1210 130 1210 H380 Q440 1210 440 1260 Q440 1320 380 1320 H130 Q60 1320 60 1250Z', '#d9c7ae');
  bg += `<path d="M150 1260 Q250 1296 360 1262" stroke="#b8a68c" stroke-width="6" fill="none" stroke-linecap="round"/>`;
  bg += rect(-60, 1360, W + 120, 700, '#7a4f48');
  for (let k = 0; k < 28; k++) for (let j = 0; j < 6; j++) bg += `<path d="M${k * 44 - 20 + (j % 2) * 22} ${1400 + j * 110} q10 16 0 34 M${k * 44 + 4 + (j % 2) * 22} ${1420 + j * 110} q-8 14 0 28" stroke="#98665c" stroke-width="5" fill="none" opacity="0.7"/>`;
  // bedside table and the snuffed candles (top right), a smoke curl drawn in plain
  bg += rect(790, 1000, 290, 24, '#5a3a24', `stroke="${INK}" stroke-width="4"`);
  for (const [cx, h] of [[850, 66], [920, 44], [990, 56]] as [number, number][]) bg += rect(cx - 15, 1000 - h, 30, h, '#e9d3a8', `stroke="${INK}" stroke-width="4" rx="4"`) + `<path d="M${cx} ${1000 - h} v-9" stroke="${INK}" stroke-width="3"/>`;
  bg += rect(80, 790, 280, 380, '#161a26') + `<g opacity="0.35" filter="url(#${id}-b4)">${[0, 1, 2, 3, 4, 5, 6].map((i) => circ(120 + (i * 83) % 220, 830 + (i * 131) % 300, 12, '#ffcf7a')).join('')}</g>` + `<rect x="80" y="790" width="280" height="380" fill="none" stroke="${INK}" stroke-width="5"/>`;
  set(group(L.bg), bg);
  dimBelow(L, 0.28);
  const glowB = group(L.plain), smoke = group(L.plain), body = group(L.plain), glowG = group(L.top), titleG = group(L.plain);
  const S = 1.15, OX = 520 - SW * S / 2, OY = 800;
  const m2 = phoneData('m2'), st = phoneData('st');
  return {
    draw(t) {
      const sm = (k: number): string => { let d = `M${920 + k * 80} ${940 - 20 * k}`; for (let i = 1; i <= 16; i++) d += ` L${f(920 + k * 80 + Math.sin(t * 1.4 + i * 0.7 + k) * (3 + i * 1.6))} ${f(940 - 20 * k - i * 12)}`; return `<path d="${d}" fill="none" stroke="#e8dccb" stroke-width="5" stroke-linecap="round" opacity="0.7"/>`; };
      set(smoke, sm(0));
      const stt: PhoneState = { screen: 1, bubble1: 1, bubble2: ease(m2.at, m2.at + 0.3, t), status: ramp(st.at, st.at + 0.3, t), keyboard: false, text: '', caret: false, lit: {}, send: 0, sendGlow: 0, active: false, lift: 0.16 };
      const shake = t >= m2.at && t < m2.at + 0.5 ? Math.sin((t - m2.at) * 70) * 2 * (1 - (t - m2.at) / 0.5) : 0;
      set(body, `<g transform="translate(${f(OX + shake)} ${OY}) rotate(-5 ${SW / 2} ${SH / 2}) scale(${S})">${phoneMarkup(id, stt, 0.0)}</g>`);
      const dk = ramp(m2.at + 0.2, st.at + 0.6, t);
      set(glowG, '');
      set(glowB, `<rect x="-50" y="-50" width="1180" height="2020" fill="#0e0806" opacity="${f(0.5 * dk)}"/><ellipse cx="520" cy="1250" rx="520" ry="620" fill="url(#${id}-pg)" opacity="${f(dk)}"/>`);
      const e = TL.texts.find((x: { id: string }) => x.id === 'END');
      const a = ramp(e.arrive, e.arrive + 0.9, t);
      set(titleG, `<text x="540" y="1790" text-anchor="middle" font-family="NanumPen, cursive" font-size="82" fill="#efeae0" opacity="${f(0.92 * a)}" letter-spacing="2">${e.text}</text>`);
    },
    cam: (t) => [1 + 0.03 * glide(start, end, t), 540, 1300],
  };
}

export const HANA_BUILDERS: Record<string, Builder> = {
  // prefixed so they never shadow the kit's own builders (the kit has its own `room`)
  hana_crowd: crowd, hana_phone: phoneScene, hana_typing: phone2, hana_room: room, hana_face: face1, hana_golden: golden,
  hana_sill: sill, hana_clouds: clouds, hana_city: city, hana_hug: hug, hana_end: endScene,
};
