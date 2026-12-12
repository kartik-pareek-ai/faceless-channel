// The player: loads a video's timeline and its style, then draws any moment t on the canvas.
// window.render(t) is called by the renderer for every frame; nothing here depends on real time.
import { sceneKit, ease, seg, clamp } from '/studio/core/kit.js';
const q = new URLSearchParams(location.search);
const W = +q.get('w') || 1920, H = +q.get('h') || 1080, V = q.get('v');
const canvas = document.getElementById('c'); canvas.width = W; canvas.height = H;
const ctx = canvas.getContext('2d', { alpha: false });
try {
  const tl = await fetch(`/${V}/timeline.json`).then((r) => { if (!r.ok) throw new Error(`no timeline.json in ${V} (run: npm run plan -- ${V})`); return r.json(); });
  const style = await import(`/studio/styles/${tl.style}/style.js`);
  await document.fonts.ready; await Promise.all((style.fonts || []).map((f) => document.fonts.load(f)));
  if (q.get('bake')) { window.BAKED = style.bake ? await style.bake() : {}; window.READY = true; throw 'baked'; }
  if (style.load) await style.load({ W, H, film: tl });
  // images named in scenes (show.image or show.images) are loaded once, before the first frame
  const IMAGES = new Map(), wanted = new Set();
  for (const sc of tl.scenes) for (const k of ['image', 'images']) [].concat(sc.show?.[k] || []).forEach((x) => x && wanted.add(typeof x === 'string' ? x : x.src));
  await Promise.all([...wanted].map(async (src) => { const url = src.startsWith('/') ? src : `/${V}/${src}`; const r = await fetch(url); if (!r.ok) { console.error(`missing image ${src}`); return; } IMAGES.set(src, await createImageBitmap(await r.blob())); }));
  const scenes = tl.scenes.map((sc, index) => ({ ...sc, index, kit: null }));
  const XF = style.crossfade ?? 0.6;   // seconds of dissolve between scenes
  const A = new OffscreenCanvas(W, H), B = new OffscreenCanvas(W, H), a = A.getContext('2d'), b = B.getContext('2d');
  const kitOf = (sc) => (sc.kit ??= Object.assign(sceneKit(sc, W, H), { image: (src) => IMAGES.get(src) }));
  let lastIndex = -1;
  function drawScene(c, sc, t) {
    const s = kitOf(sc), name = sc.show?.t || 'fallback', tpl = style.templates[name] || style.templates.fallback;
    c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over'; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.filter = 'none'; c.shadowBlur = 0;
    try { tpl(c, s, clamp(t - sc.start, 0, sc.dur + 1), sc.show || {}); }
    catch (e) { c.restore(); c.save(); (style.templates.fallback)(c, s, t - sc.start, { error: String(e.message) }); console.error(`scene ${sc.id} (${name}): ${e.message}`); }
    c.restore();
  }
  function find(t) { let lo = 0, hi = scenes.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (scenes[m].start <= t) lo = m; else hi = m - 1; } return lo; }
  window.render = (t) => {
    const i = find(t), sc = scenes[i], nx = scenes[i + 1], pv = scenes[i - 1];
    // free cached layers of scenes we have left behind (long videos would otherwise fill memory)
    if (i !== lastIndex) { scenes.forEach((x, k) => { if (x.kit && Math.abs(k - i) > 2) x.kit = null; }); lastIndex = i; }
    const half = XF / 2, cut = (x) => x?.show?.cut || style.cutOn?.(x);
    let from = null, to = null, k = 0;
    if (nx && t > nx.start - half && !cut(nx)) { from = sc; to = nx; k = seg(t, nx.start - half, nx.start + half); }
    else if (pv && t < sc.start + half && !cut(sc)) { from = pv; to = sc; k = seg(t, sc.start - half, sc.start + half); }
    if (!from) drawScene(ctx, sc, t);
    else {
      drawScene(a, from, t); drawScene(b, to, t);
      if (style.transition) style.transition(ctx, A, B, ease.inOut(k), W, H);
      else { ctx.globalAlpha = 1; ctx.drawImage(A, 0, 0); ctx.globalAlpha = ease.inOut(k); ctx.drawImage(B, 0, 0); ctx.globalAlpha = 1; }
    }
    if (style.post) { ctx.save(); style.post(ctx, t, W, H); ctx.restore(); }
  };
  window.DURATION = tl.duration; window.SCENES = scenes.map((s) => ({ id: s.id, start: s.start, dur: s.dur, t: s.show?.t }));
  window.READY = true;
} catch (e) { if (e !== 'baked') { window.FAILED = String(e.message || e); console.error(e); } }
