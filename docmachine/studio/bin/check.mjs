// Checks that everything the studio needs is installed, and fetches the free Kokoro voice model.
//   node studio/bin/check.mjs           check only
//   node studio/bin/check.mjs --fetch   also download the voice model (about 350 MB, once)
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync, spawnSync } from 'node:child_process';
import { STUDIO } from '../core/page.mjs';
const ok = (m) => console.log('  ok    ' + m), bad = (m, fix) => { console.log('  MISSING ' + m + '\n          fix: ' + fix); problems++; };
let problems = 0;
console.log('Documentary Machine: checking your setup\n');
const major = +process.versions.node.split('.')[0]; major >= 20 ? ok(`Node ${process.versions.node}`) : bad(`Node 20 or newer (you have ${process.versions.node})`, 'install Node LTS from nodejs.org');
try { execFileSync('ffmpeg', ['-version'], { stdio: 'ignore' }); ok('FFmpeg'); } catch { bad('FFmpeg', 'Windows: winget install Gyan.FFmpeg   Mac: brew install ffmpeg   then open a new terminal'); }
try { await import('playwright-core'); ok('playwright-core'); } catch { bad('playwright-core', 'run: npm install   (inside the studio folder)'); }
try { const { chromium } = await import('playwright-core'); const b = await chromium.launch(); await b.close(); ok('headless Chrome'); } catch { bad('headless Chrome', 'run: npx playwright install chromium-headless-shell'); }
const py = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const r = spawnSync(py, ['-c', 'import kokoro_onnx, faster_whisper, soundfile, numpy, scipy; print("ok")'], { encoding: 'utf8' });
r.stdout?.includes('ok') ? ok(`Python voice packages (${py})`) : bad('Python voice packages', `${py} -m pip install kokoro-onnx faster-whisper soundfile numpy scipy`);
const models = path.join(STUDIO, 'models'), files = { 'kokoro-v1.0.onnx': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx', 'voices-v1.0.bin': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin' };
fs.mkdirSync(models, { recursive: true });
for (const [f, url] of Object.entries(files)) {
  const p = path.join(models, f);
  if (fs.existsSync(p) && fs.statSync(p).size > 1e6) { ok(`voice model ${f}`); continue; }
  if (!process.argv.includes('--fetch')) { bad(`voice model ${f}`, 'run: node studio/bin/check.mjs --fetch'); continue; }
  console.log(`  downloading ${f} ...`); const res = await fetch(url); if (!res.ok) { bad(f, `download failed (${res.status}); get it from ${url}`); continue; }
  fs.writeFileSync(p, Buffer.from(await res.arrayBuffer())); ok(`voice model ${f} (downloaded)`);
}
const music = fs.readdirSync(path.join(STUDIO, 'music')).filter((f) => f.endsWith('.wav'));
music.length ? ok(`music beds: ${music.map((f) => f.replace('.wav', '')).join(', ')}`) : bad('music beds', `${py} studio/bin/music.py`);
console.log(problems ? `\n${problems} thing(s) to fix. Fix them, then run this again.` : '\nEverything is ready. Make your first film:  node studio/bin/make.mjs videos/demo');
