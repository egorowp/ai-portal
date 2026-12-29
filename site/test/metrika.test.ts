import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CONSENT_DAYS, decodeChoice, encodeChoice, metrikaSettings } from '../src/data/metrika.ts';

test('the counter needs both a number and an operator', () => {
  assert.equal(metrikaSettings({}), null);
  assert.equal(metrikaSettings({ PUBLIC_METRIKA_ID: '', PUBLIC_SITE_OPERATOR: 'Иван Иванов' }), null);
  assert.equal(metrikaSettings({ PUBLIC_METRIKA_ID: '12345678' }), null);
  assert.equal(metrikaSettings({ PUBLIC_METRIKA_ID: 'ym-1', PUBLIC_SITE_OPERATOR: 'Иван Иванов' }), null);
  assert.deepEqual(metrikaSettings({ PUBLIC_METRIKA_ID: ' 12345678 ', PUBLIC_SITE_OPERATOR: 'Иван Иванов' }), { id: '12345678', operator: 'Иван Иванов' });
});

test('an answer is remembered for a year and only for the current text', () => {
  const now = Date.now();
  assert.equal(decodeChoice(encodeChoice('yes', now), now), 'yes');
  assert.equal(decodeChoice(encodeChoice('no', now), now), 'no');
  assert.equal(decodeChoice(encodeChoice('yes', now - (CONSENT_DAYS + 1) * 86_400_000), now), null);
  assert.equal(decodeChoice(JSON.stringify({ choice: 'yes', version: 'old', at: now }), now), null);
  assert.equal(decodeChoice(null), null);
  assert.equal(decodeChoice('broken'), null);
});
