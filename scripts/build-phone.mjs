import {build} from 'esbuild';
import {copyFile, mkdir, readdir} from 'node:fs/promises';
import {join} from 'node:path';

// A fresh directory prevents unrelated web/server output entering native assets.
const outdir = process.argv[2] ?? 'dist/phone';
await mkdir(outdir, {recursive: true});
if ((await readdir(outdir)).length) throw Error('Select an empty phone asset directory.');
await build({
  entryPoints: {'phone': 'apps/mobile/phone.js', 'scanner-worker': 'apps/web/src/scanner-worker.js'},
  bundle: true, minify: true, format: 'esm', target: ['chrome89', 'safari15'], outdir
});
const files = {
  'index.html': 'apps/mobile/index.html',
  'phone.css': 'apps/mobile/phone.css',
  'style.css': 'apps/web/assets/style.css',
  'scanner.wasm': 'node_modules/zxing-wasm/dist/reader/zxing_reader.wasm',
  'scanner-licenses.txt': 'apps/web/assets/scanner-licenses.txt'
};
for (const [name, source] of Object.entries(files)) await copyFile(source, join(outdir, name));
