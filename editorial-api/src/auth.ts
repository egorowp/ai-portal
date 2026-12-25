import type { Env } from './types';

const SESSION_TTL_SECONDS = 8 * 60 * 60;
const PBKDF2_ITERATIONS = 100_000; // Workers WebCrypto caps PBKDF2 at 100k iterations.
const LEGACY_LOGIN = 'editor';
const encoder = new TextEncoder();
const attempts = new Map<string, { count: number; resetAt: number }>();

export interface Editor { login: string; name: string; email?: string }

interface Account extends Editor { hash?: string; password?: string }

function base64url(bytes: Uint8Array): string {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

function fromBase64url(value: string): Uint8Array {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/');
  const padded = base64 + '='.repeat((4 - base64.length % 4) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, char => char.charCodeAt(0));
}

// TypeScript 5.7+ models Uint8Array<ArrayBufferLike>, while WebCrypto's
// BufferSource expects an ArrayBuffer-backed view: copy into a fresh buffer.
function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  const buffer = new ArrayBuffer(bytes.byteLength);
  new Uint8Array(buffer).set(bytes);
  return buffer;
}

function equalConstantTime(a: string, b: string): boolean {
  const left = encoder.encode(a);
  const right = encoder.encode(b);
  let difference = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i++) {
    difference |= (left[i] || 0) ^ (right[i] || 0);
  }
  return difference === 0;
}

const LOGIN_PATTERN = /^[a-z0-9][a-z0-9._-]{0,39}$/;
const HASH_PATTERN = /^pbkdf2-sha256\$\d+\$[A-Za-z0-9_-]+\$[A-Za-z0-9_-]+$/;

/**
 * A Worker configuration problem (a missing or malformed secret). The API answers
 * 503 with `publicMessage`; `message` holds the details for `wrangler tail` and
 * never contains secret values.
 */
export class ConfigError extends Error {
  readonly status = 503;
  constructor(message: string, readonly publicMessage = 'Editorial sign-in is temporarily unavailable: the server configuration is invalid.') {
    super(message);
    this.name = 'ConfigError';
  }
}

const ACCOUNTS_PUBLIC_MESSAGE = 'Editorial sign-in is temporarily unavailable: the editor accounts configuration (EDITOR_ACCOUNTS) is invalid.';

// Warn about skipped entries once per secret value, not on every request.
let lastWarnedAccounts: string | undefined;

function describeJsonFailure(raw: string): string {
  const trimmed = raw.trim();
  const hints: string[] = [`${raw.length} characters`];
  if (!trimmed) hints.push('the value is empty');
  else if (!trimmed.startsWith('{')) hints.push('it does not start with "{"');
  else if (!trimmed.endsWith('}')) hints.push('it does not end with "}" and looks truncated: upload it from a file with `Get-Content file -Raw | npx wrangler secret put EDITOR_ACCOUNTS` instead of pasting it at the prompt');
  // The parser's own message is left out on purpose: it can quote part of the secret.
  return `EDITOR_ACCOUNTS is not valid JSON (${hints.join('; ')}).`;
}

/**
 * Editor accounts come from the EDITOR_ACCOUNTS secret:
 *   {"anna": {"name": "Анна", "email": "...", "hash": "pbkdf2-sha256$100000$<salt>$<hash>"}}
 * Generate a hash with `npm run hash-password`. Without that secret the Worker
 * falls back to the single shared EDITORIAL_ADMIN_PASSWORD (login "editor").
 */
