import type { Env } from './types';

const SESSION_TTL_SECONDS = 8 * 60 * 60;
const encoder = new TextEncoder();
const attempts = new Map<string, { count: number; resetAt: number }>();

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

async function signingKey(secret: string, usages: KeyUsage[]): Promise<CryptoKey> {
  if (!secret || secret.length < 32) {
    throw Object.assign(new Error('SESSION_SECRET must contain at least 32 characters'), { status: 503 });
  }
  return crypto.subtle.importKey(
    'raw',
    encoder.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    usages
  );
}

export async function createSession(env: Env): Promise<{ token: string; expiresIn: number }> {
  if (!env.EDITORIAL_ADMIN_PASSWORD || !env.SESSION_SECRET) {
    throw Object.assign(new Error('Editorial authentication is not configured'), { status: 503 });
  }
  const payload = {
    sub: 'editor',
    iat: Math.floor(Date.now() / 1000),
    exp: Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS
  };
  const encoded = base64url(encoder.encode(JSON.stringify(payload)));
  const key = await signingKey(env.SESSION_SECRET, ['sign']);
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode(encoded));
  return { token: `${encoded}.${base64url(new Uint8Array(signature))}`, expiresIn: SESSION_TTL_SECONDS };
}

export async function verifySession(request: Request, env: Env): Promise<boolean> {
  const header = request.headers.get('Authorization') || '';
  if (!header.startsWith('Bearer ')) return false;
  const parts = header.slice(7).split('.');
  if (parts.length !== 2) return false;

  try {
    const key = await signingKey(env.SESSION_SECRET, ['verify']);
    // TypeScript 5.7+ models Uint8Array<ArrayBufferLike>, while
    // WebCrypto's BufferSource expects an ArrayBuffer-backed view.
    // Copy the decoded signature into a fresh ArrayBuffer for compatibility.
    const signature = fromBase64url(parts[1]);
    const signatureBuffer = new ArrayBuffer(signature.byteLength);
    new Uint8Array(signatureBuffer).set(signature);

    const valid = await crypto.subtle.verify(
      'HMAC',
      key,
      signatureBuffer,
      encoder.encode(parts[0])
    );
    if (!valid) return false;
    const payload = JSON.parse(new TextDecoder().decode(fromBase64url(parts[0])));
    return payload.sub === 'editor' &&
      Number.isFinite(payload.exp) &&
      payload.exp > Math.floor(Date.now() / 1000);
  } catch {
    return false;
  }
}

export async function requireEditor(request: Request, env: Env): Promise<string> {
  if (!await verifySession(request, env)) {
    throw Object.assign(new Error('Unauthorized. Please sign in again.'), { status: 401 });
  }
  return 'editor';
}

export async function authenticatePassword(
  password: string,
  request: Request,
  env: Env
): Promise<{ token: string; expiresIn: number }> {
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const now = Date.now();
  let state = attempts.get(ip);
  if (!state || now > state.resetAt) {
    state = { count: 0, resetAt: now + 15 * 60 * 1000 };
  }
  if (state.count >= 5) {
    attempts.set(ip, state);
    throw Object.assign(new Error('Too many login attempts. Try again in 15 minutes.'), { status: 429 });
  }

  if (!equalConstantTime(password, env.EDITORIAL_ADMIN_PASSWORD || '')) {
    state.count += 1;
    attempts.set(ip, state);
    throw Object.assign(new Error('Invalid credentials'), { status: 401 });
  }

  attempts.delete(ip);
  return createSession(env);
}
