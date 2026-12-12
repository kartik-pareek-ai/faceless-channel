// Writes studio/styles/<style>/TEMPLATES.md from the comments above each template, plus a working example
// scene taken from studio/styles/<style>/examples.json.   node studio/bin/docs.mjs [style]
import fs from 'node:fs'; import path from 'node:path';
import { STUDIO } from '../core/page.mjs';
const META = {
  cosmos: ['Cosmos', 'Space, astronomy, physics and calm sleep documentaries. Deep navy space, soft nebulae, lit planets that turn, gold lines and Cormorant Garamond titles.', 'cosmos or calm'],
  warmap: ['War Map', 'Battle documentaries and map explainers on a tilted 3D map. field: a battlefield in field units (x 0-100, y 0-60) with shaded hills, ridges, rivers, roads, forests and villages; armies are blocks of small soldiers with banners and name tags that march, wheel and rout on the narrated word; ground arrows, smoke and a casualty counter. campaign: real coastlines with shaded mountain ranges, coordinates in [lon, lat], routes, commander markers, and for explainers: highlighted countries (dim: true darkens the rest), glowing ribbons for rivers, filled areas, red hand-drawn marker circles with handwritten notes and taped fact cards. Put "era": "ancient" or "medieval" at the top for old battles, "modern" for explainers (dashed country borders). See videos/hero-cannae, hero-hastings and hero-egypt for complete films.', 'epic (battles) or mystery (explainers)'],
  atlas: ['Atlas', 'History, geography, empires, wars, exploration and trade. An antique map with real coastlines (Natural Earth), a red pen for routes and armies, parchment cards. For any film set before today (Rome, the Middle Ages, Napoleon) put `"era": "ancient"` at the top of script.json: modern borders and country names disappear, so only the coast and your own labels show. A single scene can switch back with `"era": "modern"` in its show.', 'warm or epic'],
  casefile: ['Case File', 'True crime, mysteries, disappearances, investigations and cold cases. A desk under one lamp with folders, typed reports, stamps, a cork board with red string, newspapers and letters.', 'mystery'],
  ledger: ['Ledger', 'Business, money, companies, economics and data stories, and explainer or lesson videos (code and image templates). Warm off-white paper, ink-black type, a red and a teal, charts that draw themselves.', 'warm'],
  sketchbook: ['Sketchbook', 'Hand-drawn explainers and what-if stories. Lined notebook paper, pencil-black ink that boils like hand animation, a yellow highlighter and a red pen.', 'warm'],
  chalkboard: ['Chalkboard', 'Science, physics and maths lessons. A smudged slate board, dusty chalk lines, pastel chalk, equations and classic diagrams written as they are explained.', 'warm'],
  blueprint: ['Blueprint', 'How things work, engineering and inventions. Prussian-blue drawing sheets, white linework, dimension lines, meshing gears and exploded parts.', 'warm'],
  manuscript: ['Manuscript', 'Medieval and ancient history as an illuminated book. Vellum, ink, red rubrics, gold initials, vine borders, heraldry, scrolls and ink drawings.', 'calm or epic'],
  abyss: ['Abyss', 'Ocean, nature and wildlife. Water that darkens with depth, a depth gauge, sonar, and glowing jellyfish, anglerfish, whales and fish schools.', 'calm'],
  circuit: ['Circuit', 'Tech, AI and computing. Glowing circuit traces, neon cyan and magenta, neural networks, microchips, terminals and HUD panels.', 'epic'],
  arcade: ['Arcade', 'Gaming and tech history as a 16-bit game. Hard pixels, parallax hills, a running hero, RPG text boxes, bosses, overworld maps and inventories.', 'warm'],
  pulp: ['Pulp', 'Surprising true stories as a vintage comic. Halftone newsprint, heavy panels, yellow captions, speech balloons and bursting sound effects.', 'warm'],
  newsreel: ['Newsreel', 'Twentieth-century history as a 1940s cinema newsreel. Black and white film, grain and flicker, a countdown leader, title cards, footage, headlines and a map.', 'epic'],
  fieldguide: ['Field Guide', 'Wildlife and nature as a naturalist journal. Ink drawings, watercolour washes, handwritten notes, specimen labels and a sketched migration map.', 'warm'],
  diorama: ['Paper Diorama', 'Gentle stories and kids topics in layered paper. Pastel card, soft shadows, pop-up layers, day and night, autumn colours and paper tags.', 'calm'],
  boldtype: ['Bold Type', 'Psychology, philosophy and idea essays in huge kinetic type. Flat colour fields, words that slam in as they are spoken, hard cuts.', 'warm'],
  archive: ['Archive', 'History told with old photographs: sepia prints that drift and zoom, film grain and dust, newspapers that spin in, pinned photo stacks, typed quotes and year cards. Every photo is drawn in code from a scene name.', 'mystery or calm'],
  anime: ['Anime', 'True stories told like an action anime: cel-shaded original characters with big eyes and spiky hair, speed lines, dramatic skies, face-offs, letterboxed close-ups, impact frames and petals.', 'epic'],
  oldmasters: ['Old Masters', 'History as oil painting: brush-stroke skies and hills, regiments with flags and cannon smoke, framed portraits on a gallery wall, a painted battle plan with sweeping arrows.', 'epic or calm'],
  nightmap: ['Night Map', 'Discoveries, routes and hidden places on a dark glowing map: neon coastlines, red routes that draw themselves, pulsing pins, zooms with crosshairs, lit-up countries and arrows that spread from one place.', 'mystery or epic'],
  doodleages: ['Doodle Ages', 'History acted out by wobbly ink doodle people inside soft painted worlds (desert, temple, forest, harbour, castle, village, snow), with handwritten notes, speech bubbles and red arrows.', 'warm'],
  empire: ['Empire', 'Founder and company stories: big-head caricatures, a business-magazine cover, revenue bars that become skyscrapers, milestone timelines, deals and rivalries, in bold flat colour.', 'warm'],
  cast: ['Toon Cast', 'A recurring cast of three original cartoon characters (Milo, Juno and Bolt the robot) whose mouths move with the narration: they explain, argue, react and point at boards on simple sets.', 'warm'],
  cutpaper: ['Cut Paper', 'Handmade stop-motion: construction-paper cut-outs on kraft card stepped at 12 frames a second, split-pin puppets, a sun on a stick, string tags and paper block charts.', 'warm or calm'],
  storybook: ['Storybook', 'A painted picture book, soft and slow: watercolour illustrations with ink lines, a cloth-bound cover, book pages with a drop capital, a glowing night sky, vignettes and The End.', 'calm'],
  isoworld: ['Isometric', 'Miniature 3D worlds that build themselves: a floating island, a city that grows decade by decade, comparison towers, a factory conveyor and terrain tiles with pins.', 'warm'],
};
const only = process.argv[2];
for (const st of fs.readdirSync(path.join(STUDIO, 'styles'))) {
  if (only && st !== only) continue;
  const file = path.join(STUDIO, 'styles', st, 'style.js'); if (!fs.existsSync(file)) continue;
  const src = fs.readFileSync(file, 'utf8'), ex = fs.existsSync(path.join(STUDIO, 'styles', st, 'examples.json')) ? JSON.parse(fs.readFileSync(path.join(STUDIO, 'styles', st, 'examples.json'), 'utf8')) : {};
  const rows = [...src.matchAll(/\/\*\*((?:(?!\*\/)[\s\S])*?)\*\/\s*\n\s*(\w+)\(c, s, t, p\)/g)].map((m) => ({ name: m[2], doc: m[1].replace(/\s*\n\s*\*?\s*/g, ' ').trim() }));
  const [title, about, music] = META[st] || [st, '', 'cosmos'];
  let md = `# ${title}: templates\n\n${about}\n\nSet \`"style": "${st}"\` in script.json. Suggested music: ${music}.\nEach scene is \`{ "say": "...", "show": { "t": "<template>", ...props } }\`. Props in [brackets] are lists. \`at\` is always a word from that scene's narration.\n\n`;
  md += `| Template | Use it for |\n|---|---|\n` + rows.map((r) => `| \`${r.name}\` | ${r.doc.split(' p:')[0].replace(/\|/g, '/')} |`).join('\n') + '\n\n';
  for (const r of rows) {
    const [what, props] = r.doc.split(/ p: /);
    md += `## ${r.name}\n\n${what.trim()}\n\n` + (props ? `Props: \`${props.trim()}\`\n\n` : '') + (ex[r.name] ? '```json\n' + JSON.stringify(ex[r.name]) + '\n```\n\n' : '');
  }
  fs.writeFileSync(path.join(STUDIO, 'styles', st, 'TEMPLATES.md'), md);
  console.log(`docs: ${st} (${rows.length} templates)`);
}
