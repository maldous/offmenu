// The host supplies a transaction fenced by current identity, household, per-kind
// consent and source rights. This local file adapter has no network or live store.
const bytes = text => new TextEncoder().encode(text).length;
// Endpoints and validated v1 records contain scalar fields only.
const same = (a, b) => Object.keys(a).length === Object.keys(b).length &&
  Object.keys(a).every(key => Object.hasOwn(b, key) && a[key] === b[key]);

const format = 'offmenu.personal-food/1';
const kinds = ['food', 'plan', 'intake'];
const units = ['g', 'ml', 'count', 'portion'];
const privateId = value => typeof value === 'string' && /^private:[A-Za-z0-9_-]{1,120}$/.test(value);
const fields = (value, allowed) => Object.keys(value).filter(key => !allowed.includes(key));
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);

function endpoint(value) {
  if (!object(value) || fields(value, ['person', 'household']).length ||
      !privateId(value.person) || !privateId(value.household)) throw Error('Invalid personal file endpoint');
  return {person: value.person, household: value.household};
}

function route(options) {
  const source = endpoint(options.source), destination = endpoint(options.destination);
  if (source.person !== destination.person) throw Error('Personal file owner mismatch');
  if (!Array.isArray(options.kinds) || !options.kinds.length || options.kinds.some(k => !kinds.includes(k))) {
    throw Error('Select personal record kinds');
  }
  return {source, destination, kinds: [...new Set(options.kinds)]};
}

function invalidFields(row) {
  if (!object(row)) return ['$'];
  const allowed = ['kind', 'id', 'sourceId', 'provenance'];
  if (row.kind === 'food') allowed.push('name');
  else allowed.push('occurredAt', 'amount', 'unit');
  const errors = fields(row, allowed);
  if (!kinds.includes(row.kind)) errors.push('kind');
  if (!privateId(row.id)) errors.push('id');
  if (!privateId(row.sourceId)) errors.push('sourceId');
  if (!['user-entered', 'sourced', 'estimated'].includes(row.provenance)) errors.push('provenance');
  if (row.kind === 'food') {
    if (typeof row.name !== 'string' || !row.name.trim() || row.name.length > 200) errors.push('name');
  } else {
    if (typeof row.occurredAt !== 'string' || !/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,3})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(row.occurredAt) ||
        !Number.isFinite(Date.parse(row.occurredAt)) ||
        new Date(row.occurredAt.slice(0, 10)).toISOString().slice(0, 10) !== row.occurredAt.slice(0, 10)) errors.push('occurredAt');
    if (row.amount !== null && !(Number.isFinite(row.amount) && row.amount >= 0 && row.amount <= 1e9)) errors.push('amount');
    if (!units.includes(row.unit)) errors.push('unit');
  }
  return [...new Set(errors)];
}

const maxBytes = 2_000_000;
function inspect(file, scope) {
  if (typeof file !== 'string' || bytes(file) > maxBytes) throw Error('Invalid personal file size');
  const data = JSON.parse(file);
  if (data?.format !== format) {
    // Describe field names only. Foreign rows never enter the native row parser.
    const affected = new Set();
    function collect(value, path, depth) {
      if (!value || typeof value !== 'object' || depth > 12) return;
      if (Array.isArray(value)) {
        for (const item of value) collect(item, path + '[]', depth + 1);
      } else {
        for (const [key, child] of Object.entries(value)) {
          const field = path ? path + '.' + key : key;
          affected.add(field);
          collect(child, field, depth + 1);
        }
      }
    }
    collect(data, '', 0);
    return {status: 'unsupported', fields: [...affected], rows: []};
  }
  if (fields(data, ['format','source','destination','rows']).length ||
      !same(endpoint(data.source), scope.source) ||
      !same(endpoint(data.destination), scope.destination)) throw Error('Personal file scope mismatch');
  if (!Array.isArray(data.rows) || data.rows.length > 1000) throw Error('Invalid personal row count');
  const rows = [], rejected = [];
  for (const [index, row] of data.rows.entries()) {
    const errors = invalidFields(row);
    if (errors.length) rejected.push({index, fields: errors});
    else if (scope.kinds.includes(row.kind)) rows.push({index, row});
  }
  return {status: 'recognized', rows, rejected};
}

export function createPersonalFoodExchange({transaction}) {
  // transaction(session, scope, direction, fn) verifies both endpoints and binds
  // scoped reads/writes to that grant until commit. Throwing rolls back all writes.
  return {
    async exportFile(options) {
      const scope = route(options);
      return transaction(options.session, scope, 'export', async store => {
        const rows = [], rejected = [];
        for (const kind of scope.kinds) {
          const records = await store.readKind(kind);
          for (const [index, row] of records.entries()) {
            if (row?.kind !== kind) throw Error('Unexpected personal record kind');
            const errors = invalidFields(row);
            if (errors.length) rejected.push({kind, index, fields: errors});
            else rows.push(row);
          }
        }
        const file = JSON.stringify({format, source: scope.source, destination: scope.destination, rows});
        if (rows.length > 1000 || bytes(file) > maxBytes) throw Error('Personal export exceeds file limit');
        return {file, rejected};
      });
    },
    async preview(options) {
      const scope = route(options), input = inspect(options.file, scope);
      if (input.status === 'unsupported') return input;
      const {session} = options;
      const allowed = await transaction(session, scope, 'import', async () => true);
      if (allowed !== true) throw Error('Personal import denied');
      let pending = true;
      return {
        status: input.status, rejected: input.rejected, rows: structuredClone(input.rows),
        cancel() { pending = false; },
        async confirm(currentSession, indices) {
          if (!pending) throw Error('Personal preview closed');
          if (!Array.isArray(indices) || new Set(indices).size !== indices.length) throw Error('Invalid row selection');
          const byIndex = new Map(input.rows.map(({index, row}) => [index, row]));
          const selected = indices.map(i => {
            if (!byIndex.has(i)) throw Error('Unsupported row selection');
            return byIndex.get(i);
          });
          pending = false;
          return transaction(currentSession, scope, 'import', async store => {
            const result = {inserted: 0, duplicates: 0, conflicts: []};
            for (const row of selected) {
              const prior = await store.get(row.kind, row.id);
              if (prior == null) {
                await store.insert(row);
                result.inserted++;
              } else if (same(prior, row)) result.duplicates++;
              else result.conflicts.push({kind: row.kind, id: row.id});
            }
            return result;
          });
        }
      };
    }
  };
}
