// Strips TypeScript types into dist/ and turns timeline.json into src/timeline.ts.
import { stripTypeScriptTypes } from 'node:module';
import { readFileSync, writeFileSync, mkdirSync, readdirSync, copyFileSync } from 'node:fs';
import { join } from 'node:path';
const root = import.meta.dirname;
writeFileSync(join(root, 'src', 'timeline.ts'), '// generated from timeline.json by build.mjs\nexport const TL: any = ' + readFileSync(join(root, 'timeline.json'), 'utf8') + ';\n');
for (const dir of ['lib', 'src']) {
  mkdirSync(join(root, 'dist', dir), { recursive: true });
  for (const f of readdirSync(join(root, dir)).filter((n) => n.endsWith('.ts'))) {
    const js = stripTypeScriptTypes(readFileSync(join(root, dir, f), 'utf8'), { mode: 'strip' }).replace(/(from\s+['"][^'"]+)\.ts(['"])/g, '$1.js$2');
    writeFileSync(join(root, 'dist', dir, f.replace(/\.ts$/, '.js')), js);
  }
}
copyFileSync(join(root, 'index.html'), join(root, 'dist', 'index.html'));
mkdirSync(join(root, 'dist', 'fonts'), { recursive: true });
for (const f of readdirSync(join(root, 'fonts'))) copyFileSync(join(root, 'fonts', f), join(root, 'dist', 'fonts', f));
console.log('built');
