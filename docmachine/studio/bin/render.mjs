// Renders a video from its timeline, frame by frame, in parallel.
//   node studio/bin/render.mjs videos/<slug> [--workers 4] [--fps 30] [--size 1920x1080] [--preview] [--force]
// The film is cut into chunks (about a minute each, never across a chapter). Each chunk becomes its own MP4
// in renders/, so a crash on chunk 41 of a one-hour film loses one chunk, and re-running skips every chunk
// whose scenes have not changed. The chunks are then joined without re-encoding into renders/video.mp4.
import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto'; import os from 'node:os';
import { spawn, execFileSync } from 'node:child_process';
import { openPlayer, closeServer, arg, STUDIO } from '../core/page.mjs';
import { plan } from './plan.mjs';

const args = process.argv.slice(2), dir = args[0];
if (!dir || !fs.existsSync(path.join(dir, 'script.json'))) { console.error('usage: node studio/bin/render.mjs videos/<slug>  (the folder must hold script.json)'); process.exit(2); }
const preview = args.includes('--preview'), force = args.includes('--force');
const [W, H] = (arg(args, '--size', preview ? '640x360' : '1920x1080')).split('x').map(Number);
const FPS = +arg(args, '--fps', preview ? 12 : 30);
const WORKERS = +arg(args, '--workers', Math.max(1, Math.min(6, Math.floor(os.cpus().length / 3))));
const CHUNK = +arg(args, '--chunk', 60);
const outDir = path.join(dir, preview ? 'renders-preview' : 'renders'); fs.mkdirSync(outDir, { recursive: true });

const { tl, missing } = plan(dir);
if (missing.length && !preview) console.warn(`warning: ${missing.length} scenes have no voice yet; their timing is a guess`);
// a fingerprint of the style's code: changing the engine re-renders what it draws
const styleDir = path.join(STUDIO, 'styles', tl.style);
const styleHash = crypto.createHash('md5');
for (const f of fs.readdirSync(styleDir).sort()) if (/\.(js|json)$/.test(f)) styleHash.update(fs.readFileSync(path.join(styleDir, f)));
for (const f of ['core/kit.js', 'player/film.js']) styleHash.update(fs.readFileSync(path.join(STUDIO, f)));
const STYLE = styleHash.digest('hex');

// ---- cut into chunks ----
const chunks = []; let cur = null;
tl.scenes.forEach((sc, i) => {
  const end = sc.start + sc.dur;
  if (!cur || sc.chapter !== cur.chapter || end - cur.start > CHUNK * 1.5 || (end - cur.start > CHUNK && i < tl.scenes.length - 1 && cur.scenes.length >= 2)) {
    cur = { chapter: sc.chapter, start: sc.start, scenes: [] }; chunks.push(cur);
  }
  cur.scenes.push(i); cur.end = end;
});
chunks.forEach((c, k) => {
  c.name = `c${String(k + 1).padStart(3, '0')}`;
  c.a = Math.round(c.start * FPS); c.b = Math.round(c.end * FPS);
  const near = tl.scenes.slice(Math.max(0, c.scenes[0] - 1), c.scenes[c.scenes.length - 1] + 2);   // neighbours matter for dissolves
  c.hash = crypto.createHash('md5').update(JSON.stringify({ near, W, H, FPS, STYLE, a: c.a, b: c.b })).digest('hex');
});
const manifestFile = path.join(outDir, 'manifest.json');
const manifest = fs.existsSync(manifestFile) ? JSON.parse(fs.readFileSync(manifestFile, 'utf8')) : {};
const todo = chunks.filter((c) => force || manifest[c.name] !== c.hash || !fs.existsSync(path.join(outDir, c.name + '.mp4')));
const totalFrames = todo.reduce((n, c) => n + c.b - c.a, 0);
console.log(`render: ${chunks.length} chunks, ${todo.length} to draw (${totalFrames.toLocaleString('en-US')} frames at ${W}x${H}, ${FPS} fps, ${WORKERS} workers)`);

// ---- workers ----
const t0 = Date.now(); let framesDone = 0, failed = null;
const queue = [...todo];
async function worker(w) {
  if (!queue.length) return;
  const { browser, page } = await openPlayer(dir, { w: W, h: H });
  try {
    while (queue.length && !failed) {
      const c = queue.shift(), tmp = path.join(outDir, `${c.name}.part.mp4`);
      const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
        '-c:v', 'libx264', '-preset', preview ? 'ultrafast' : 'faster', '-crf', preview ? '28' : '21', '-tune', 'animation', '-g', String(FPS * 2),
        '-pix_fmt', 'yuv420p', '-r', String(FPS), '-video_track_timescale', '15360', path.basename(tmp)], { cwd: outDir, stdio: ['pipe', 'inherit', 'inherit'] });
      const closed = new Promise((ok) => ff.on('close', ok));
      for (let f = c.a; f < c.b; f++) {
        const b64 = await page.evaluate((t) => { window.render(t); return document.getElementById('c').toDataURL('image/jpeg', 0.94).slice(23); }, f / FPS);
        if (!ff.stdin.write(Buffer.from(b64, 'base64'))) await new Promise((ok) => ff.stdin.once('drain', ok));
        framesDone++;
        if (framesDone % 300 === 0) {
          const el = (Date.now() - t0) / 1000, rate = framesDone / el, left = (totalFrames - framesDone) / rate;
          console.log(`  ${framesDone.toLocaleString('en-US')}/${totalFrames.toLocaleString('en-US')} frames  ${rate.toFixed(1)} fps  ~${Math.ceil(left / 60)} min left`);
        }
      }
      ff.stdin.end(); const code = await closed;
      if (code !== 0) { failed = `ffmpeg failed on ${c.name}`; break; }
      fs.renameSync(tmp, path.join(outDir, c.name + '.mp4'));
      manifest[c.name] = c.hash; fs.writeFileSync(manifestFile, JSON.stringify(manifest, null, 1));
    }
  } finally { await browser.close(); }
}
await Promise.all([...Array(WORKERS)].map((_, w) => worker(w)));
closeServer();
if (failed) { console.error('render stopped: ' + failed); process.exit(1); }

// ---- join ----
fs.writeFileSync(path.join(outDir, 'list.txt'), chunks.map((c) => `file '${c.name}.mp4'`).join('\n'));
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'list.txt', '-c', 'copy', 'video.mp4'], { cwd: outDir, stdio: 'inherit' });
for (const f of fs.readdirSync(outDir)) if (/^c\d{3}\.mp4$/.test(f) && !chunks.some((c) => c.name + '.mp4' === f)) fs.unlinkSync(path.join(outDir, f));   // chunks of an older cut
const sec = (Date.now() - t0) / 1000;
console.log(`render: done in ${Math.floor(sec / 60)}m ${Math.round(sec % 60)}s -> ${path.join(outDir, 'video.mp4')}`);
process.exit(0);
