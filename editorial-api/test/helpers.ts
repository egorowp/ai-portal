import type { Env } from '../src/types';

export function makeEnv(overrides: Partial<Env> = {}): Env {
  return {
    GITHUB_TOKEN: 'token',
    GITHUB_OWNER: 'owner',
    GITHUB_REPO: 'repo',
    GITHUB_BRANCH: 'main',
    GITHUB_CONTENT_DIR: 'data/news',
    SESSION_SECRET: 's'.repeat(40),
    ALLOWED_ORIGIN: 'https://example.github.io',
    ...overrides,
  };
}

export function loginRequest(ip = '203.0.113.1'): Request {
  return new Request('https://api.example/api/login', { method: 'POST', headers: { 'CF-Connecting-IP': ip } });
}
