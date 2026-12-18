// Day 48: a silent text-on-screen story in ink on paper. timeline.json is the clock:
// scenes, beats and every caption's arrive/from/to come from it (see plan.py).
//   ?debug  exact stepping via window.__step (capture)
import { el, inkDefs, run, f } from '../lib/ink.ts';
import { smooth, clamp } from '../lib/motion.ts';
import { TL } from './timeline.ts';
import { BUILDERS as KIT, type Layers, type Built } from './scenes.ts';
import { HANA_BUILDERS } from './hana_scenes.ts';
import { createMotionLayer } from './motionlayer.ts';

const BUILDERS = { ...KIT, ...HANA_BUILDERS };

const W = 1080, H = 1920;
const stage = document.querySelector('#stage') as HTMLDivElement;
const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `${TL.title ?? 'A story'}, an illustrated story` });
stage.appendChild(svg);
const { defs, filter } = inkDefs(svg, 'k');
const motionLayer = createMotionLayer(svg);

// ---------------------------------------------------------------- scenes
interface Live { id: string; start: number; end: number; fin: number; fout: number; outer: SVGGElement; cam: SVGGElement; b: Built }
const scenes: Live[] = [];
TL.scenes.forEach((s: any, i: number) => {
  const prev = TL.scenes[i - 1];
  const fin = prev && prev.transitionOut && prev.transitionOut.type !== 'cut' ? prev.transitionOut.dur : 0;
  const fout = s.transitionOut && s.transitionOut.type !== 'cut' ? s.transitionOut.dur : 0;
  const outer = el('g', { 'data-scene': s.id, style: 'display:none' }, svg);
  const cam = el('g', {}, outer);
  const bg = el('g', {}, cam), ink = el('g', { filter }, cam), plain = el('g', {}, cam), top = el('g', {}, cam);
  const L: Layers = { bg, ink, plain, top, defs, id: s.id };
  const make = BUILDERS[s.builder ?? s.id];
  if (!make) throw new Error(`no scene builder "${s.builder ?? s.id}" (see SKILL.md for the catalogue)`);
  const beats = s.beats || {};
  const proxied = new Proxy(beats, { get: (t, k) => (Object.prototype.hasOwnProperty.call(t, k) ? (t as any)[k] : s.start) });
  const b = make(L, proxied as any, s.start, s.end);
  scenes.push({ id: s.id, start: s.start, end: s.end, fin, fout, outer, cam, b });
});

// ---------------------------------------------------------------- captions (HTML, unfiltered, no card)
const caps = document.createElement('div'); caps.id = 'caps'; stage.appendChild(caps);
interface Cap { t: any; node: HTMLDivElement; words: HTMLSpanElement[]; group: HTMLDivElement; hero: boolean }
const groups = new Map<string, HTMLDivElement>();
const capList: Cap[] = [];
for (const t of TL.texts) {
  if (t.hand || t.inworld) continue;
  const gid = t.stack || t.id;
  let group = groups.get(gid);
  if (!group) { group = document.createElement('div'); group.className = 'grp'; caps.appendChild(group); groups.set(gid, group); }
  const node = document.createElement('div'); node.className = 'cap'; node.style.fontSize = `${Math.round(t.px * 1.5)}px`;   // the pen face runs small: 1.5x keeps the same reading size
  if (t.px >= 200) node.style.lineHeight = '1';
  const words = (t.text as string).split(' ').map((w, i, a) => { const s = document.createElement('span'); s.textContent = w + (i < a.length - 1 ? ' ' : ''); node.appendChild(s); return s; });
  group.appendChild(node);
  capList.push({ t, node, words, group, hero: t.px >= 200 });
}
const CUT = TL.scenes.find((s: any) => s.id === 'black')?.start ?? Infinity;   // pale captions only on a black ending

// ---------------------------------------------------------------- frame
run((t, dt) => {
  let activeScene = '';
  for (const s of scenes) {
    const a = s.start - s.fin / 2, z = s.end + s.fout / 2;
    const on = t >= a && t < z;
    s.outer.style.display = on ? '' : 'none';
    if (!on) continue;
    s.outer.setAttribute('opacity', f(s.fin > 0 ? smooth(a, s.start + s.fin / 2, t) : 1));
    s.b.draw(t, dt);
    if (activeScene === '') activeScene = s.id;
    const [k, fx, fy] = s.b.cam ? s.b.cam(t) : [1, W / 2, H / 2];
    // subtle continuous live motion: a tiny breath on every shot, even when the scene itself is still
    const breath = 1 + 0.0012 * Math.sin(t * 0.9 + s.start);
    s.cam.setAttribute('transform', `translate(${f(fx)} ${f(fy)}) scale(${f(k * breath)}) translate(${f(-fx)} ${f(-fy)})`);
  }
  motionLayer.update(t, dt, activeScene);
  const night = t >= CUT;
  for (const c of capList) {
    const { arrive, to } = c.t;
    // sung lines hand over to the next one without overlapping: fade ends by its first word
    // the next sung line by TIME (the earliest later start), whatever order the story declares them in
    let nx: number | undefined;
    if (c.t.role === 'lyric') for (const d of capList) if (d.t.role === 'lyric' && d.t.arrive > arrive && (nx === undefined || d.t.arrive < nx)) nx = d.t.arrive;
    const fadeEnd = nx !== undefined ? Math.min(to + 0.26, nx) : to + 0.26;
    const fadeStart = Math.min(to, fadeEnd - 0.06);
    const vis = t >= arrive && t < (nx !== undefined ? Math.min(to + 0.3, nx) : to + 0.3);
    c.node.style.display = vis ? '' : 'none';
    if (!vis) continue;
    c.node.classList.toggle('night', night || !!c.t.pale);
    const out = 1 - smooth(fadeStart, fadeEnd, t);
    c.node.style.opacity = f(out);
    c.node.style.transform = `translateY(${f(-(1 - out) * 10)}px)`;
    const wt: number[] | undefined = c.t.role === 'lyric' ? c.t.wt : undefined;   // sung line: word i appears when it is sung
    c.words.forEach((w, i) => {
      const u = clamp((t - (wt ? wt[i] : arrive + i * 0.04)) / 0.3, 0, 1), e = 1 - Math.pow(1 - u, 3);
      w.style.opacity = f(e);
      w.style.transform = c.hero ? `scale(${f(1.12 - 0.12 * e)})` : `translateY(${f((1 - e) * 16)}px)`;
    });
  }
});
