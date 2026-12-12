// Times how long each scene takes to draw (first frame = setup cost, then the average of the next frames).
//   node studio/bin/bench.mjs videos/<slug> [--size 1920x1080] [--frames 8]
import { openPlayer, closeServer, arg } from '../core/page.mjs';
import { plan } from './plan.mjs';
const args = process.argv.slice(2), dir = args[0];
const { tl } = plan(dir);
const [W, H] = arg(args, '--size', '1920x1080').split('x').map(Number), N = +arg(args, '--frames', 8);
const { browser, page } = await openPlayer(dir, { w: W, h: H });
let total = 0;
for (const sc of tl.scenes) {
  const r = await page.evaluate(([a, n]) => { const t0 = performance.now(); window.render(a); const first = performance.now() - t0; const t1 = performance.now();
    for (let i = 1; i <= n; i++) window.render(a + i / 30); const avg = (performance.now() - t1) / n;
    const t2 = performance.now(); document.getElementById('c').toDataURL('image/jpeg', 0.94); return { first, avg, enc: performance.now() - t2 }; }, [sc.start + sc.dur * 0.5, N]);
  total += r.avg;
  console.log(`${sc.id} ${(sc.show?.t || '').padEnd(10)} setup ${r.first.toFixed(0).padStart(5)} ms   frame ${r.avg.toFixed(1).padStart(6)} ms   jpeg ${r.enc.toFixed(1)} ms`);
}
console.log(`average draw ${(total / tl.scenes.length).toFixed(1)} ms per frame`);
await browser.close(); closeServer();
process.exit(0);
