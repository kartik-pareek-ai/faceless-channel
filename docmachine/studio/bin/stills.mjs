// Contact sheet: one still from every scene (or chosen scenes), so bad scenes show up in one look before a long render.
//   node studio/bin/stills.mjs videos/<slug> [--scenes 3,7,12] [--at 0.6] [--size 960x540] [--cols 4] [--keep]
// --at is the point inside each scene (0..1, default 0.6). --keep also saves each still as stills/NNN.jpg.
import fs from 'node:fs'; import path from 'node:path';
import { openPlayer, closeServer, arg } from '../core/page.mjs';
import { plan } from './plan.mjs';

const args = process.argv.slice(2), dir = args[0];
if (!dir) { console.error('usage: node studio/bin/stills.mjs videos/<slug>'); process.exit(2); }
const { tl } = plan(dir);
const [W, H] = arg(args, '--size', '960x540').split('x').map(Number), at = +arg(args, '--at', 0.6);
const pick = arg(args, '--scenes', null), ids = pick ? pick.split(',').map((x) => x.trim().padStart(3, '0')) : null;
const scenes = tl.scenes.filter((s) => !ids || ids.includes(s.id));
const cols = +arg(args, '--cols', scenes.length > 60 ? 10 : scenes.length > 20 ? 5 : 4), keep = args.includes('--keep');
const { browser, page, errors } = await openPlayer(dir, { w: W, h: H });
if (keep) fs.mkdirSync(path.join(dir, 'stills'), { recursive: true });
const cw = scenes.length > 60 ? 384 : 480, ch = Math.round(cw * H / W);
await page.evaluate(([n, cols, cw, ch]) => { const c = new OffscreenCanvas(cols * cw, Math.ceil(n / cols) * ch); window.__sheet = c; const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, c.width, c.height); }, [scenes.length, cols, cw, ch]);
for (const [i, sc] of scenes.entries()) {
  const t = sc.start + Math.min(sc.dur - 0.3, Math.max(0.2, sc.dur * at));
  const b64 = await page.evaluate(([t, i, cols, cw, ch, label, keep]) => {
    window.render(t); const src = document.getElementById('c'), g = window.__sheet.getContext('2d'), x = (i % cols) * cw, y = Math.floor(i / cols) * ch;
    g.imageSmoothingQuality = 'high'; g.drawImage(src, x, y, cw, ch);
    g.font = '600 15px Mono, monospace'; const w = g.measureText(label).width + 12; g.fillStyle = 'rgba(0,0,0,.65)'; g.fillRect(x + 6, y + 6, w, 22); g.fillStyle = '#fff'; g.fillText(label, x + 12, y + 22);
    return keep ? src.toDataURL('image/jpeg', 0.9).slice(23) : null;
  }, [t, i, cols, cw, ch, `${sc.id} ${sc.show?.t || ''}`, keep]);
  if (b64) fs.writeFileSync(path.join(dir, 'stills', `${sc.id}.jpg`), Buffer.from(b64, 'base64'));
}
const sheetB64 = await page.evaluate(async () => { const b = await window.__sheet.convertToBlob({ type: 'image/jpeg', quality: 0.85 }); return await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1]); r.readAsDataURL(b); }); });
fs.writeFileSync(path.join(dir, 'sheet.jpg'), Buffer.from(sheetB64, 'base64'));
await browser.close(); closeServer();
console.log(`stills: ${scenes.length} scenes -> ${path.join(dir, 'sheet.jpg')}${errors.length ? `  (${errors.length} page errors, see above)` : ''}`);
process.exit(0);
