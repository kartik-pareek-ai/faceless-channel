// CARTOON 9:16 — flat 2.5D character scenes like the reference shorts (63028 / 85981):
// one cute character (round head, big eyes, teal coat + cap) stands in a layered snowy
// station / street set; big word captions pop at the bottom synced to the voice,
// a blue-bordered badge sits top-left ("LAYER 03/06 · CHARACTERS"), and giant yellow
// numbers can slam in the middle. Everything is drawn with canvas shapes — no images,
// no network — so the style re-renders anywhere, on any topic.
import { clamp, lerp, seg, ease, hash, rng, mix, alpha, wrap, fit, spaced, rrect, circle, radial, linear, smoothPts } from '/studio/core/kit.js';

export const fonts = ['900 80px Inter', '800 80px Inter', '700 40px Inter', '600 30px Inter', '900 80px Archivo', '700 40px Caveat'];
export const crossfade = 0.35;

// ------------------------------------------------------------------ palette / sets
const SKY = {
  snow: ['#7fa8c9', '#cfe3f2'], dusk: ['#2b3a63', '#7a5a7e'], day: ['#8ec9e8', '#dff3ff'],
  warm: ['#f7c873', '#ffe9bd'], night: ['#101c33', '#24365e'], dawn: ['#f2a65a', '#ffd9a0'],
};
const COATS = ['#1f8a8c', '#c2452d', '#e0a100', '#4a6fd4', '#7a3fa0', '#2e9e5b'];
const SKIN = '#ffd9b3';

// ------------------------------------------------------------------ helpers
function badge(c, s, text, sub, k) {
  if (k <= 0 || !text) return;
  c.save(); c.globalAlpha = clamp(k);
  c.font = `800 ${30 * s.u}px Inter`;
  const w1 = c.measureText(String(text).toUpperCase()).width;
  c.font = `600 ${24 * s.u}px Inter`;
  const w2 = sub ? c.measureText(String(sub).toUpperCase()).width : 0;
  const w = Math.max(w1, w2) + 44 * s.u, h = (sub ? 92 : 58) * s.u;
  const x = 36 * s.u, y = 36 * s.u;
  c.fillStyle = 'rgba(8,14,24,0.82)'; rrect(c, x, y, w, h, 14 * s.u); c.fill();
  c.strokeStyle = '#4da3ff'; c.lineWidth = 3 * s.u; rrect(c, x, y, w, h, 14 * s.u); c.stroke();
  c.fillStyle = '#fff'; c.textAlign = 'left';
  c.font = `800 ${30 * s.u}px Inter`; c.fillText(String(text).toUpperCase(), x + 22 * s.u, y + 38 * s.u);
  if (sub) { c.fillStyle = '#8ec9ff'; c.font = `600 ${24 * s.u}px Inter`; c.fillText(String(sub).toUpperCase(), x + 22 * s.u, y + 72 * s.u); }
  c.restore();
}

function banner(c, s, text, k, color = '#e63329', yOff = 0) {
  if (k <= 0 || !text) return;
  c.save(); c.globalAlpha = clamp(k);
  const y = s.H * 0.70 + yOff * s.u;
  c.fillStyle = color;
  const skew = 26 * s.u;
  c.beginPath();
  c.moveTo(0, y - 46 * s.u); c.lineTo(s.W, y - 46 * s.u); c.lineTo(s.W - skew, y + 46 * s.u); c.lineTo(skew, y + 46 * s.u);
  c.closePath(); c.fill();
  const f = fit(c, String(text).toUpperCase(), (z) => `900 ${z}px Archivo`, s.W * 0.8, 1, 52 * s.u, 26 * s.u);
  c.font = `900 ${f.size}px Archivo`; c.textAlign = 'center'; c.fillStyle = '#fff';
  c.fillText(f.lines[0] || '', s.W / 2, y + f.size * 0.36);
  c.restore();
}

// big bouncing word caption at the bottom, synced to the current spoken word
function captionWords(c, s, t, opts = {}) {
  const words = s.words || [];
  if (!words.length) return;
  const cur = words.find((w) => t >= w.s && t < w.e) || words[words.length - 1];
  if (!cur) return;
  const pop = ease.back(seg(t, cur.s, cur.s + 0.18), 2.2);
  const phrase = opts.phrase || cur.w;
  const y = s.H - (opts.y ?? 210) * s.u;
  const f = fit(c, String(phrase), (z) => `900 ${z}px Archivo`, s.W * 0.88, 2, (opts.size ?? 92) * s.u, 40 * s.u);
  c.save(); c.translate(s.W / 2, y); c.scale(pop, pop); c.rotate((hash(Math.floor(cur.s * 10), 3) - 0.5) * 0.05);
  c.textAlign = 'center'; c.font = `900 ${f.size}px Archivo`; c.lineJoin = 'round';
  const lh = f.size * 1.08, y0 = -((f.lines.length - 1) * lh) / 2;
  f.lines.forEach((line, i) => {
    c.lineWidth = f.size * 0.22; c.strokeStyle = 'rgba(10,10,20,0.9)';
    c.strokeText(line, 0, y0 + i * lh);
    c.fillStyle = opts.color || '#ffffff'; c.fillText(line, 0, y0 + i * lh);
  });
  c.restore();
}

