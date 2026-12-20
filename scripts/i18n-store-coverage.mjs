import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {hasTranslation, resolveLanguage} from '../apps/web/src/i18n.js';
import {supportedLocale} from '../apps/web/src/locale-negotiation.js';

const snapshotDigest = 'c5ce9bc3bd6cced4294d968daf56bcb57a32ab238aabfe554f2b933ec3a621bb';
const matrixDigest = '71782f16f0d7c1616c795948d1ac74807d92ec95cc0bea260066e13307ad3313';

async function pinnedText(path, expected) {
  const bytes = await readFile(path);
  const actual = createHash('sha256').update(bytes).digest('hex');
  if (actual !== expected) throw Error(`Input edition changed: ${path} (SHA-256 ${actual}, expected ${expected})`);
  return bytes.toString('utf8');
}

export function variantCoverage(target, keys) {
  const resolved = resolveLanguage(target);
  const resolution = resolved === target ? 'exact' : supportedLocale(target) ? 'base' : 'default';
  const available = keys.filter(key => hasTranslation(key, resolved)).length;
  return {
    resolved, resolution,
    missingExactPackKeys: resolution === 'exact' ? keys.length - available : keys.length,
    englishSourceKeysAtRuntime: resolved === 'en' ? keys.length : keys.length - available,
  };
}

async function main([snapshotPath, matrixPath, ...extra]) {
  const strict = extra.length === 1 && extra[0] === '--require-complete';
  if (!snapshotPath || !matrixPath || (extra.length && !strict)) {
    throw Error('Expected October snapshot JSON and reviewed November matrix CSV paths, optionally followed by --require-complete');
  }
  const snapshot = JSON.parse(await pinnedText(snapshotPath, snapshotDigest));
  const matrix = await pinnedText(matrixPath, matrixDigest);
  // This hash-pinned edition consists exclusively of comma-separated identifiers.
  const [, ...rows] = matrix.trimEnd().split(/\r?\n/);
  const october = new Set(snapshot.googlePlay.entries.map(entry => entry.code));
  const november = new Set();
  // Re-extract source keys, compare both tracked inventories, and check every
  // Arabic translation form's placeholders before consuming the English keys.
  execFileSync(process.execPath, ['scripts/i18n-catalogue.mjs', '--check'], {stdio: ['ignore', 2, 2]});
  const keys = Object.keys(JSON.parse(await readFile('apps/web/assets/locales/en.json', 'utf8')));
  const variants = rows.map(row => {
    const [target, language, google, apple] = row.split(',');
    if (google) november.add(google);
    return {target, language, google: google || null, apple: apple || null,
      ...variantCoverage(target, keys)};
  });
  const difference = (left, right) => [...left].filter(code => !right.has(code)).sort();
  console.log(JSON.stringify({
    snapshotDate: snapshot.generatedUTC, snapshotDigest, matrixDate: '2026-11-22', matrixDigest,
    googleOctoberOnly: difference(october, november), googleNovemberOnly: difference(november, october),
    appleOctoberNames: snapshot.appleAppStoreConnect.entries.length,
    appleOctoberCodeComparison: 'unavailable: name-only inventory',
    messages: keys.length, catalogueDrift: 'passed', arabicPlaceholderParity: 'passed', variants,
  }, null, 2));
  if (strict && variants.some(row => row.resolution !== 'exact' || row.missingExactPackKeys > 0)) {
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main(process.argv.slice(2));