export function loadAccounts(env: Env): Map<string, Account> {
  const accounts = new Map<string, Account>();
  if (env.EDITOR_ACCOUNTS) {
    let parsed: unknown;
    try { parsed = JSON.parse(env.EDITOR_ACCOUNTS); } catch {
      throw new ConfigError(describeJsonFailure(env.EDITOR_ACCOUNTS), ACCOUNTS_PUBLIC_MESSAGE);
    }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      const kind = Array.isArray(parsed) ? 'an array' : parsed === null ? 'null' : typeof parsed;
      throw new ConfigError(`EDITOR_ACCOUNTS must be a JSON object keyed by login, got ${kind}.`, ACCOUNTS_PUBLIC_MESSAGE);
    }
    const skipped: string[] = [];
    for (const [rawLogin, value] of Object.entries(parsed as Record<string, any>)) {
      const login = rawLogin.trim().toLowerCase();
      const label = JSON.stringify(rawLogin.slice(0, 40));
      if (!LOGIN_PATTERN.test(login)) { skipped.push(`${label}: login must be 1-40 characters a-z, 0-9, ".", "_" or "-"`); continue; }
      if (!value || typeof value !== 'object') { skipped.push(`${label}: entry must be an object`); continue; }
      if (typeof value.hash !== 'string') { skipped.push(`${label}: "hash" is missing`); continue; }
      if (!HASH_PATTERN.test(value.hash)) { skipped.push(`${label}: "hash" is not in pbkdf2-sha256$<iterations>$<salt>$<hash> format (run npm run hash-password)`); continue; }
      accounts.set(login, {
        login,
        name: typeof value.name === 'string' && value.name.trim() ? value.name.trim().slice(0, 80) : login,
        email: typeof value.email === 'string' && value.email.includes('@') ? value.email.trim() : undefined,
        hash: value.hash
      });
    }
    if (!accounts.size) {
      const reason = skipped.length ? `every entry is invalid: ${skipped.join('; ')}` : 'the object is empty';
      throw new ConfigError(`EDITOR_ACCOUNTS has no usable accounts, ${reason}.`, ACCOUNTS_PUBLIC_MESSAGE);
    }
    if (skipped.length && lastWarnedAccounts !== env.EDITOR_ACCOUNTS) {
      lastWarnedAccounts = env.EDITOR_ACCOUNTS;
      console.warn(`[editorial-api] EDITOR_ACCOUNTS: skipped ${skipped.length} invalid entr${skipped.length === 1 ? 'y' : 'ies'}: ${skipped.join('; ')}`);
    }
  } else if (env.EDITORIAL_ADMIN_PASSWORD) {
    accounts.set(LEGACY_LOGIN, { login: LEGACY_LOGIN, name: 'Editor', password: env.EDITORIAL_ADMIN_PASSWORD });
  }
  return accounts;
}

export function usesPersonalAccounts(env: Env): boolean {
  return Boolean(env.EDITOR_ACCOUNTS);
}

async function pbkdf2(password: string, salt: Uint8Array, iterations: number): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey('raw', encoder.encode(password), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: toArrayBuffer(salt), iterations },
    key,
    256
  );
  return new Uint8Array(bits);
}

export async function hashPassword(password: string, salt = crypto.getRandomValues(new Uint8Array(16))): Promise<string> {
  const derived = await pbkdf2(password, salt, PBKDF2_ITERATIONS);
  return ['pbkdf2-sha256', PBKDF2_ITERATIONS, base64url(salt), base64url(derived)].join('$');
}

// Used for unknown logins so that response time does not reveal which logins exist.
const DUMMY_HASH = ['pbkdf2-sha256', PBKDF2_ITERATIONS, 'A'.repeat(22), 'A'.repeat(43)].join('$');

export async function verifyPasswordHash(password: string, stored: string): Promise<boolean> {
  const parts = stored.split('$');
  if (parts.length !== 4 || parts[0] !== 'pbkdf2-sha256') return false;
  const iterations = Number(parts[1]);
  if (!Number.isInteger(iterations) || iterations < 10_000 || iterations > PBKDF2_ITERATIONS) return false;
  const derived = await pbkdf2(password, fromBase64url(parts[2]), iterations);
  return equalConstantTime(base64url(derived), parts[3]);
}

async function signingKey(secret: string, usages: KeyUsage[]): Promise<CryptoKey> {
  if (!secret || secret.length < 32) {
    throw new ConfigError(secret ? `SESSION_SECRET is too short (${secret.length} characters, at least 32 required).` : 'SESSION_SECRET is not set.');
  }
  return crypto.subtle.importKey(
    'raw',
    encoder.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    usages
  );
}

