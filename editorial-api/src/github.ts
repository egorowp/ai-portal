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

export const LIBRARY_CATEGORIES = ['terms', 'models', 'tools', 'guides', 'cases'];
export type Collection = 'news' | 'library';

const libraryDir = (env: Env) => env.GITHUB_LIBRARY_DIR || 'data/library';

/**
 * News files are addressed by name ("slug.json"); library files by
 * "library/<category>/slug.json", which the client sends URL-encoded as one
 * path segment.
 */
export function filePath(env: Env, filename: string): string {
  if (/^[a-z0-9][a-z0-9-]{0,119}\.json$/i.test(filename)) return `${env.GITHUB_CONTENT_DIR}/${filename}`;
  const library = filename.match(/^library\/([a-z]+)\/([a-z0-9][a-z0-9-]{0,119}\.json)$/i);
  if (library && LIBRARY_CATEGORIES.includes(library[1])) return `${libraryDir(env)}/${library[1]}/${library[2]}`;
  throw Object.assign(new Error('Invalid article filename'), { status: 400 });
}

interface TreeEntry { name: string; type: string; oid: string; object: { text: string | null; isTruncated?: boolean } | null }

/**
 * Load every article with a single GraphQL request. Fetching each file through
 * the Contents API costs one subrequest per article, which quickly exceeds the
 * Workers subrequest limit as the queue grows.
 */
export async function listArticles(env: Env, collection: Collection = 'news'): Promise<Array<{ filename: string; article: Article; sha: string }>> {
  if (collection === 'library') return listLibrary(env);
  const query = `query($owner: String!, $repo: String!, $expression: String!) {
    repository(owner: $owner, name: $repo) {
      object(expression: $expression) {
        ... on Tree { entries { name type oid object { ... on Blob { text isTruncated } } } }
      }
    }
  }`;
  const response = await github<{ data?: { repository?: { object?: { entries?: TreeEntry[] } | null } | null }; errors?: Array<{ message: string }> }>(
    env,
    '/graphql',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        variables: {
          owner: env.GITHUB_OWNER,
          repo: env.GITHUB_REPO,
          expression: `${env.GITHUB_BRANCH}:${env.GITHUB_CONTENT_DIR}`
        }
      })
    }
  );
  if (response.errors?.length) {
    throw Object.assign(new Error(`GitHub GraphQL error: ${response.errors[0].message}`), { status: 502 });
  }
  const entries = response.data?.repository?.object?.entries || [];
  const result: Array<{ filename: string; article: Article; sha: string }> = [];
  for (const entry of entries) {
    if (entry.type !== 'blob' || !entry.name.endsWith('.json')) continue;
    let article: Article | null = null;
    if (entry.object?.text && !entry.object.isTruncated) {
      try { article = JSON.parse(entry.object.text) as Article; } catch { article = null; }
    } else {
      // Very large blobs are not returned inline; fall back to the Contents API.
      try { article = (await getFile(env, entry.name)).article; } catch { article = null; }
    }
    if (!article || typeof article !== 'object' || typeof article.title !== 'string') continue;
    result.push({ filename: entry.name, article, sha: entry.oid });
  }
  return result;
}

interface LibraryTreeEntry { name: string; type: string; object: { entries?: TreeEntry[] } | null }

/** Every library entry of every category, in one GraphQL request. */
async function listLibrary(env: Env): Promise<Array<{ filename: string; article: Article; sha: string }>> {
  const query = `query($owner: String!, $repo: String!, $expression: String!) {
    repository(owner: $owner, name: $repo) {
      object(expression: $expression) {
        ... on Tree { entries { name type object { ... on Tree { entries { name type oid object { ... on Blob { text isTruncated } } } } } } }
      }
    }
  }`;
  const response = await github<{ data?: { repository?: { object?: { entries?: LibraryTreeEntry[] } | null } | null }; errors?: Array<{ message: string }> }>(
    env,
    '/graphql',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        variables: { owner: env.GITHUB_OWNER, repo: env.GITHUB_REPO, expression: `${env.GITHUB_BRANCH}:${libraryDir(env)}` }
      })
    }
  );
  if (response.errors?.length) {
    throw Object.assign(new Error(`GitHub GraphQL error: ${response.errors[0].message}`), { status: 502 });
  }
  const result: Array<{ filename: string; article: Article; sha: string }> = [];
  for (const folder of response.data?.repository?.object?.entries || []) {
    if (folder.type !== 'tree' || !LIBRARY_CATEGORIES.includes(folder.name)) continue;
    for (const entry of folder.object?.entries || []) {
      if (entry.type !== 'blob' || !entry.name.endsWith('.json')) continue;
      const filename = `library/${folder.name}/${entry.name}`;
      let article: Article | null = null;
      if (entry.object?.text && !entry.object.isTruncated) {
        try { article = JSON.parse(entry.object.text) as Article; } catch { article = null; }
      } else {
        try { article = (await getFile(env, filename)).article; } catch { article = null; }
      }
      if (!article || typeof article !== 'object' || typeof article.title !== 'string') continue;
      result.push({ filename, article: { ...article, category: folder.name }, sha: entry.oid });
    }
  }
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

export async function saveFile(
  env: Env,
  filename: string,
  article: Article,
  sha: string,
  message: string,
  author?: { name: string; email?: string }
): Promise<{ commit: string; sha: string }> {
  const path = filePath(env, filename);
  const content = encodeBase64Utf8(`${JSON.stringify(article, null, 2)}\n`);
  const result = await github<{ content: { sha: string }; commit: { sha: string } }>(
    env,
    `/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/contents/${path}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        content,
        sha,
        branch: env.GITHUB_BRANCH,
        // The commit author shows the editor in Git history when an email is configured.
        ...(author?.email ? { author: { name: author.name, email: author.email } } : {})
      })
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
