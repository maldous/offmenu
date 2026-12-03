import { copyFile, readFile, writeFile } from 'node:fs/promises';
import { build } from 'esbuild';
import { publicHTML } from './public-html-boundary.mjs';

// The production-derived scanner is composed separately from the public app.
const output = 'dist/production-scanner';
await build({
  entryPoints: {
    'shelf-scanner': 'apps/web/src/production-scanner/shelf-scanner.js',
    'production-scanner-worker': 'apps/web/src/production-scanner/scanner-worker.js',
  },
  bundle: true,
  minify: true,
  format: 'esm',
  outdir: output,
});
const html = await readFile('apps/web/assets/shelf-scanner.html', 'utf8');
await writeFile(output + '/shelf-scanner.html', publicHTML(html));
await copyFile('apps/web/src/scanner-theme-init.js', output + '/scanner-theme-init.js');
await copyFile('node_modules/zxing-wasm/dist/reader/zxing_reader.wasm', output + '/scanner.wasm');
for (const asset of [
  'icon.svg', 'offmenu-system.css', 'offmenu-tokens.css',
  'scanner-balanced-final.svg', 'scanner-balanced-final-dark.svg',
  'scanner-roboto-regular.woff2', 'scanner-roboto-bold.woff2',
  'scanner-font-license.txt', 'scanner-licenses.txt',
]) {
  await copyFile('apps/web/assets/' + asset, output + '/' + asset);
}