// ------------------------------------------------------------------ the character
// Cute round-head person: cap, big eyes, small oval talking mouth, coat + scarf.
// pose: 'idle' | 'point' | 'wow' | 'think' | 'hold'   flip: face left/right
function character(c, s, x, y, hgt, o = {}) {
  const t = o.t ?? 0, coat = o.coat || COATS[0], flip = o.flip ? -1 : 1;
  const bob = Math.sin(t * 2.2) * 4 * s.u;
  const head = hgt * 0.34, bodyH = hgt * 0.62;
  const u = s.u;
  c.save(); c.translate(x, y + bob); c.scale(flip, 1);
  c.lineJoin = 'round'; c.lineCap = 'round';

  // legs + boots
  c.strokeStyle = '#2b2f3a'; c.lineWidth = hgt * 0.075;
  c.beginPath(); c.moveTo(-head * 0.28, -bodyH * 0.55); c.lineTo(-head * 0.34, -hgt * 0.06); c.stroke();
  c.beginPath(); c.moveTo(head * 0.28, -bodyH * 0.55); c.lineTo(head * 0.36, -hgt * 0.06); c.stroke();
  c.fillStyle = '#1c1f28';
  rrect(c, -head * 0.52, -hgt * 0.10, head * 0.42, hgt * 0.07, 6 * u); c.fill();
  rrect(c, head * 0.16, -hgt * 0.10, head * 0.42, hgt * 0.07, 6 * u); c.fill();

  // coat body (rounded trapezoid)
  c.fillStyle = coat;
  c.beginPath();
  c.moveTo(-head * 0.62, -bodyH); c.lineTo(head * 0.62, -bodyH);
  c.lineTo(head * 0.78, -bodyH * 0.35); c.lineTo(head * 0.62, -hgt * 0.12);
  c.lineTo(-head * 0.62, -hgt * 0.12); c.lineTo(-head * 0.78, -bodyH * 0.35);
  c.closePath(); c.fill();
  c.strokeStyle = 'rgba(0,0,0,0.25)'; c.lineWidth = 3 * u; c.stroke();
  // coat shading + buttons
  c.fillStyle = 'rgba(0,0,0,0.12)';
  c.beginPath(); c.moveTo(head * 0.15, -bodyH); c.lineTo(head * 0.62, -bodyH); c.lineTo(head * 0.78, -bodyH * 0.35); c.lineTo(head * 0.62, -hgt * 0.12); c.lineTo(head * 0.2, -hgt * 0.12); c.closePath(); c.fill();
  c.fillStyle = '#f5e9c9';
  [-0.62, -0.45, -0.28].forEach((k) => { circle(c, 0, bodyH * k, head * 0.055); c.fill(); });

  // arms by pose
  const arm = (sx, ex, ey) => {
    c.strokeStyle = coat; c.lineWidth = hgt * 0.11;
    c.beginPath(); c.moveTo(sx, -bodyH * 0.88); c.lineTo(ex, ey); c.stroke();
    c.fillStyle = SKIN; circle(c, ex, ey, head * 0.11); c.fill();
  };
  const wave = Math.sin(t * 3) * head * 0.12;
  if (o.pose === 'point') { arm(head * 0.55, head * 1.35, -bodyH * 0.95); arm(-head * 0.55, -head * 0.85, -bodyH * 0.3); }
  else if (o.pose === 'wow') { arm(head * 0.55, head * 1.0, -bodyH * 1.15 + wave); arm(-head * 0.55, -head * 1.0, -bodyH * 1.15 - wave); }
  else if (o.pose === 'think') { arm(head * 0.55, head * 0.35, -bodyH * 0.55); arm(-head * 0.55, -head * 0.2, -bodyH * 0.35); }
  else if (o.pose === 'hold') { arm(head * 0.55, head * 0.95, -bodyH * 0.5); arm(-head * 0.55, head * 0.8, -bodyH * 0.55); }
  else { arm(head * 0.55, head * 0.85, -bodyH * 0.32 + wave * 0.4); arm(-head * 0.55, -head * 0.85, -bodyH * 0.32 - wave * 0.4); }

  // scarf
  c.fillStyle = '#e63329';
  rrect(c, -head * 0.55, -bodyH - head * 0.22, head * 1.1, head * 0.3, head * 0.14); c.fill();
  c.fillStyle = '#c2261f';
  c.beginPath(); c.moveTo(head * 0.3, -bodyH - head * 0.05); c.lineTo(head * 0.62, -bodyH - head * 0.05); c.lineTo(head * 0.66, -bodyH * 0.55); c.lineTo(head * 0.4, -bodyH * 0.55); c.closePath(); c.fill();

  // head
  const hy = -bodyH - head * 0.55;
  c.fillStyle = SKIN; circle(c, 0, hy, head * 0.5); c.fill();
  c.strokeStyle = 'rgba(120,70,30,0.35)'; c.lineWidth = 3 * u; c.stroke();
  // ears
  c.fillStyle = SKIN;
  circle(c, -head * 0.5, hy + head * 0.05, head * 0.12); c.fill();
  circle(c, head * 0.5, hy + head * 0.05, head * 0.12); c.fill();
  // blush
  c.fillStyle = 'rgba(244,120,110,0.45)';
  circle(c, -head * 0.32, hy + head * 0.16, head * 0.11); c.fill();
  circle(c, head * 0.32, hy + head * 0.16, head * 0.11); c.fill();
  // eyes
  const blink = (t % 3.4) < 0.12 ? 0.15 : 1;
  const lookX = o.look ? o.look * head * 0.08 : 0;
  [-1, 1].forEach((sgn) => {
    c.fillStyle = '#fff'; circle(c, sgn * head * 0.19 + lookX, hy - head * 0.02, head * 0.13); c.fill();
    c.fillStyle = '#22252e'; circle(c, sgn * head * 0.19 + lookX * 1.6, hy - head * 0.02, head * 0.065 * (o.pose === 'wow' ? 0.7 : 1)); c.fill();
    c.fillStyle = '#fff'; circle(c, sgn * head * 0.19 + lookX * 1.6 + head * 0.02, hy - head * 0.05, head * 0.022); c.fill();
  });
  // brows
  c.strokeStyle = '#5a3a1e'; c.lineWidth = head * 0.045;
  const browY = o.pose === 'wow' ? -head * 0.18 : -head * 0.13;
  [-1, 1].forEach((sgn) => { c.beginPath(); c.moveTo(sgn * head * 0.08, hy + browY); c.lineTo(sgn * head * 0.3, hy + browY - (o.pose === 'wow' ? head * 0.05 : 0)); c.stroke(); });
  // talking mouth (small oval, opens with amplitude when speaking)
  const amp = clamp((o.amp ?? 0) * 1.4, 0, 1);
  const mouthA = o.pose === 'wow' ? 0.55 : 0.18 + amp * 0.5;
  if (amp > 0.04 || o.pose === 'wow') {
    c.fillStyle = '#7a2e22';
    c.beginPath(); c.ellipse(0, hy + head * 0.24, head * 0.1, head * mouthA * 0.42, 0, 0, 7); c.fill();
    c.fillStyle = '#e88a7a';
    c.beginPath(); c.ellipse(0, hy + head * 0.24 + head * mouthA * 0.18, head * 0.06, head * mouthA * 0.16, 0, 0, 7); c.fill();
  } else {
    c.strokeStyle = '#8a4a2b'; c.lineWidth = head * 0.04;
    c.beginPath(); c.arc(0, hy + head * 0.18, head * 0.11, 0.25 * Math.PI, 0.75 * Math.PI); c.stroke();
  }
  // cap (conductor style)
  c.fillStyle = '#22304a';
  c.beginPath(); c.arc(0, hy - head * 0.06, head * 0.52, Math.PI * 1.02, Math.PI * 1.98); c.closePath(); c.fill();
  c.fillStyle = '#2e4066';
  c.beginPath(); c.ellipse(head * 0.28, hy - head * 0.1, head * 0.42, head * 0.1, -0.08, 0, 7); c.fill();
  c.fillStyle = '#f2c14e'; circle(c, 0, hy - head * 0.52, head * 0.07); c.fill();
  c.restore();
}

