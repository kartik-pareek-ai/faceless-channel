// The whole pipeline in one command: voice, timeline, contact sheet, render, assemble.
//   node studio/bin/make.mjs videos/<slug> [--workers 6] [--preview] [--stills-only]
// Every step skips work that is already done, so you can stop it and run it again at any time.
import { spawnSync } from 'node:child_process'; import path from 'node:path';
import { STUDIO } from '../core/page.mjs';
const args = process.argv.slice(2), dir = args[0];
if (!dir) { console.error('usage: node studio/bin/make.mjs videos/<slug>'); process.exit(2); }
const py = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const run = (cmd, a, label) => { console.log(`\n== ${label} ==`); const r = spawnSync(cmd, a, { stdio: 'inherit', env: { ...process.env, PYTHONUTF8: '1' } }); if (r.status !== 0) { console.error(`\n${label} failed. Read the message above, fix it, and run the same command again: finished work is kept.`); process.exit(r.status || 1); } };
const bin = (f) => path.join(STUDIO, 'bin', f), extra = args.slice(1).filter((a) => a !== '--stills-only');
run(py, [bin('voice.py'), dir], '1/5 voice');
run('node', [bin('plan.mjs'), dir], '2/5 timeline');
run('node', [bin('stills.mjs'), dir, '--cols', '5'], '3/5 contact sheet (open sheet.jpg and look at every scene)');
if (args.includes('--stills-only')) process.exit(0);
run('node', [bin('render.mjs'), dir, ...extra], '4/5 render');
run('node', [bin('assemble.mjs'), dir, ...(args.includes('--preview') ? ['--preview'] : [])], '5/5 assemble');
