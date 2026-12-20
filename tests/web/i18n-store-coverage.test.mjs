import assert from 'node:assert/strict';
import test from 'node:test';
import {variantCoverage} from '../../scripts/i18n-store-coverage.mjs';
import {ARABIC} from '../../apps/web/src/locales/ar.js';

test('exact, base and default resolution retain separate key and fallback counts', () => {
  const keys = [Object.keys(ARABIC)[0], 'An untranslated test message'];
  for (const [target, resolved, resolution, missingExactPackKeys, englishSourceKeysAtRuntime] of [
    ['ar', 'ar', 'exact', 1, 1],
    ['ar-SA', 'ar', 'base', 2, 1],
    ['en-US', 'en', 'base', 2, 2],
    ['zh-Hant', 'en', 'default', 2, 2],
  ]) {
    assert.deepEqual(variantCoverage(target, keys), {resolved, resolution, missingExactPackKeys, englishSourceKeysAtRuntime});
  }
});