// xml-ish amplitude for the mouth: 0..1 from the current word envelope
function ampAt(s, t) {
  const w = (s.words || []).find((x) => t >= x.s && t < x.e);
  if (!w) return 0.15;
  const p = (t - w.s) / Math.max(0.01, w.e - w.s);
  return 0.35 + 0.65 * Math.abs(Math.sin(p * Math.PI * 2.2));
}

// ------------------------------------------------------------------ sets (backgrounds)
// All sets draw in a 1080x1920 frame (u scales). p.set picks the scene.
function drawSnow(c, s, t, p) {
  const W = s.W, H = s.H, u = s.u;
  const g = c.createLinearGradient(0, 0, 0, H * 0.62);
  g.addColorStop(0, SKY[p.sky || 'snow'][0]); g.addColorStop(1, SKY[p.sky || 'snow'][1]);
  c.fillStyle = g; c.fillRect(0, 0, W, H * 0.66);
  // distant snowy hills
  c.fillStyle = 'rgba(255,255,255,0.55)';
  c.beginPath(); c.moveTo(0, H * 0.5);
  for (let x = 0; x <= W; x += 90 * u) c.lineTo(x, H * 0.5 - Math.abs(Math.sin(x * 0.004 + 2)) * H * 0.12);
  c.lineTo(W, H * 0.66); c.lineTo(0, H * 0.66); c.closePath(); c.fill();
  // ground
  const gg = c.createLinearGradient(0, H * 0.66, 0, H);
  gg.addColorStop(0, '#eef4fa'); gg.addColorStop(1, '#c9d8e8');
  c.fillStyle = gg; c.fillRect(0, H * 0.66, W, H * 0.34);
  // platform edge + tracks
  c.fillStyle = '#9db3c8'; c.fillRect(0, H * 0.86, W, 10 * u);
  c.strokeStyle = '#5a6b7d'; c.lineWidth = 7 * u;
  [0.90, 0.96].forEach((k) => { c.beginPath(); c.moveTo(0, H * k); c.lineTo(W, H * k); c.stroke(); });
  c.strokeStyle = 'rgba(90,107,125,0.6)'; c.lineWidth = 6 * u;
  for (let x = -40 * u; x < W + 60 * u; x += 90 * u) { c.beginPath(); c.moveTo(x, H * 0.895); c.lineTo(x + 40 * u, H * 0.965); c.stroke(); }
  // falling snow
  c.fillStyle = 'rgba(255,255,255,0.9)';
  const r = s.rng(7);
  for (let i = 0; i < 42; i++) {
    const fx = r() * W, fy = ((r() * H * 1.2 + t * (26 + r() * 30) * u) % (H * 0.85));
    circle(c, fx + Math.sin(t + i) * 8 * u, fy, (2 + r() * 3) * u); c.fill();
  }
}

