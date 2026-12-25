import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ConfigError, authenticatePassword, createSession, hashPassword, loadAccounts, verifyPasswordHash, verifySession } from '../src/auth';
import { loginRequest, makeEnv } from './helpers';

const accounts = async () => JSON.stringify({ anna: { name: 'Анна', hash: await hashPassword('correct horse') } });

test('password hashes verify only the right password', async () => {
  const hash = await hashPassword('secret');
  assert.ok(await verifyPasswordHash('secret', hash));
  assert.ok(!(await verifyPasswordHash('Secret', hash)));
  assert.ok(!(await verifyPasswordHash('secret', 'plain-text')));
});

test('sessions round-trip and fail when tampered', async () => {
  const env = makeEnv({ EDITOR_ACCOUNTS: await accounts() });
  const { token } = await createSession(env, { login: 'anna', name: 'Анна' });
  const request = (value: string) => new Request('https://api.example/', { headers: { Authorization: `Bearer ${value}` } });
  assert.deepEqual(await verifySession(request(token), env), { login: 'anna', name: 'Анна', email: undefined });
  assert.equal(await verifySession(request(`${token}x`), env), null);
  assert.equal(await verifySession(request(token), makeEnv({ EDITOR_ACCOUNTS: JSON.stringify({ other: { hash: JSON.parse(await accounts()).anna.hash } }) })), null);
});

test('a short SESSION_SECRET is a configuration error, not a logout', async () => {
  const env = makeEnv({ EDITOR_ACCOUNTS: await accounts(), SESSION_SECRET: 'short' });
  const request = new Request('https://api.example/', { headers: { Authorization: 'Bearer a.b' } });
  await assert.rejects(verifySession(request, env), ConfigError);
});

test('broken EDITOR_ACCOUNTS is reported without echoing the secret', () => {
  assert.throws(() => loadAccounts(makeEnv({ EDITOR_ACCOUNTS: '{"anna": ' })), (error: unknown) =>
    error instanceof ConfigError && /not valid JSON/.test(error.message) && !error.message.includes('anna'));
});

test('login succeeds with the right password and fails with a wrong one', async () => {
  const env = makeEnv({ EDITOR_ACCOUNTS: await accounts() });
  const session = await authenticatePassword('Anna', 'correct horse', loginRequest('198.51.100.1'), env);
  assert.equal(session.editor.login, 'anna');
  await assert.rejects(authenticatePassword('anna', 'wrong', loginRequest('198.51.100.2'), env), { status: 401 });
});

test('the Cloudflare rate limiter blocks login before the password is checked', async () => {
  const keys: string[] = [];
  const env = makeEnv({
    EDITOR_ACCOUNTS: await accounts(),
    LOGIN_LIMITER: { limit: async ({ key }) => { keys.push(key); return { success: false }; } },
  });
  await assert.rejects(authenticatePassword('anna', 'correct horse', loginRequest('198.51.100.3'), env), { status: 429 });
  assert.deepEqual(keys, ['login:198.51.100.3']);
});

test('five failures lock the IP out even without the rate limiter', async () => {
  const env = makeEnv({ EDITOR_ACCOUNTS: await accounts() });
  const ip = '198.51.100.4';
  for (let i = 0; i < 5; i++) await assert.rejects(authenticatePassword('anna', 'wrong', loginRequest(ip), env), { status: 401 });
  await assert.rejects(authenticatePassword('anna', 'correct horse', loginRequest(ip), env), { status: 429 });
});
