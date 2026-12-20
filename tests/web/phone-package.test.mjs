import {test} from 'node:test';
import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {mkdtemp, readFile, readdir, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {runInNewContext} from 'node:vm';

test('phone package includes a working offline retail decoder and the Guest entry point', async t => {
  const output = await mkdtemp(join(tmpdir(), 'offmenu-phone-'));
  t.after(() => rm(output, {recursive: true, force: true}));
  await promisify(execFile)(process.execPath, ['scripts/build-phone.mjs', output]);
  assert.deepEqual((await readdir(output)).sort(), [
    'index.html', 'phone.css', 'phone.js', 'scanner-licenses.txt', 'scanner-worker.js', 'scanner.wasm', 'style.css'
  ]);
  const config = JSON.parse(await readFile('apps/mobile/capacitor.config.json', 'utf8'));
  assert.equal(config.webDir, '../../dist/phone');
  const wasm = await readFile(join(output, 'scanner.wasm'));
  const worker = {};
  const requests = [];
  const fetch = async url => {
    requests.push(String(url));
    assert.equal(String(url), '/scanner.wasm');
    return new Response(wasm, {headers: {'Content-Type': 'application/wasm'}});
  };
  const receipt = Promise.withResolvers();
  worker.postMessage = receipt.resolve;
  worker.location = new URL('https://localhost/scanner-worker.js');
  runInNewContext(await readFile(join(output, 'scanner-worker.js'), 'utf8'), {
    self: worker, location: worker.location, fetch, URL, WorkerGlobalScope: class {},
    TextDecoder, TextEncoder, WebAssembly, Response, performance, console
  });
  // EAN-13 4006381333931, with quiet zones at both ends.
  const pattern = '00000000000010100011010100111010111101111010001001011001101010100001010000101000010111010010000101100110101000000000000';
  const width = pattern.length * 4, height = 160;
  const pixels = new Uint8ClampedArray(width * height * 4).fill(255);
  for (let y = 16; y < height - 16; y++) {
    for (let x = 0; x < width; x++) {
      if (pattern[Math.floor(x / 4)] === '1') pixels.fill(0, (y * width + x) * 4, (y * width + x) * 4 + 3);
    }
  }
  await worker.onmessage({data: {id: 7, image: {width, height, data: pixels}, enhance: true}});
  const reply = await receipt.promise;
  assert.equal(reply.error, undefined);
  assert.equal(reply.id, 7);
  assert.ok(reply.results.some(result => result.text === '4006381333931'));
  assert.deepEqual(requests, ['/scanner.wasm']);
});

test('bundled Guest receiving persists one unknown pack across a cold reload', async t => {
  const output = await mkdtemp(join(tmpdir(), 'offmenu-guest-'));
  t.after(() => rm(output, {recursive: true, force: true}));
  await promisify(execFile)(process.execPath, ['scripts/build-phone.mjs', output]);
  const script = await readFile(join(output, 'phone.js'), 'utf8');
  const data = new Map();
  function launch() {
    const barcode = new EventTarget();
    barcode.focus = () => {};
    const form = new EventTarget();
    const inventory = {replaceChildren(...rows) { this.rows = rows; }};
    const elements = {'#barcode': barcode, '#receive': form, '#photo': new EventTarget(),
      '#inventory': inventory, '#shelf': {value: 'Cupboard'}, '#status': {}};
    const document = {
      documentElement: {}, querySelector: selector => elements[selector] ?? null,
      querySelectorAll: () => [], createElement: () => ({})
    };
    runInNewContext(script, {
      document, window: new EventTarget(), URL, crypto, clearTimeout,
      navigator: {languages: ['ar']},
      localStorage: {get length() { return data.size; }, key: i => [...data.keys()][i],
        getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value)}
    });
    assert.equal(document.documentElement.dir, 'rtl');
    return {form, barcode, inventory};
  }
  const {form, barcode} = launch();
  barcode.value = '00012345';
  form.dispatchEvent(new Event('submit', {cancelable: true}));
  assert.equal(barcode.value, '');
  assert.equal(data.size, 1);
  const lot = JSON.parse([...data.values()][0]);
  assert.equal(lot.barcode, '00012345');
  assert.equal(lot.needsReview, true);
  assert.equal(lot.amountBasis, 'package');
  const {inventory} = launch();
  assert.equal(inventory.rows.length, 1);
  assert.match(inventory.rows[0].textContent, /00012345.*Cupboard/);
});
