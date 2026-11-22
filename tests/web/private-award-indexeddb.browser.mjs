// Run with PLAYWRIGHT_MODULE pointing to installed playwright and optionally CHROMIUM_EXECUTABLE.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const files=new Set(['/tests/web/fixtures/private-award-indexeddb.mjs',
 '/apps/web/src/private-award-ledger-port.js','/apps/web/src/checkout-award-contract.js','/apps/web/src/achievement-eligibility.js']);
const server=createServer(async(req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'Content-Type':'text/html','Content-Security-Policy':"default-src 'none'; script-src 'self'"});return res.end('<script type=module src="/tests/web/fixtures/private-award-indexeddb.mjs"></script>')}
 if(!files.has(req.url)){res.writeHead(404);return res.end()}
 res.writeHead(200,{'Content-Type':'text/javascript'});res.end(await readFile(new URL('../..'+req.url,import.meta.url)));
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
let browser;
try {
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE||undefined,args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']});
 const url='http://127.0.0.1:'+server.address().port;
 const context=await browser.newContext({serviceWorkers:'block'}), outside=[];
 await context.route('**/*',route=>route.request().url().startsWith(url+'/')?route.continue():(outside.push(route.request().url()),route.abort()));
 const open=async()=>{const p=await context.newPage();await p.goto(url);await p.waitForFunction(()=>window.fixture,{},{timeout:5000});return p};
 const first=await open();
 const id='8a8a8a8a-0000-4000-8000-000000000001';
 await first.evaluate(()=>fixture.consent(true));
 await assert.rejects(first.evaluate(id=>fixture.checkout(id,true),id),/fixture transaction aborted/);
 assert.deepEqual(await first.evaluate(()=>fixture.read()),{consent:true,rows:[]});
 assert.equal(await first.evaluate(id=>fixture.checkout(id),id),'kitchen-shelf-starter-1');
 await first.close();
 const second=await open();
 assert.equal(await second.evaluate(id=>fixture.checkout(id),id),null);
 assert.deepEqual(await second.evaluate(()=>fixture.read()),{consent:true,rows:[{checkoutId:id,awardId:'kitchen-shelf-starter-1'}]});
 await second.evaluate(()=>fixture.consent(false));
 await second.reload();await second.waitForFunction(()=>window.fixture,{},{timeout:5000});
 assert.equal(await second.evaluate(id=>fixture.checkout(id),id.replace(/1$/,'2')),null);
 assert.equal((await second.evaluate(()=>fixture.read())).rows.length,1);
 assert.deepEqual(outside,[]);
 console.log('PASS native IndexedDB abort rollback, second document retry, reload with revoked consent, and zero external attempts');
} finally {await browser?.close();await new Promise(resolve=>server.close(resolve))}