function drawStation(c, s, t, p) {
  const W = s.W, H = s.H, u = s.u;
  const g = c.createLinearGradient(0, 0, 0, H * 0.7);
  const sky = SKY[p.sky || 'dusk'];
  g.addColorStop(0, sky[0]); g.addColorStop(1, sky[1]);
  c.fillStyle = g; c.fillRect(0, 0, W, H);
  // stone building wall with arches
  c.fillStyle = '#6d5b49'; c.fillRect(0, H * 0.18, W, H * 0.5);
  c.fillStyle = '#7d6a55';
  for (let x = 0; x < W; x += 120 * u) for (let y = H * 0.2; y < H * 0.66; y += 64 * u) {
    c.fillRect(x + 4 * u, y, 112 * u, 4 * u);
  }
  // arches (dark openings)
  const n = 3;
  for (let i = 0; i < n; i++) {
    const cx = W * (0.22 + i * 0.28), aw = W * 0.2, ah = H * 0.34, ay = H * 0.68;
    c.fillStyle = '#241a12';
    c.beginPath();
    c.moveTo(cx - aw / 2, ay);
    c.lineTo(cx - aw / 2, ay - ah + aw / 2);
    c.arc(cx, ay - ah + aw / 2, aw / 2, Math.PI, 0);
    c.lineTo(cx + aw / 2, ay);
    c.closePath(); c.fill();
    c.strokeStyle = '#a08a6a'; c.lineWidth = 8 * u; c.stroke();
    // warm glow inside
    const rg = radial(c, cx, ay - ah * 0.4, aw * 0.7, [[0, 'rgba(255,180,90,0.35)'], [1, 'rgba(255,180,90,0)']]);
    c.fillStyle = rg; c.fillRect(cx - aw * 0.7, ay - ah, aw * 1.4, ah);
  }
  // lamps
  [-0.08, 0.5, 1.08].forEach((k, i) => {
    const lx = W * k, ly = H * 0.3;
    const rg = radial(c, lx, ly, 130 * u, [[0, 'rgba(255,210,130,0.55)'], [1, 'rgba(255,210,130,0)']]);
    c.fillStyle = rg; c.fillRect(lx - 140 * u, ly - 140 * u, 280 * u, 280 * u);
    c.fillStyle = '#ffd98a'; circle(c, lx, ly, 13 * u); c.fill();
  });
  // snowy ground + tracks
  c.fillStyle = '#dfe9f2'; c.fillRect(0, H * 0.68, W, H * 0.32);
  c.strokeStyle = '#54657a'; c.lineWidth = 7 * u;
  [0.82, 0.9].forEach((k) => { c.beginPath(); c.moveTo(0, H * k); c.lineTo(W, H * k); c.stroke(); });
  c.strokeStyle = 'rgba(84,101,122,0.55)'; c.lineWidth = 6 * u;
  for (let x = -30 * u; x < W + 60 * u; x += 80 * u) { c.beginPath(); c.moveTo(x, H * 0.815); c.lineTo(x + 36 * u, H * 0.905); c.stroke(); }
  // snow fall
  c.fillStyle = 'rgba(255,255,255,0.85)';
  const r = s.rng(11);
  for (let i = 0; i < 36; i++) {
    const fx = r() * W, fy = ((r() * H * 1.3 + t * (22 + r() * 26) * u) % (H * 0.9));
    circle(c, fx, fy, (2 + r() * 3) * u); c.fill();
  }
}

