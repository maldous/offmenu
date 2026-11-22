import {validateLot} from './model.js';

const units = ['g', 'ml', 'count'];
const text = (value, limit) => typeof value === 'string' && value.trim() && value.length <= limit;
const dateOnly = value => /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0,10) === value;

export function measuredLot(lot) {
  return lot.amountBasis !== 'package' && Number.isFinite(lot.quantity) && units.includes(lot.unit);
}

export function editLot(item, fields) {
  const edited = validateLot({...item, ...fields, id:item.id, amountBasis:item.amountBasis});
  if (edited.quantity !== item.quantity || edited.unit !== item.unit) edited.amountBasis = 'manual';
  return edited;
}

export function pantryRows(lots, {area='', query='', filter='', sort='', day, selected=new Set()}={}) {
  const needle = query.trim().toLocaleLowerCase();
  const rows = lots.filter(lot => {
    if (area && (lot.location?.area || 'Unassigned') !== area) return false;
    if (filter === 'zero' && !(measuredLot(lot) && lot.quantity === 0)) return false;
    if (filter === 'expired' && !(lot.expires && lot.expires < day)) return false;
    if (filter === 'selected' && !selected.has(lot.id)) return false;
    return [lot.name, lot.ingredient, lot.aisle, lot.location?.area, lot.location?.shelf,
      lot.barcode, lot.expires, lot.acquiredOn, lot.checkedAt, lot.notes].some(value => String(value ?? '').toLocaleLowerCase().includes(needle));
  });
  const compare = (a,b) => a && b ? String(a).localeCompare(String(b)) : a ? -1 : b ? 1 : 0;
  const key = lot => sort === 'location' ? [lot.location?.area,lot.location?.shelf].filter(Boolean).join(' / ')
    : sort === 'stock' ? (measuredLot(lot) ? lot.unit : '') : lot[sort];
  if (sort) rows.sort((a,b) => compare(key(a),key(b)) ||
    (sort === 'stock' && measuredLot(a) && measuredLot(b) ? a.quantity-b.quantity : 0) || compare(a.name,b.name) || compare(a.id,b.id));
  return rows;
}

export function replenishmentRows(lots, transferQuantity=false) {
  return lots.map(lot => {
    const details = {area:lot.location?.area,shelf:lot.location?.shelf,expires:lot.expires,acquiredOn:lot.acquiredOn,
      checkedAt:lot.checkedAt,amountBasis:lot.amountBasis};
    const row = {name:lot.name,amount:'',sourceLotId:lot.id,notes:lot.notes || '',aisle:lot.aisle || '',
      lotDetails:Object.fromEntries(Object.entries(details).filter(([,value])=>value))};
    if (transferQuantity && measuredLot(lot) && lot.amountBasis !== 'full-pack') Object.assign(row,{quantity:lot.quantity,unit:lot.unit,amount:lot.quantity+' '+lot.unit});
    return row;
  });
}

export function pantrySummary(lots) {
  return ['Pantry summary', ...lots.map(lot => [lot.name,
    measuredLot(lot) ? lot.quantity+' '+lot.unit+(lot.amountBasis==='full-pack'?' (full pack assumed)':'') : 'Quantity unknown',
    lot.location ? lot.location.area+' / '+lot.location.shelf : 'Location unassigned', lot.aisle && 'Aisle '+lot.aisle,
    lot.acquiredOn && 'Acquired '+lot.acquiredOn, lot.checkedAt && 'Checked '+lot.checkedAt,
    lot.expires && 'Expiry '+lot.expires, lot.notes].filter(Boolean).join(' · '))].join('\n');
}

export function validateStockReceipts(value) {
  if (!Array.isArray(value) || value.length > 10000) throw Error('Invalid or full stock receipt history.');
  const keys = new Set();
  return value.map(({id,listId,rowId,lot}) => {
    const key = JSON.stringify([listId,rowId]);
    if (id !== key || !text(listId,100) || !text(rowId,500) || keys.has(key) || !text(lot?.id,100) || lot.amountBasis !== 'manual')
      throw Error('Invalid or conflicting stock receipt.');
    keys.add(key);
    return {id,listId,rowId,lot:validateLot(lot)};
  });
}

export function receivedLot(row, fields, id) {
  if (!text(row.id,500) || !text(row.name,240) || !text(fields.area,60) || !text(fields.shelf,60) ||
      !units.includes(fields.unit) || !(Number(fields.quantity)>0) ||
      fields.acquiredOn && !dateOnly(fields.acquiredOn) || fields.expires && !dateOnly(fields.expires))
    throw Error('Enter a positive received amount, unit, storage area and shelf, and check the dates.');
  return validateLot({id, barcode:'local:'+id,name:fields.name,ingredient:fields.ingredient || 'unmapped',
    needsReview:!fields.ingredient || fields.ingredient==='unmapped',quantity:fields.quantity,unit:fields.unit,
    location:{area:fields.area,shelf:fields.shelf},expires:fields.expires,acquiredOn:fields.acquiredOn,
    amountBasis:'manual',notes:row.notes || '',aisle:row.aisle || ''});
}

// Keep the reviewed amount even if the inventory lot has since been consumed or moved.
export function confirmReceived({inventory, profile}, entries) {
  if (!entries.length) throw Error('Choose shopping rows to receive.');
  const receipts = validateStockReceipts(profile.stockReceipts || []);
  const nextLots = inventory.slice(), additions = [];
  const keys = new Set();
  for (const entry of validateStockReceipts(entries)) {
    const existing = receipts.find(r => r.listId === entry.listId && r.rowId === entry.rowId);
    if (existing) {
      if (JSON.stringify(existing.lot) !== JSON.stringify(entry.lot)) throw Error('This shopping row already has a different stock receipt.');
      continue;
    }
    if (nextLots.some(lot => lot.id === entry.lot.id) || keys.has(entry.lot.id)) throw Error('The received lot conflicts with existing stock.');
    keys.add(entry.lot.id);
    nextLots.push(entry.lot);
    additions.push(entry);
  }
  if (receipts.length + additions.length > 10000 || nextLots.length > 10000) throw Error('Stock or receipt history is full.');
  return {inventory:nextLots,profile:{...profile,stockReceipts:[...receipts,...additions]},added:additions.length};
}
