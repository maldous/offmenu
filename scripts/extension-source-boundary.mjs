import {lstat,readFile,realpath} from 'node:fs/promises';
import {resolve} from 'node:path';
import {assertNoPublicAuthoring} from './public-html-boundary.mjs';

const extensionDir='apps/retailer-extension';
const canonicalTokens='apps/web/assets/offmenu-tokens.css';
const extensionFiles=['manifest.json','popup.html','popup.css','offmenu-tokens.css','popup.js','README.md','icons/icon-16.png','icons/icon-48.png','icons/icon-128.png'];
const extensionPaths=[
  ...extensionFiles.map(name=>[name,extensionDir+'/'+name]),
  ['icon.svg','apps/web/assets/icon.svg'],
];

export async function readPublicExtension(root=process.cwd()){
  const canonicalRoot=await realpath(root);
  async function readRegular(path){
    const source=resolve(canonicalRoot,path);
    if(await realpath(source)!==source || !(await lstat(source)).isFile()){
      throw new Error('Unexpected public extension source path.');
    }
    return readFile(source);
  }

  const tokens=await readRegular(canonicalTokens);
  const files=[];
  for(const [name,path] of extensionPaths){
    const bytes=await readRegular(path);
    // The extension checkout must also work without symlink support.
    // The web asset is the source of truth for this tracked portable copy.
    if(name==='offmenu-tokens.css' && !bytes.equals(tokens)){
      throw new Error('Public extension tokens differ from canonical web tokens.');
    }
    if(!name.endsWith('.png')) assertNoPublicAuthoring(bytes.toString('utf8'));
    files.push([name,bytes.toString('base64')]);
  }
  return files;
}