function drawStreet(c, s, t, p) {
  const W = s.W, H = s.H, u = s.u;
  const sky = SKY[p.sky || 'day'];
  const g = c.createLinearGradient(0, 0, 0, H * 0.55);
  g.addColorStop(0, sky[0]); g.addColorStop(1, sky[1]);
  c.fillStyle = g; c.fillRect(0, 0, W, H * 0.6);
  // sun / moon
  c.fillStyle = p.sky === 'night' ? '#f4ecd2' : '#ffd94d';
  circle(c, W * 0.8, H * 0.12, 44 * u); c.fill();
  // buildings
  const r = s.rng(3);
  const cols = ['#e8a2b4', '#a9c6e8', '#f2d49b', '#b5dcc0', '#d9b8e8'];
  let x = -20 * u;
  let i = 0;
  while (x < W) {
    const bw = (130 + r() * 90) * u, bh = (170 + r() * 150) * u;
    c.fillStyle = cols[i % cols.length];
    c.fillRect(x, H * 0.6 - bh, bw, bh);
    c.fillStyle = 'rgba(255,255,255,0.75)';
    for (let wy = H * 0.6 - bh + 22 * u; wy < H * 0.58; wy += 44 * u)
      for (let wx = x + 16 * u; wx < x + bw - 24 * u; wx += 42 * u) c.fillRect(wx, wy, 22 * u, 28 * u);
    x += bw + 10 * u; i++;
  }
  // road
  c.fillStyle = '#5c6470'; c.fillRect(0, H * 0.6, W, H * 0.4);
  c.fillStyle = '#f7d154';
  for (let dx = -20 * u; dx < W; dx += 110 * u) c.fillRect(dx, H * 0.8, 60 * u, 8 * u);
  c.fillStyle = '#8d97a5'; c.fillRect(0, H * 0.6, W, 12 * u);
}

function drawTrain(c, s, t, p, tx, ty, sc2 = 1) {
  const u = s.u * sc2, W = s.W;
  c.save(); c.translate(tx, ty);
  // body
  c.fillStyle = '#c22f24';
  rrect(c, -W * 0.34, -230 * u, W * 0.68, 170 * u, 26 * u); c.fill();
  c.fillStyle = '#a3241b';
  rrect(c, -W * 0.34, -95 * u, W * 0.68, 38 * u, 18 * u); c.fill();
  // windows
  c.fillStyle = '#ffe9a8';
  for (let i = 0; i < 4; i++) rrect(c, -W * 0.30 + i * W * 0.16, -205 * u, W * 0.11, 74 * u, 14 * u), c.fill();
  // roof + chimney steam
  c.fillStyle = '#7d1f18'; rrect(c, -W * 0.36, -258 * u, W * 0.72, 34 * u, 16 * u); c.fill();
  c.fillStyle = '#333a45'; rrect(c, W * 0.16, -312 * u, 64 * u, 66 * u, 12 * u); c.fill();
  const puffs = 3;
  for (let i = 0; i < puffs; i++) {
    const ph = ((t * 0.5 + i / puffs) % 1);
    c.fillStyle = `rgba(255,255,255,${0.75 * (1 - ph)})`;
    circle(c, W * 0.19 + ph * 60 * u, -330 * u - ph * 150 * u, (16 + ph * 44) * u); c.fill();
  }
  // wheels
  c.fillStyle = '#2b2f3a';
  [-0.22, 0.02, 0.24].forEach((k) => { circle(c, W * k, -46 * u, 44 * u); c.fill(); c.fillStyle = '#8d97a5'; circle(c, W * k, -46 * u, 16 * u); c.fill(); c.fillStyle = '#2b2f3a'; });
  // cowcatcher
  c.fillStyle = '#8d97a5';
  c.beginPath(); c.moveTo(W * 0.34, -120 * u); c.lineTo(W * 0.44, -30 * u); c.lineTo(W * 0.30, -30 * u); c.closePath(); c.fill();
  c.restore();
}

