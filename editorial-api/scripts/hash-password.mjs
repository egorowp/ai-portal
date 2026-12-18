#!/usr/bin/env node
// Create an EDITOR_ACCOUNTS entry for one editor.
// Usage: npm run hash-password -- <login> "<Display name>" [email]
// The password is read from the terminal without echo (or from stdin when piped).
import { webcrypto as crypto } from 'node:crypto';
import readline from 'node:readline';

const ITERATIONS = 100000; // must match PBKDF2_ITERATIONS in src/auth.ts
const [login, name, email] = process.argv.slice(2);
if (!login || !/^[a-z0-9][a-z0-9._-]{0,39}$/.test(login)) {
  console.error('Usage: npm run hash-password -- <login> "<Display name>" [email]');
  console.error('Login: lowercase latin letters, digits, dot, dash or underscore.');
  process.exit(1);
}

const b64url = bytes => Buffer.from(bytes).toString('base64url');

function readPassword(prompt) {
  if (!process.stdin.isTTY) {
    return new Promise(resolve => {
      let data = '';
      process.stdin.on('data', chunk => { data += chunk; });
      process.stdin.on('end', () => resolve(data.replace(/\r?\n$/, '')));
    });
  }
  return new Promise(resolve => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: true });
    rl._writeToOutput = text => { if (text.includes(prompt)) rl.output.write(prompt); };
    rl.question(prompt, answer => { rl.close(); process.stdout.write('\n'); resolve(answer); });
  });
}

const password = await readPassword(`Password for ${login}: `);
if (password.length < 12) {
  console.error('Use a password of at least 12 characters.');
  process.exit(1);
}
const salt = crypto.getRandomValues(new Uint8Array(16));
const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveBits']);
const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: ITERATIONS }, key, 256);
const hash = ['pbkdf2-sha256', ITERATIONS, b64url(salt), b64url(new Uint8Array(bits))].join('$');
const entry = { name: name || login, hash };
if (email) entry.email = email;
console.log('\nAdd this entry to the EDITOR_ACCOUNTS JSON object:\n');
console.log(JSON.stringify({ [login]: entry }, null, 2));
