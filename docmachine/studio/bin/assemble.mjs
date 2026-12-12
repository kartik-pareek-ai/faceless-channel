// Joins picture, narration and music into the finished video, then writes the captions and the YouTube pack.
//   node studio/bin/assemble.mjs videos/<slug> [--preview] [--music cosmos|mystery|warm|epic|none] [--music-volume 0.14]
// Output: videos/<slug>/<slug>.mp4 (or preview.mp4), captions.srt, youtube.json
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process';
import { arg, STUDIO } from '../core/page.mjs';
import { plan } from './plan.mjs';

const args = process.argv.slice(2), dir = args[0];
if (!dir) { console.error('usage: node studio/bin/assemble.mjs videos/<slug>'); process.exit(2); }
const preview = args.includes('--preview');
const script = JSON.parse(fs.readFileSync(path.join(dir, 'script.json'), 'utf8'));
const { tl } = plan(dir);
const slug = path.basename(path.resolve(dir));
const work = path.join(dir, '.assemble'); fs.mkdirSync(work, { recursive: true });
const ff = (a) => execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...a], { stdio: ['ignore', 'inherit', 'inherit'] });
const video = path.join(dir, preview ? 'renders-preview' : 'renders', 'video.mp4');
if (!fs.existsSync(video)) { console.error(`no ${video}: run the render step first`); process.exit(1); }

// ---- 1. narration track: every scene's voice, placed at its start and padded to its exact length ----
console.log('assemble: building the narration track');
const list = [];
for (const sc of tl.scenes) {
  const seg = path.join(work, sc.id + '.wav'), src = path.join(dir, 'voice', sc.id + '.wav'), d = sc.dur.toFixed(3);
  if (fs.existsSync(src) && sc.say) {
    const ms = Math.round(sc.voiceAt * 1000);
    ff(['-i', src, '-af', `adelay=${ms}:all=1,apad=whole_dur=${d}`, '-t', d, '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', seg]);
  } else ff(['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono', '-t', d, '-c:a', 'pcm_s16le', seg]);
  list.push(`file '${sc.id}.wav'`);
}
fs.writeFileSync(path.join(work, 'list.txt'), list.join('\n'));
const voice = path.join(work, 'voice.wav');
ff(['-f', 'concat', '-safe', '0', '-i', path.join(work, 'list.txt'), '-c', 'copy', voice]);

// ---- 2. music under the voice, ducked while the narrator speaks, then loudness to YouTube's -14 LUFS ----
const mood = arg(args, '--music', script.music || 'cosmos'), vol = arg(args, '--music-volume', String(script.musicVolume ?? 0.14));
const musicFile = mood === 'none' ? null : [path.join(dir, mood), path.join(STUDIO, 'music', mood + '.wav')].find((f) => fs.existsSync(f));
const mix = path.join(work, 'mix.m4a'), D = tl.duration.toFixed(3);
console.log(`assemble: mixing (music: ${musicFile ? path.basename(musicFile) : 'none'})`);
if (musicFile) {
  ff(['-i', voice, '-stream_loop', '-1', '-i', musicFile, '-filter_complex',
    `[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=${vol},afade=t=in:d=3,afade=t=out:st=${Math.max(0, tl.duration - 5).toFixed(2)}:d=5[m];` +
    `[0:a]aformat=channel_layouts=stereo,asplit=2[v][sc];[m][sc]sidechaincompress=threshold=0.03:ratio=4:attack=80:release=900[md];` +
    `[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]`,
    '-map', '[out]', '-t', D, '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', mix]);
} else ff(['-i', voice, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ac', '2', '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', mix]);

// ---- 3. mux ----
const out = path.join(dir, preview ? 'preview.mp4' : slug + '.mp4');
ff(['-i', video, '-i', mix, '-map', '0:v', '-map', '1:a', '-c', 'copy', '-shortest', '-movflags', '+faststart', out]);

// ---- 4. captions.srt (42 characters a line, 2 lines, up to 6 seconds a cue) ----
const ts = (x) => { const ms = Math.round(x * 1000), h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60; return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(ms % 1000).padStart(3, '0')}`; };
const cues = [];
for (const sc of tl.scenes) {
  let cue = [];
  const flush = () => { if (!cue.length) return; cues.push({ a: sc.start + cue[0].s, b: sc.start + cue[cue.length - 1].e, text: lines(cue.map((w) => w.w).join(' ')) }); cue = []; };
  sc.words.forEach((w, i) => {
    const next = sc.words[i + 1], text = [...cue, w].map((x) => x.w).join(' ');
    if (cue.length && (text.length > 84 || w.e - cue[0].s > 6)) flush();
    cue.push(w);
    if (/[.!?]$/.test(w.w) || (next && next.s - w.e > 0.8)) flush();
  });
  flush();
}
function lines(t) { if (t.length <= 42) return t; const mid = t.length / 2; let best = -1; for (let i = 0; i < t.length; i++) if (t[i] === ' ' && (best < 0 || Math.abs(i - mid) < Math.abs(best - mid))) best = i; return best < 0 ? t : t.slice(0, best) + '\n' + t.slice(best + 1); }
fs.writeFileSync(path.join(dir, 'captions.srt'), cues.map((c, i) => `${i + 1}\n${ts(c.a)} --> ${ts(Math.max(c.b, c.a + 0.8))}\n${c.text}\n`).join('\n'));

// ---- 5. youtube.json: title, description with chapters, tags ----
const long = tl.duration >= 3600, stamp = (x) => { const s = Math.floor(x), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, ss = String(s % 60).padStart(2, '0'); return long ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${String(Math.floor(s / 60)).padStart(2, '0')}:${ss}`; };
let chs = tl.chapters.map((c) => ({ ...c })); chs[0].start = 0;
chs = chs.filter((c, i) => i === 0 || c.start - chs[i - 1].start >= 10);
const yt = script.youtube || {};
const desc = [(yt.hook || script.description || '').replace(/[<>]/g, ''), '', ...(chs.length >= 3 ? ['Chapters:', ...chs.map((c) => `${stamp(c.start)} ${c.title}`), ''] : []), yt.footer || 'Every frame of this video was drawn in code. Narration: Kokoro (open model).'].join('\n').slice(0, 5000);
let tags = [...new Set([...(yt.tags || []), ...tl.chapters.map((c) => c.title.toLowerCase())])], len = 0;
tags = tags.filter((t) => (len += t.length + (t.includes(' ') ? 3 : 1)) <= 500).slice(0, 30);
fs.writeFileSync(path.join(dir, 'youtube.json'), JSON.stringify({ title: (yt.title || script.title).replace(/[<>]/g, '').slice(0, 100), description: desc, tags, chapters: chs.map((c) => ({ at: stamp(c.start), title: c.title })) }, null, 2));
const mins = Math.floor(tl.duration / 60), secs = Math.round(tl.duration % 60);
console.log(`assemble: done -> ${out}  (${mins}:${String(secs).padStart(2, '0')}), captions.srt, youtube.json`);
