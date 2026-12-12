import {build} from 'esbuild';
import {readFile, writeFile} from 'node:fs/promises';
await build({entryPoints:['syntax.js'],bundle:true,minify:true,format:'iife',target:['es2020'],outfile:'../src/rebeca/panel_assets/syntax.js',legalComments:'eof'});
await writeFile('../src/rebeca/panel_assets/syntax.LICENSE.txt', 'Prism 1.30.0 — https://prismjs.com/\n\n'+await readFile('node_modules/prismjs/LICENSE','utf8'));
