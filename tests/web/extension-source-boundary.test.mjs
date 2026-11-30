import assert from 'node:assert/strict';
import {mkdir,mkdtemp,rm,symlink,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import test from 'node:test';
import {readPublicExtension} from '../../scripts/extension-source-boundary.mjs';

const extension='apps/retailer-extension/';
const web='apps/web/assets/';
const tokens=':root { --om-brand-ink: #214638; }\n';
const extensionNames=['manifest.json','popup.html','popup.css','offmenu-tokens.css','popup.js','README.md','icons/icon-16.png','icons/icon-48.png','icons/icon-128.png'];

async function fixture(t){
  const root=await mkdtemp(join(tmpdir(),'offmenu-public-extension-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const write=async (name,data)=>{
    const path=join(root,name);
    await mkdir(dirname(path),{recursive:true});
    await writeFile(path,data);
  };
  await Promise.all(extensionNames.map(name=>write(extension+name,name==='offmenu-tokens.css'?tokens:name)));
  await write(web+'offmenu-tokens.css',tokens);
  await write(web+'icon.svg','<svg></svg>');
  return {root,write};
}

test('reads only the public archive allowlist with byte-exact shared tokens',async t=>{
  const {root,write}=await fixture(t);
  await write(extension+'unshipped.txt','not public');
  const files=new Map(await readPublicExtension(root));
  assert.deepEqual([...files.keys()],[...extensionNames,'icon.svg']);
  assert.equal(Buffer.from(files.get('offmenu-tokens.css'),'base64').toString(),tokens);
});

test('rejects divergent tokens even from the expected regular path',async t=>{
  const {root,write}=await fixture(t);
  await write(extension+'offmenu-tokens.css',tokens+' ');
  await assert.rejects(readPublicExtension(root),/tokens differ from canonical/);
});

test('rejects tokens symlinked outside the allowlist even with identical bytes',async t=>{
  const {root,write}=await fixture(t);
  await write('unshipped.css',tokens);
  const path=join(root,extension+'offmenu-tokens.css');
  await rm(path);
  await symlink(join(root,'unshipped.css'),path);
  await assert.rejects(readPublicExtension(root),/Unexpected public extension source path/);
});

test('rejects a redirected canonical stylesheet',async t=>{
  const {root,write}=await fixture(t);
  await write('unshipped.css',tokens);
  const path=join(root,web+'offmenu-tokens.css');
  await rm(path);
  await symlink(join(root,'unshipped.css'),path);
  await assert.rejects(readPublicExtension(root),/Unexpected public extension source path/);
});

test('rejects authoring content before it can reach the archive',async t=>{
  const {root,write}=await fixture(t);
  await write(extension+'popup.html','<!-- impeccable-live-start -->');
  await assert.rejects(readPublicExtension(root),/private authoring material/);
});
