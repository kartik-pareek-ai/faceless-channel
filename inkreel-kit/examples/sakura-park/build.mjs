// Strips TypeScript types into dist/ (uses the kit's shared lib in ../../lib).
import { stripTypeScriptTypes } from 'node:module';
import { readFileSync, writeFileSync, mkdirSync, readdirSync, copyFileSync } from 'node:fs';
import { join } from 'node:path';
const root = import.meta.dirname;
for (const [from, to] of [[join(root, '../../lib'), 'lib'], [join(root, 'src'), 'src']]) {
  mkdirSync(join(root, 'dist', to), { recursive: true });
  for (const f of readdirSync(from).filter((n) => n.endsWith('.ts'))) {
    const js = stripTypeScriptTypes(readFileSync(join(from, f), 'utf8'), { mode: 'strip' }).replace(/(from\s+['"][^'"]+)\.ts(['"])/g, '$1.js$2');
    writeFileSync(join(root, 'dist', to, f.replace(/\.ts$/, '.js')), js);
  }
}
for (const f of ['index.html', 'sheet.html']) copyFileSync(join(root, f), join(root, 'dist', f));
console.log('built');
