// Serialize before writing. If a later key exceeds quota, release the new
// values first so the previous values fit back into their original keys.
export function writeKitchenEntries(storage, entries) {
  const before = new Map(entries.map(([key]) => [key, storage.getItem(key)]));
  const written = new Set();
  try {
    for (const [key, value] of entries) {
      if (value === null) storage.removeItem(key);
      else storage.setItem(key, value);
      written.add(key);
    }
  } catch (error) {
    for (const key of written) storage.removeItem(key);
    for (const key of written) {
      if (before.get(key) !== null) storage.setItem(key, before.get(key));
    }
    throw error;
  }
}
