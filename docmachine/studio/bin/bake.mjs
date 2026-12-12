// Pre-computes a style's heavy textures once (for example the planet surfaces of cosmos) and saves them as images
// in studio/styles/<style>/textures/, so every render loads them in milliseconds.   node studio/bin/bake.mjs <style>
import fs from 'node:fs'; import path from 'node:path';
import { openPlayer, closeServer, STUDIO, ROOT } from '../core/page.mjs';
const style = process.argv[2]; if (!style) { console.error('usage: node studio/bin/bake.mjs <style>'); process.exit(2); }
const tmp = path.join(ROOT, 'videos', '.bake'); fs.mkdirSync(tmp, { recursive: true });
fs.writeFileSync(path.join(tmp, 'timeline.json'), JSON.stringify({ style, duration: 1, chapters: [], scenes: [{ id: '001', start: 0, dur: 1, show: { t: 'fallback' }, words: [] }] }));
const { browser, page } = await openPlayer(tmp, { w: 320, h: 180, extra: '&bake=1' });
const baked = await page.evaluate(() => window.BAKED);
const out = path.join(STUDIO, 'styles', style, 'textures'); fs.mkdirSync(out, { recursive: true });
for (const [name, url] of Object.entries(baked)) { fs.writeFileSync(path.join(out, name), Buffer.from(url.split(',')[1], 'base64')); console.log('baked', name); }
await browser.close(); closeServer(); fs.rmSync(tmp, { recursive: true, force: true });
process.exit(0);
