import type { Article, Env } from './types';

const API = 'https://api.github.com';

function encodeBase64Utf8(value: string): string {
  const bytes = new TextEncoder().encode(value);
  let binary = '';
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
  }
  return btoa(binary);
}
const headers = (env: Env) => ({
  Authorization: `Bearer ${env.GITHUB_TOKEN}`,
  Accept: 'application/vnd.github+json',
  'X-GitHub-Api-Version': '2022-11-28',
  'User-Agent': 'AI-Portal-Editorial-API'
});

export interface GitFile { path: string; sha: string; content: string; html_url?: string }

async function github<T>(env: Env, path: string, init: RequestInit = {}): Promise<T> {
  const requestHeaders = new Headers(headers(env));
  new Headers(init.headers).forEach((value, key) => requestHeaders.set(key, value));
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: requestHeaders
  });
  const body = await response.text();
  let parsed: any;
  try { parsed = body ? JSON.parse(body) : {}; } catch { parsed = { message: body }; }
  if (!response.ok) {
    const error = new Error(parsed.message || `GitHub API error ${response.status}`);
    (error as any).status = response.status;
    throw error;
  }
  return parsed as T;
}

function filePath(env: Env, filename: string): string {
  if (!/^[a-z0-9][a-z0-9-]{0,119}\.json$/i.test(filename)) {
    throw Object.assign(new Error('Invalid article filename'), { status: 400 });
  }
  return `${env.GITHUB_CONTENT_DIR}/${filename}`;
}

export async function listArticles(env: Env): Promise<Array<{ filename: string; article: Article; sha: string }>> {
  const path = `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/contents/${env.GITHUB_CONTENT_DIR}?ref=${encodeURIComponent(env.GITHUB_BRANCH)}`;
  const entries = await github<Array<{ name: string; path: string; sha: string; type: string }>>(env, path);
  const files = entries.filter(entry => entry.type === 'file' && entry.name.endsWith('.json'));
  const result = await Promise.all(files.map(async entry => {
    const file = await getFile(env, entry.name);
    return { filename: entry.name, article: file.article, sha: file.sha };
  }));
  return result;
}

export async function getFile(env: Env, filename: string): Promise<{ article: Article; sha: string; path: string }> {
  const path = filePath(env, filename);
  const result = await github<{ content: string; sha: string; path: string }>(
    env,
    `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/contents/${path}?ref=${encodeURIComponent(env.GITHUB_BRANCH)}`
  );
  const decoded = atob(result.content.replace(/\n/g, ''));
  const bytes = Uint8Array.from(decoded, char => char.charCodeAt(0));
  const article = JSON.parse(new TextDecoder().decode(bytes)) as Article;
  if (!article || typeof article !== 'object' || typeof article.title !== 'string') {
    throw Object.assign(new Error('Article JSON has an invalid shape'), { status: 422 });
  }
  return { article, sha: result.sha, path: result.path };
}

export async function saveFile(env: Env, filename: string, article: Article, sha: string, message: string): Promise<{ commit: string; sha: string }> {
  const path = filePath(env, filename);
  const content = encodeBase64Utf8(`${JSON.stringify(article, null, 2)}\n`);
  const result = await github<{ content: { sha: string }; commit: { sha: string } }>(
    env,
    `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/contents/${path}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, content, sha, branch: env.GITHUB_BRANCH })
    }
  );
  return { commit: result.commit.sha, sha: result.content.sha };
}

export async function getCommitHistory(env: Env, filename: string) {
  const path = filePath(env, filename);
  return github<Array<any>>(
    env,
    `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/commits?path=${encodeURIComponent(path)}&per_page=100`
  );
}

export async function getFileAtCommit(env: Env, filename: string, commit: string): Promise<Article> {
  const path = filePath(env, filename);
  const result = await github<{ content: string }>(
    env,
    `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/contents/${path}?ref=${encodeURIComponent(commit)}`
  );
  const decoded = atob(result.content.replace(/\n/g, ''));
  const bytes = Uint8Array.from(decoded, char => char.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes)) as Article;
}
