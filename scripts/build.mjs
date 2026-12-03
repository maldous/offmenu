import {isPublicCatalogueHeld} from '../apps/web/src/public-catalogue-boundary.js';
import {workerRuntimeBuildOptions} from './worker-build-options.mjs';
import {readPublicExtension} from './extension-source-boundary.mjs';
import {extensionBuildOptions} from './extension-build-options.mjs';
import {assertNoPublicAuthoring,publicHTML} from './public-html-boundary.mjs';
import {execFileSync} from 'node:child_process';
import {build} from 'esbuild';
import {readFile,writeFile,mkdir,mkdtemp,open,rm} from 'node:fs/promises';
import {join} from 'node:path';
execFileSync('node',['scripts/i18n-catalogue.mjs','--check'],{stdio:'inherit'});
await build({entryPoints:['deploy/auth-return/i18n-source.js'],bundle:true,minify:true,outfile:'deploy/auth-return/i18n.js'});
await build(extensionBuildOptions);
await mkdir('dist',{recursive:true});
await build({entryPoints:['apps/web/src/sw.js'],bundle:true,minify:true,format:'iife',outfile:'dist/sw.js'});
await build({entryPoints:['apps/web/src/data-workspace.js'],bundle:true,minify:true,format:'esm',outfile:'dist/data-workspace.js'});
await build({entryPoints:['apps/web/src/app.js'],bundle:true,minify:true,format:'esm',outfile:'dist/app.js'});
const extensionFiles=await readPublicExtension();
const extensionInputDirectory=await mkdtemp(join('dist','.retailer-extension-input-'));
const extensionInput=join(extensionInputDirectory,'payload.json');
try {
await writeFile(extensionInput,JSON.stringify(extensionFiles),{mode:0o600});
execFileSync('python3',['-c',`
import base64,json,sys,zipfile
with open(sys.argv[1], 'rb') as source:
    extension_files=json.load(source)
with zipfile.ZipFile('dist/retailer-extension.zip','w') as archive:
    for name,data in extension_files:
        entry = zipfile.ZipInfo('offmenu-retailer-extension/'+name)
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry,base64.b64decode(data),compress_type=zipfile.ZIP_DEFLATED)
`,extensionInput],{stdio:'inherit'});
} finally {
  await rm(extensionInputDirectory,{recursive:true,force:true});
}
await build({entryPoints:['apps/web/src/scanner-worker.js'],bundle:true,minify:true,format:'esm',outfile:'dist/scanner-worker.js'});
await build({entryPoints:['apps/web/src/shelf-scanner.js'],bundle:true,minify:true,format:'esm',outfile:'dist/shelf-scanner.js'});
await build({entryPoints:['apps/web/src/scanner-three.js'],bundle:true,minify:true,format:'esm',outfile:'dist/scanner-three.js'});
const assets={};
assets['data-workspace.js']=await readFile('dist/data-workspace.js','utf8');
assets['shelf-scanner.js']=await readFile('dist/shelf-scanner.js','utf8');
assets['scanner-three.js']=await readFile('dist/scanner-three.js','utf8');
for(const file of ['shelf-scanner.html','scanner-balanced-final.svg','scanner-balanced-final-dark.svg','offmenu-system.css','scanner-font-license.txt','offmenu-neon.css','offmenu-neon.svg'])assets[file]=await readFile('apps/web/assets/'+file,'utf8');
for(const file of ['scanner-roboto-regular.woff2','scanner-roboto-bold.woff2'])assets[file]=(await readFile('apps/web/assets/'+file)).toString('base64');
assets['offmenu-neon-material.jpg']=(await readFile('apps/web/assets/offmenu-neon-material.jpg')).toString('base64');
assets['scanner-theme-init.js']=await readFile('apps/web/src/scanner-theme-init.js','utf8');
await writeFile('dist/scanner-theme-init.js',assets['scanner-theme-init.js']);
assets['data-workspace.html']=await readFile('apps/web/assets/data-workspace.html','utf8');
assets['retailer-extension.zip']=(await readFile('dist/retailer-extension.zip')).toString('base64');
for(const file of ['index.html','style.css','offmenu-tokens.css','help.html','help.css','help.js','scanner-licenses.txt','icon.svg','receipt-bars.svg','manifest.webmanifest','manifest-ar.webmanifest'])assets[file]=await readFile('apps/web/assets/'+file,'utf8');
assets['sw.js']=await readFile('dist/sw.js','utf8');
assets['scanner-worker.js']=await readFile('dist/scanner-worker.js','utf8');
assets['scanner.wasm']=(await readFile('node_modules/zxing-wasm/dist/reader/zxing_reader.wasm')).toString('base64');
assets['app.js']=await readFile('dist/app.js','utf8');
for(const name of Object.keys(assets)) if(name.endsWith('.html')) assets[name]=publicHTML(assets[name]);
// Consume the reviewed production scanner's complete build, including its worker.
// Its HTML already passed publicHTML in the production-scanner build.
execFileSync(process.execPath,['scripts/build-production-scanner.mjs'],{stdio:'inherit'});
for(const file of [
  'icon.svg','offmenu-system.css','offmenu-tokens.css','production-scanner-worker.js',
  'scanner-balanced-final-dark.svg','scanner-balanced-final.svg',
  'scanner-font-license.txt','scanner-licenses.txt',
  'scanner-roboto-bold.woff2','scanner-roboto-regular.woff2',
  'scanner-theme-init.js','scanner.wasm','shelf-scanner.html','shelf-scanner.js',
]) {
  const bytes=await readFile('dist/production-scanner/'+file);
  assets[file]=bytes.toString(/\.(wasm|woff2)$/.test(file)?'base64':'utf8');
}
for(const name of Object.keys(assets))if(isPublicCatalogueHeld('/'+name))throw Error('Unadmitted public catalogue asset: '+name);
const template=await readFile('apps/web/server/handler.mjs','utf8');
const sourceCommitDirectory=await mkdtemp(join('dist','.source-commit-'));
const sourceCommitPath=join(sourceCommitDirectory,'head');
let sourceCommit;
try {
  const sourceCommitOutput=await open(sourceCommitPath,'w',0o600);
  try {
    const gitEnvironment=Object.fromEntries(Object.entries(process.env).filter(([name])=>!name.startsWith('GIT_')));
    execFileSync('git',['rev-parse','HEAD'],{cwd:process.cwd(),env:gitEnvironment,stdio:['ignore',sourceCommitOutput.fd,'inherit']});
  } finally {
    await sourceCommitOutput.close();
  }
  sourceCommit=(await readFile(sourceCommitPath,'utf8')).trim();
} finally {
  await rm(sourceCommitDirectory,{recursive:true,force:true});
}
const release={sourceCommit,builtAt:new Date().toISOString()};
const generated='const ASSETS='+JSON.stringify(assets)+';\nconst RELEASE='+JSON.stringify(release)+';\n'+template;
assertNoPublicAuthoring(generated);
await writeFile('apps/web/server/generated.mjs',generated);
const {outputFiles}=await build({...workerRuntimeBuildOptions,entryPoints:['apps/web/server/generated.mjs'],bundle:true,minify:true,format:'esm',platform:'browser',outfile:'dist/worker.mjs',write:false});
if (outputFiles.length!==1) throw new Error('The public Worker build must emit exactly one file.');
assertNoPublicAuthoring(outputFiles[0].text);
await writeFile('dist/worker.mjs',outputFiles[0].contents);
console.log('Built worker with '+Object.keys(assets).length+' assets');
