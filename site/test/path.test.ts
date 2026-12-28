import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { BASIC_PARTS, PARTS } from '../src/data/path.ts';

const data = (path: string) => new URL(`../../data/${path}.json`, import.meta.url);
const entries = PARTS.flatMap((part) => part.entries);

test('every step of the route is a library article', () => {
  assert.deepEqual(entries.filter((key) => !existsSync(data(`library/${key}`))), []);
  assert.deepEqual(PARTS.filter((part) => part.compare && !existsSync(data(`comparisons/${part.compare}`))), []);
});

test('no article comes up twice', () => {
  assert.deepEqual(entries.filter((key, index) => entries.indexOf(key) !== index), []);
});

test('there is something to read after the basics', () => {
  assert.ok(BASIC_PARTS > 0 && BASIC_PARTS < PARTS.length);
});
