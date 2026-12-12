// Builds timeline.json from script.json and the voice files: when every scene starts, how long it lasts,
// and the time of every word inside it.   usage: node studio/bin/plan.mjs videos/<slug>
import fs from 'node:fs'; import path from 'node:path';
export function plan(dir) {
  const script = JSON.parse(fs.readFileSync(path.join(dir, 'script.json'), 'utf8'));
  const LEAD = script.lead ?? 0.35, PAUSE = script.pause ?? 0.55, CH_GAP = script.chapterGap ?? 1.2;
  const scenes = [], chapters = [], missing = []; let t = 0, n = 0;
  script.chapters.forEach((ch, ci) => {
    chapters.push({ title: ch.title, start: +t.toFixed(3) });
    ch.scenes.forEach((sc, k) => {
      n++; const id = String(n).padStart(3, '0'), vf = path.join(dir, 'voice', id + '.json');
      let voiceDur = 0, words = [];
      if (sc.say && sc.say.trim()) {
        if (fs.existsSync(vf)) { const v = JSON.parse(fs.readFileSync(vf, 'utf8')); voiceDur = v.dur; words = v.words.map((w) => ({ w: w.w, s: +(w.s + LEAD).toFixed(3), e: +(w.e + LEAD).toFixed(3) })); }
        else { missing.push(id); voiceDur = sc.say.split(/\s+/).length / 2.5; }   // estimate: 150 words a minute
      }
      const last = k === ch.scenes.length - 1;
      const dur = Math.max(sc.min ?? 2.5, LEAD + voiceDur + (sc.hold ?? 0) + (last ? CH_GAP : PAUSE));
      scenes.push({ id, chapter: ci, start: +t.toFixed(3), dur: +dur.toFixed(3), voiceAt: LEAD, voiceDur: +(voiceDur + LEAD).toFixed(3), say: sc.say || '', show: sc.show || { t: 'fallback' }, words });
      t += dur;
    });
  });
  const tl = { title: script.title, style: script.style, ...(script.era ? { era: script.era } : {}), aspect: script.aspect || '16:9', duration: +t.toFixed(3), chapters, scenes };
  fs.writeFileSync(path.join(dir, 'timeline.json'), JSON.stringify(tl));
  return { tl, missing };
}
if (process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, '$1'))) {
  const dir = process.argv[2]; if (!dir) { console.error('usage: node studio/bin/plan.mjs videos/<slug>'); process.exit(2); }
  const { tl, missing } = plan(dir);
  const m = Math.floor(tl.duration / 60), s = Math.round(tl.duration % 60);
  console.log(`timeline: ${tl.scenes.length} scenes in ${tl.chapters.length} chapters, ${m}:${String(s).padStart(2, '0')} long`);
  if (missing.length) console.log(`  (${missing.length} scenes have no voice yet, so their length is a guess: run the voice step)`);
}
