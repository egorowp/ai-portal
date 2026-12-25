import assert from 'node:assert/strict';
import { test } from 'node:test';
import { filePath } from '../src/github';
import { makeEnv } from './helpers';

test('news and library filenames map to repository paths', () => {
  const env = makeEnv();
  assert.equal(filePath(env, 'some-article.json'), 'data/news/some-article.json');
  assert.equal(filePath(env, 'library/terms/transformer.json'), 'data/library/terms/transformer.json');
  assert.equal(filePath(makeEnv({ GITHUB_LIBRARY_DIR: 'content/lib' }), 'library/tools/ollama.json'), 'content/lib/tools/ollama.json');
});

test('path traversal and unknown categories are rejected', () => {
  const env = makeEnv();
  for (const name of ['../secrets.json', 'library/../news/a.json', 'library/secret/a.json', 'library/terms/../a.json', 'a.txt', '.json']) {
    assert.throws(() => filePath(env, name), /Invalid article filename/, name);
  }
});