function setBg(c, s, t, p) {
  const set = p.set || 'snow';
  if (set === 'station') drawStation(c, s, t, p);
  else if (set === 'street') drawStreet(c, s, t, p);
  else drawSnow(c, s, t, p);
  if (p.train) drawTrain(c, s, t, p, s.W * (p.trainX ?? 0.62), s.H * 0.84, p.trainScale ?? 1);
}

function terminalCard(c, s, x, y, w, hgt, title, lines, k) {
  if (k <= 0) return;
  c.save(); c.globalAlpha = clamp(k); c.translate(x, y);
  c.fillStyle = 'rgba(10,14,22,0.94)'; rrect(c, 0, 0, w, hgt, 18 * s.u); c.fill();
  c.strokeStyle = 'rgba(120,160,220,0.7)'; c.lineWidth = 2.5 * s.u; rrect(c, 0, 0, w, hgt, 18 * s.u); c.stroke();
  c.fillStyle = '#1b2434'; rrect(c, 0, 0, w, 52 * s.u, 18 * s.u); c.fill();
  c.fillStyle = '#ff5f57'; circle(c, 30 * s.u, 26 * s.u, 8 * s.u); c.fill();
  c.fillStyle = '#febc2e'; circle(c, 58 * s.u, 26 * s.u, 8 * s.u); c.fill();
  c.fillStyle = '#28c840'; circle(c, 86 * s.u, 26 * s.u, 8 * s.u); c.fill();
  c.font = `600 ${24 * s.u}px Mono`; c.fillStyle = '#9fb4d8'; c.textAlign = 'left';
  c.fillText(title || 'terminal', 116 * s.u, 34 * s.u);
  c.font = `500 ${27 * s.u}px Mono`;
  (lines || []).forEach((ln, i) => {
    c.fillStyle = ln.startsWith('$') ? '#7ee787' : ln.startsWith('>') ? '#79b8ff' : '#d6deeb';
    c.fillText(ln, 26 * s.u, (96 + i * 40) * s.u);
  });
  c.restore();
}

// giant yellow slam number/text in the middle
function slam(c, s, t, text, atWord, color = '#ffd21f') {
  if (!text) return;
  const at = atWord ? s.at(atWord, 0, 0.6) : 0.6;
  const k = ease.back(seg(t, at, at + 0.35), 2.4);
  if (k <= 0) return;
  const f = fit(c, String(text), (z) => `900 ${z}px Archivo`, s.W * 0.9, 1, 200 * s.u, 60 * s.u);
  c.save(); c.translate(s.W / 2, s.H * 0.42); c.scale(k, k); c.rotate(-0.03);
  c.font = `900 ${f.size}px Archivo`; c.textAlign = 'center'; c.lineJoin = 'round';
  c.lineWidth = f.size * 0.24; c.strokeStyle = 'rgba(15,10,0,0.9)';
  c.strokeText(f.lines[0] || '', 0, f.size * 0.35);
  c.fillStyle = color; c.fillText(f.lines[0] || '', 0, f.size * 0.35);
  c.restore();
}

// ------------------------------------------------------------------ shared character placement
function heroLayer(c, s, t, p) {
  const enter = ease.back(seg(t, 0.1, 0.9), 1.6);
  const x = s.W * (p.heroX ?? 0.5), groundY = s.H * (p.groundY ?? 0.86);
  const hgt = s.H * (p.heroScale ?? 0.34);
  c.save(); c.globalAlpha = clamp(enter);
  character(c, s, x, groundY - (1 - enter) * 40 * s.u, hgt, {
    t, pose: p.pose || 'idle', flip: !!p.flip, coat: p.coat || COATS[0],
    amp: ampAt(s, t), look: p.look ?? 0,
  });
  c.restore();
  return { x, groundY, hgt };
}

