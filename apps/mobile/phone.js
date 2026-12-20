import {finishInventory, makeAutoLot} from '../web/src/checkout-model.js';
import {requiresUPCEConfirmation, selectableCaptures} from '../web/src/scanner-capture-envelope.js';

import {setupLanguage, setLocalizedText} from '../web/src/i18n.js';

setupLanguage();
const receiptPrefix = 'offmenu-phone-guest-receipt-v1.';
const barcode = document.querySelector('#barcode');
const status = document.querySelector('#status');
const photo = document.querySelector('#photo');
const receive = document.querySelector('#receive');
let worker;
let generation = 0;
let scanTimeout;

function readInventory() {
  const lots = [];
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (!key?.startsWith(receiptPrefix)) continue;
    const lot = JSON.parse(localStorage.getItem(key));
    if (!lot || key !== receiptPrefix + lot.id) throw Error('Invalid receipt');
    lots.push(lot);
  }
  return lots.sort((a, b) => a.checkedAt.localeCompare(b.checkedAt) || a.id.localeCompare(b.id));
}

function renderInventory() {
  try {
    const rows = readInventory().map(lot => {
      const row = document.createElement('li');
      row.textContent = lot.barcode + ' · One pack · ' + lot.location.shelf;
      return row;
    });
    document.querySelector('#inventory').replaceChildren(...rows);
  } catch {
    status.textContent = 'Your pantry could not be read. Existing entries are kept.';
    receive.querySelector('button').disabled = true;
  }
}

function stopScan() {
  generation++;
  clearTimeout(scanTimeout);
  worker?.terminate();
  worker = undefined;
}

receive.addEventListener('submit', event => {
  event.preventDefault();
  stopScan();
  try {
    const lot = makeAutoLot(barcode.value, null);
    const session = {
      mode: 'shopping', area: 'Kitchen', shelf: document.querySelector('#shelf').value,
      items: [lot], startedAt: new Date().toISOString()
    };
    const [received] = finishInventory([], session);
    // Store each receipt atomically so another Guest window cannot lose this pack.
    localStorage.setItem(receiptPrefix + received.id, JSON.stringify(received));
    barcode.value = '';
    status.textContent = 'One pack received. Product details are unavailable offline.';
    renderInventory();
  } catch {
    status.textContent = 'Could not receive this pack. Check the barcode, shelf and device storage.';
  }
  barcode.focus();
});

barcode.addEventListener('input', stopScan);
photo.addEventListener('change', async () => {
  stopScan();
  const current = generation;
  const file = photo.files[0];
  photo.value = '';
  if (!file) return;
  let bitmap;
  const manual = () => {
    if (current !== generation) return;
    stopScan();
    status.textContent = 'Enter the printed barcode to continue.';
    barcode.focus();
  };
  try {
    if (file.size > 20_000_000) return manual();
    setLocalizedText(status, 'Reading barcode photo…');
    bitmap = await createImageBitmap(file);
    if (current !== generation) return;
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext('2d');
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
    worker = new Worker('./scanner-worker.js', {type: 'module'});
    scanTimeout = setTimeout(manual, 15000);
    worker.onerror = manual;
    worker.onmessage = ({data}) => {
      if (current !== generation) return;
      const captures = selectableCaptures(data.results, 'photo-zxing-wasm');
      if (captures.length !== 1 || requiresUPCEConfirmation(data.results, 'photo-zxing-wasm')) return manual();
      stopScan();
      barcode.value = captures[0].lookupLexicalValue;
      status.textContent = 'Check the barcode before receiving this pack.';
      barcode.focus();
    };
    worker.postMessage({id: current, image, enhance: true}, [image.data.buffer]);
  } catch {
    manual();
  } finally {
    bitmap?.close();
  }
});
window.addEventListener('pagehide', stopScan);
window.addEventListener('storage', renderInventory);
renderInventory();
