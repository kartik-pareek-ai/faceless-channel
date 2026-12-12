// YouTube thumbnails from your own film: one frame of a scene, big words on top, saved as 1280x720 JPGs.
//   node studio/bin/thumb.mjs videos/<slug> --scene 12 --text "IT HAS NO EDGE" [--at 0.7] [--side left|right] [--color #ffd23f]
// Makes three versions (text left, text right, text centred with a dark band) as thumb-1.jpg, thumb-2.jpg, thumb-3.jpg.
import fs from 'node:fs'; import path from 'node:path';
import { openPlayer, closeServer, arg } from '../core/page.mjs';
import { plan } from './plan.mjs';
const args = process.argv.slice(2), dir = args[0];
if (!dir || !args.includes('--text')) { console.error('usage: node studio/bin/thumb.mjs videos/<slug> --scene 12 --text "TWO TO FOUR WORDS"'); process.exit(2); }
const { tl } = plan(dir);
const id = String(arg(args, '--scene', '1')).padStart(3, '0'), sc = tl.scenes.find((s) => s.id === id) || tl.scenes[0];
const at = +arg(args, '--at', 0.7), text = arg(args, '--text', ''), color = arg(args, '--color', '#ffd23f');
const { browser, page } = await openPlayer(dir, { w: 1280, h: 720 });
const layouts = ['left', 'right', 'band'];
for (const [i, lay] of layouts.entries()) {
  const b64 = await page.evaluate(({ t, text, color, lay }) => {
    window.render(t); const c = document.getElementById('c').getContext('2d'), W = 1280, H = 720;
    const words = text.toUpperCase().split(/\s+/), lines = []; let cur = '';
    c.font = '400 120px Anton'; for (const w of words) { const tr = cur ? cur + ' ' + w : w; if (c.measureText(tr).width > (lay === 'band' ? 1100 : 640) && cur) { lines.push(cur); cur = w; } else cur = tr; } lines.push(cur);
    let size = 150; c.font = `400 ${size}px Anton`; while (size > 60 && (lines.length * size * 1.0 > 520 || lines.some((l) => c.measureText(l).width > (lay === 'band' ? 1180 : 660)))) { size -= 6; c.font = `400 ${size}px Anton`; }
    if (lay === 'band') { c.fillStyle = 'rgba(0,0,0,.55)'; c.fillRect(0, H - lines.length * size - 80, W, lines.length * size + 80); }
    else { const g = c.createLinearGradient(lay === 'left' ? 0 : W, 0, lay === 'left' ? W * 0.7 : W * 0.3, 0); g.addColorStop(0, 'rgba(0,0,0,.75)'); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.fillRect(0, 0, W, H); }
    c.textBaseline = 'alphabetic'; c.lineJoin = 'round';
    lines.forEach((l, k) => { const x = lay === 'left' ? 60 : lay === 'right' ? W - 60 : W / 2, y = lay === 'band' ? H - 40 - (lines.length - 1 - k) * size : H / 2 - (lines.length * size) / 2 + (k + 0.85) * size;
      c.textAlign = lay === 'left' ? 'left' : lay === 'right' ? 'right' : 'center'; c.lineWidth = size * 0.12; c.strokeStyle = '#000'; c.strokeText(l, x, y); c.fillStyle = k === lines.length - 1 ? color : '#fff'; c.fillText(l, x, y); });
    return document.getElementById('c').toDataURL('image/jpeg', 0.92).slice(23);
  }, { t: sc.start + sc.dur * at, text, color, lay });
  fs.writeFileSync(path.join(dir, `thumb-${i + 1}.jpg`), Buffer.from(b64, 'base64'));
}
await browser.close(); closeServer();
console.log(`thumb: thumb-1.jpg, thumb-2.jpg, thumb-3.jpg in ${dir} (from scene ${sc.id}). Check them at phone size next to other videos in your niche.`);
process.exit(0);