// ------------------------------------------------------------------ templates
export const templates = {
  /** Character scene. p: { set, sky, train, badge, badgeSub, banner, bannerColor, pose, heroX, flip, coat,
      word (big caption word), terminal:{title,lines,at}, slam, slamAt, sub } */
  scene(c, s, t, p) {
    setBg(c, s, t, p);
    const hero = heroLayer(c, s, t, p);
    if (p.terminal) {
      const at = p.terminal.at ? s.at(p.terminal.at, 0, 1.2) : 1.2;
      const k = ease.out(seg(t, at, at + 0.5));
      terminalCard(c, s, s.W * 0.08, s.H * 0.16 - (1 - k) * 30 * s.u, s.W * 0.66, 300 * s.u,
        p.terminal.title, p.terminal.lines, k);
    }
    if (p.slam) slam(c, s, t, p.slam, p.slamAt);
    badge(c, s, p.badge, p.badgeSub, s.life(t, 0.25, 0.5));
    if (p.banner) banner(c, s, p.banner, s.life(t, p.bannerAt ? s.at(p.bannerAt, 0, 0.8) : 0.8, 0.4), p.bannerColor || '#e63329');
    if (p.word !== false) captionWords(c, s, t, { phrase: typeof p.word === 'string' ? p.word : undefined });
    void hero;
  },

  /** Opening: hero big, title card words slam one by one. p: { set, sky, train, badge, lines:[..], sub, pose } */
  hook(c, s, t, p) {
    setBg(c, s, t, p);
    const hgt = s.H * 0.42;
    c.save(); c.globalAlpha = clamp(ease.back(seg(t, 0, 0.7), 1.5));
    character(c, s, s.W * (p.heroX ?? 0.5), s.H * 0.9, hgt, { t, pose: p.pose || 'wow', flip: !!p.flip, coat: p.coat || COATS[0], amp: ampAt(s, t) });
    c.restore();
    const lines = p.lines || [p.title || s.say];
    lines.forEach((ln, i) => {
      const at = s.beat(i, lines.length, 0.4);
      const k = ease.back(seg(t, at, at + 0.3), 2.2);
      if (k <= 0) return;
      const f = fit(c, String(ln).toUpperCase(), (z) => `900 ${z}px Archivo`, s.W * 0.88, 1, 110 * s.u, 44 * s.u);
      c.save(); c.translate(s.W / 2, s.H * (0.2 + i * 0.13)); c.scale(k, k);
      c.font = `900 ${f.size}px Archivo`; c.textAlign = 'center'; c.lineJoin = 'round';
      c.lineWidth = f.size * 0.24; c.strokeStyle = 'rgba(10,12,20,0.92)';
      c.strokeText(f.lines[0] || '', 0, f.size * 0.35);
      c.fillStyle = i === lines.length - 1 ? '#ffd21f' : '#ffffff';
      c.fillText(f.lines[0] || '', 0, f.size * 0.35);
      c.restore();
    });
    badge(c, s, p.badge, p.badgeSub, s.life(t, 0.2, 0.5));
    if (p.sub) {
      c.save(); c.globalAlpha = s.life(t, 1, 0.6);
      const f = fit(c, String(p.sub), (z) => `600 ${z}px Inter`, s.W * 0.8, 2, 44 * s.u, 26 * s.u);
      c.font = `600 ${f.size}px Inter`; c.textAlign = 'center'; c.fillStyle = '#fff';
      c.lineJoin = 'round'; c.lineWidth = 8 * s.u; c.strokeStyle = 'rgba(10,12,20,0.85)';
      f.lines.forEach((L, i) => { c.strokeText(L, s.W / 2, s.H * 0.68 + i * f.size * 1.25); c.fillText(L, s.W / 2, s.H * 0.68 + i * f.size * 1.25); });
      c.restore();
    }
    captionWords(c, s, t, {});
  },

  /** Big stat slam over the set. p: { set, sky, train, value, label, sub, at } */
  stat(c, s, t, p) {
    setBg(c, s, t, p);
    heroLayer(c, s, t, { ...p, heroX: p.heroX ?? 0.18, groundY: 0.9 });
    slam(c, s, t, p.value, p.at);
    if (p.label) {
      const f = fit(c, String(p.label), (z) => `800 ${z}px Inter`, s.W * 0.85, 2, 58 * s.u, 30 * s.u);
      c.save(); c.font = `800 ${f.size}px Inter`; c.textAlign = 'center'; c.lineJoin = 'round';
      c.lineWidth = 10 * s.u; c.strokeStyle = 'rgba(10,12,20,0.9)'; c.fillStyle = '#fff';
      f.lines.forEach((L, i) => { c.strokeText(L, s.W / 2, s.H * 0.6 + i * f.size * 1.2); c.fillText(L, s.W / 2, s.H * 0.6 + i * f.size * 1.2); });
      c.restore();
    }
    badge(c, s, p.badge, p.badgeSub, s.life(t, 0.25, 0.5));
    captionWords(c, s, t, {});
  },

  /** List/steps: chips pop in left-to-right with the character pointing. p: { set, sky, items:[{text,at}], title } */
  steps(c, s, t, p) {
    setBg(c, s, t, p);
    character(c, s, s.W * 0.82, s.H * 0.86, s.H * 0.3, { t, pose: 'point', flip: true, coat: p.coat || COATS[1], amp: ampAt(s, t) });
    const items = p.items || [];
    items.forEach((it, i) => {
      const txt = typeof it === 'string' ? it : it.text;
      const at = (it && it.at) ? s.at(it.at, 0, s.beat(i, items.length, 0.5)) : s.beat(i, items.length, 0.5);
      const k = ease.back(seg(t, at, at + 0.3), 2);
      if (k <= 0) return;
      const y = s.H * (0.3 + i * 0.14);
      c.save(); c.translate(s.W * 0.36, y); c.scale(k, k);
      const f = fit(c, `#${i + 1} ${txt}`, (z) => `800 ${z}px Inter`, s.W * 0.62, 2, 52 * s.u, 28 * s.u);
      const w = Math.min(s.W * 0.66, Math.max(...f.lines.map((L) => { c.font = `800 ${f.size}px Inter`; return c.measureText(L).width; })) + 40 * s.u);
      const hh = f.lines.length * f.size * 1.25 + 24 * s.u;
      c.fillStyle = (i % 2 ? '#ffd21f' : '#ffffff');
      rrect(c, -w / 2, -hh / 2, w, hh, 20 * s.u); c.fill();
      c.strokeStyle = 'rgba(10,12,20,0.85)'; c.lineWidth = 4 * s.u; rrect(c, -w / 2, -hh / 2, w, hh, 20 * s.u); c.stroke();
      c.fillStyle = '#14181f'; c.font = `800 ${f.size}px Inter`; c.textAlign = 'center';
      f.lines.forEach((L, li) => c.fillText(L, 0, -hh / 2 + f.size * (li + 1) * 1.25 - 6 * s.u));
      c.restore();
    });
    badge(c, s, p.badge, p.badgeSub, s.life(t, 0.25, 0.5));
    captionWords(c, s, t, {});
  },

  /** Ending card: hero waves, follow line. p: { set, sky, title, sub, badge } */
  outro(c, s, t, p) {
    setBg(c, s, t, p);
    character(c, s, s.W / 2, s.H * 0.66, s.H * 0.36, { t, pose: 'wow', coat: COATS[2], amp: ampAt(s, t) });
    const f = fit(c, String(p.title || 'FOLLOW FOR MORE'), (z) => `900 ${z}px Archivo`, s.W * 0.86, 2, 100 * s.u, 44 * s.u);
    const k = ease.back(seg(t, 0.4, 0.9), 2);
    if (k > 0) {
      c.save(); c.translate(s.W / 2, s.H * 0.24); c.scale(k, k);
      c.font = `900 ${f.size}px Archivo`; c.textAlign = 'center'; c.lineJoin = 'round';
      c.lineWidth = f.size * 0.22; c.strokeStyle = 'rgba(10,12,20,0.92)';
      f.lines.forEach((L, i) => { c.strokeText(L, 0, i * f.size * 1.1); c.fillStyle = '#ffd21f'; c.fillText(L, 0, i * f.size * 1.1); });
      c.restore();
    }
    if (p.sub) {
      c.save(); c.globalAlpha = s.life(t, 1.2);
      c.font = `700 ${40 * s.u}px Inter`; c.textAlign = 'center'; c.lineJoin = 'round';
      c.lineWidth = 8 * s.u; c.strokeStyle = 'rgba(10,12,20,0.85)'; c.fillStyle = '#fff';
      c.strokeText(String(p.sub), s.W / 2, s.H * 0.76); c.fillText(String(p.sub), s.W / 2, s.H * 0.76);
      c.restore();
    }
    badge(c, s, p.badge, p.badgeSub, s.life(t, 0.25, 0.5));
    captionWords(c, s, t, { size: 72, y: 140 });
  },

  fallback(c, s, t, p) { templates.scene(c, s, t, p); },
};