export async function createSession(env: Env, editor: Editor): Promise<{ token: string; expiresIn: number; editor: Editor }> {
  const payload = {
    sub: editor.login,
    iat: Math.floor(Date.now() / 1000),
    exp: Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS
  };
  const encoded = base64url(encoder.encode(JSON.stringify(payload)));
  const key = await signingKey(env.SESSION_SECRET, ['sign']);
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode(encoded));
  return {
    token: `${encoded}.${base64url(new Uint8Array(signature))}`,
    expiresIn: SESSION_TTL_SECONDS,
    editor: { login: editor.login, name: editor.name }
  };
}

/** Return the signed-in editor, or null. Removing an account revokes its sessions. */
export async function verifySession(request: Request, env: Env): Promise<Editor | null> {
  const header = request.headers.get('Authorization') || '';
  if (!header.startsWith('Bearer ')) return null;
  const parts = header.slice(7).split('.');
  if (parts.length !== 2) return null;

  try {
    const key = await signingKey(env.SESSION_SECRET, ['verify']);
    const valid = await crypto.subtle.verify(
      'HMAC',
      key,
      toArrayBuffer(fromBase64url(parts[1])),
      encoder.encode(parts[0])
    );
    if (!valid) return null;
    const payload = JSON.parse(new TextDecoder().decode(fromBase64url(parts[0])));
    if (!Number.isFinite(payload.exp) || payload.exp <= Math.floor(Date.now() / 1000)) return null;
    const account = loadAccounts(env).get(String(payload.sub));
    return account ? { login: account.login, name: account.name, email: account.email } : null;
  } catch (error) {
    // A broken secret must surface as 503, not as "please sign in again".
    if (error instanceof ConfigError) throw error;
    return null;
  }
}

export async function requireEditor(request: Request, env: Env): Promise<Editor> {
  const editor = await verifySession(request, env);
  if (!editor) {
    throw Object.assign(new Error('Unauthorized. Please sign in again.'), { status: 401 });
  }
  return editor;
}

export async function authenticatePassword(
  login: string,
  password: string,
  request: Request,
  env: Env
): Promise<{ token: string; expiresIn: number; editor: Editor }> {
  const accounts = loadAccounts(env);
  if (!accounts.size) {
    throw new ConfigError('No editor accounts: set the EDITOR_ACCOUNTS secret (or the legacy EDITORIAL_ADMIN_PASSWORD).', 'Editorial authentication is not configured.');
  }
  if (!env.SESSION_SECRET) {
    throw new ConfigError('SESSION_SECRET is not set.', 'Editorial authentication is not configured.');
  }
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  if (env.LOGIN_LIMITER) {
    const { success } = await env.LOGIN_LIMITER.limit({ key: `login:${ip}` });
    if (!success) throw Object.assign(new Error('Too many login attempts. Try again in a minute.'), { status: 429 });
  }
  const now = Date.now();
  let state = attempts.get(ip);
  if (!state || now > state.resetAt) {
    state = { count: 0, resetAt: now + 15 * 60 * 1000 };
  }
  if (state.count >= 5) {
    attempts.set(ip, state);
    throw Object.assign(new Error('Too many login attempts. Try again in 15 minutes.'), { status: 429 });
  }

  // With the legacy shared password the login field may be left empty.
  const normalized = login.trim().toLowerCase() || (usesPersonalAccounts(env) ? '' : LEGACY_LOGIN);
  const account = accounts.get(normalized);
  let valid: boolean;
  if (account?.hash) valid = await verifyPasswordHash(password, account.hash);
  else if (account?.password) valid = equalConstantTime(password, account.password);
  else { await verifyPasswordHash(password, DUMMY_HASH); valid = false; }

  if (!valid || !account) {
    state.count += 1;
    attempts.set(ip, state);
    throw Object.assign(new Error('Invalid login or password'), { status: 401 });
  }

  attempts.delete(ip);
  return createSession(env, account);
}
