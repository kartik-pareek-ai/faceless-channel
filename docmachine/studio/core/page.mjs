// Opens the player for one video in headless Chrome and waits until it is ready to draw.
import { chromium } from 'playwright-core';
import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';
export const STUDIO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const ROOT = path.resolve(STUDIO, '..');
let server = null;
export async function openPlayer(videoDir, { w = 1920, h = 1080, extra = '' } = {}) {
  server ??= await serve(ROOT);
  const rel = path.relative(ROOT, path.resolve(videoDir)).split(path.sep).join('/');
  const browser = await chromium.launch({ args: [...(process.env.DM_GPU ? [] : ['--disable-gpu', '--disable-accelerated-2d-canvas']), '--font-render-hinting=none', '--force-color-profile=srgb', '--disable-background-timer-throttling'] });
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', (e) => { errors.push(e.message); console.error('[page error]', e.message); });
  page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text().slice(0, 300)); });
  await page.goto(`http://127.0.0.1:${server.port}/studio/player/index.html?v=${encodeURIComponent(rel)}&w=${w}&h=${h}${extra}`);
  await page.waitForFunction(() => window.READY === true || window.FAILED, null, { timeout: 120000 });
  const failed = await page.evaluate(() => window.FAILED);
  if (failed) throw new Error('player failed to start: ' + failed);
  return { browser, page, errors };
}
export function closeServer() { server?.srv.close(); server = null; }
export const arg = (args, k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
