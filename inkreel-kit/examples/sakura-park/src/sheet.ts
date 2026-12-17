// Character sheet for the sakura-park boy and his shiba: five poses each on a 2x3 grid.
//   sheet.html?debug             labelled, on paper
//   sheet.html?debug&green       on keyable green, no labels (for transparent cutouts)
import { el, inkDefs, run, PAPER } from '../lib/ink.ts';
import { palette, applyPalette } from '../lib/daynight.ts';
import { createKid } from './kid.ts';
import { createDog } from './dog.ts';

const W = 540, H = 960;
const green = new URLSearchParams(location.search).has('green');
const who = new URLSearchParams(location.search).get('who') ?? 'kid';
const svg = el('svg', { viewBox: `0 0 ${W} ${H}` });
document.querySelector('#stage')!.appendChild(svg);
const { defs, filter } = inkDefs(svg, 'k');
const stripes = el('pattern', { id: 'kstripes', width: 4, height: 1.9, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(-6)' }, defs);
el('rect', { width: 4, height: 1.9, fill: PAPER }, stripes);
el('rect', { width: 4, height: 0.8, fill: '#3c5374' }, stripes);
applyPalette(svg, palette(0.63));
el('rect', { width: W, height: H, fill: green ? '#00ff00' : '#fdfcf8' }, svg);
const ink = el('g', { filter }, svg);

const KID = [
  { name: 'reading', c: { pitch: 18, show: 0, turn: -1, page: 0, tap: 0 } },
  { name: 'page turn', c: { pitch: 20, show: 0, turn: 0.45, page: 1, tap: 0 } },
  { name: 'showing the book', c: { pitch: -3, show: 1, turn: -1, page: 2, tap: 0 } },
  { name: 'looking down', c: { pitch: 27, show: 0, turn: -1, page: 2, tap: 0 } },
  { name: 'looking up', c: { pitch: -24, show: 0, turn: -1, page: 3, tap: 0 } },
  { name: 'toe tap', c: { pitch: 16, show: 0, turn: -1, page: 1, tap: 1 } },
];
const DOG = [
  { name: 'sitting', c: { tilt: 0, lean: 0, down: 0, wag: 0.15, tongue: 0, ears: 0.25 } },
  { name: 'head tilt', c: { tilt: 17, lean: 0, down: 0, wag: 0.2, tongue: 0, ears: 1 } },
  { name: 'happy', c: { tilt: 0, lean: 1, down: 0, wag: 1, tongue: 1, ears: 1 } },
  { name: 'looking down', c: { tilt: 0, lean: 0, down: 1, wag: 0.2, tongue: 0, ears: 1 } },
  { name: 'tilt other way', c: { tilt: -9, lean: 0, down: 0, wag: 0.3, tongue: 0, ears: 0.6 } },
  { name: 'ears up', c: { tilt: 0, lean: 0.3, down: 0, wag: 0.6, tongue: 0, ears: 1 } },
];
const poses = who === 'dog' ? DOG : KID;
const S = who === 'dog' ? 4.6 : 4.0;
const figs = poses.map((p, i) => {
  const cx = (i % 2) * 270 + 135, base = Math.floor(i / 2) * 320 + 300;
  if (!green) { const t = el('text', { x: cx, y: base - 262, 'text-anchor': 'middle', 'font-family': 'Georgia, serif', 'font-size': 22, fill: '#2a2321' }, svg); t.textContent = p.name; }
  const f = who === 'dog' ? createDog(ink) : createKid(ink, 'url(#kstripes)');
  f.g.setAttribute('transform', who === 'dog' ? `translate(${cx + 22} ${base}) scale(${-S} ${S})` : `translate(${cx - 40} ${base}) scale(${S})`);
  return { f, c: p.c };
});
run((t, dt) => { for (const { f, c } of figs) (f as any).draw(t, dt, c); });
