import assert from 'node:assert/strict';
import { test } from 'node:test';
import worker from '../src/index';
import { makeEnv } from './helpers';

const env = makeEnv({ ALLOWED_ORIGIN: 'https://new.example, https://old.example' });
const call = (method: string, origin?: string) =>
  worker.fetch(new Request('https://api.example/health', { method, headers: origin ? { Origin: origin } : {} }), env);

test('every listed origin is allowed and echoed back', async () => {
  for (const origin of ['https://new.example', 'https://old.example']) {
    const preflight = await call('OPTIONS', origin);
    assert.equal(preflight.status, 204);
    assert.equal(preflight.headers.get('Access-Control-Allow-Origin'), origin);
    const response = await call('GET', origin);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('Access-Control-Allow-Origin'), origin);
  }
});

test('other origins are refused', async () => {
  for (const origin of ['https://evil.example', 'https://new.example.evil', 'https://new.example, https://old.example']) {
    for (const method of ['OPTIONS', 'GET']) {
      const response = await call(method, origin);
      assert.equal(response.status, 403);
      assert.equal(response.headers.get('Access-Control-Allow-Origin'), 'https://new.example');
    }
  }
});

test('requests without an origin still work', async () => {
  assert.equal((await call('GET')).status, 200);
});
