import { authenticatePassword, ConfigError, loadAccounts, requireEditor, usesPersonalAccounts, verifySession } from './auth';
import { getCommitHistory, getFile, getFileAtCommit, listArticles, saveFile } from './github';
import { addEvent, applyEditableFields, ensureReview, rejectReason } from './review';
import type { Article, Env } from './types';

function json(data: unknown, status = 200, origin = '*'): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'Access-Control-Allow-Origin': origin,
      'Access-Control-Allow-Methods': 'GET, PUT, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      'Vary': 'Origin'
    }
  });
}

function filenameFromPath(path: string): string {
  const match = path.match(/^\/api\/articles\/([^/]+)(?:\/(approve|revision|reject|history|diff|restore))?\/?$/);
  if (!match) throw Object.assign(new Error('Not found'), { status: 404 });
  return decodeURIComponent(match[1]);
}

function safeComment(value: unknown): string {
  if (typeof value !== 'string' || value.length > 2000) throw Object.assign(new Error('A comment of up to 2000 characters is required'), { status: 422 });
  return value.trim();
}

async function handle(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const origin = request.headers.get('Origin') || '';
  if (request.method === 'OPTIONS') {
    if (origin !== env.ALLOWED_ORIGIN) return json({ error: 'Origin not allowed' }, 403, env.ALLOWED_ORIGIN);
    return new Response(null, { status: 204, headers: {
      'Access-Control-Allow-Origin': env.ALLOWED_ORIGIN,
      'Access-Control-Allow-Methods': 'GET, PUT, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      'Access-Control-Max-Age': '86400',
      'Vary': 'Origin'
    }});
  }
  if (origin && origin !== env.ALLOWED_ORIGIN) return json({ error: 'Origin not allowed' }, 403, env.ALLOWED_ORIGIN);
  if (!env.GITHUB_TOKEN) {
    return json({ error: 'GITHUB_TOKEN is not configured.' }, 503, env.ALLOWED_ORIGIN);
  }

  if (request.method === 'GET' && url.pathname === '/health') {
    let authConfigured = Boolean(env.SESSION_SECRET);
    let authError: string | undefined;
    try {
      authConfigured = authConfigured && loadAccounts(env).size > 0;
    } catch (error) {
      if (!(error instanceof ConfigError)) throw error;
      console.error(`[editorial-api] GET /health: ${error.message}`);
      authConfigured = false;
      authError = error.publicMessage;
    }
    return json({
      status: 'ok',
      service: 'ai-portal-editorial-api',
      githubConfigured: Boolean(env.GITHUB_TOKEN && env.GITHUB_OWNER && env.GITHUB_REPO),
      authConfigured,
      authError,
      personalAccounts: usesPersonalAccounts(env),
      timestamp: new Date().toISOString()
    }, 200, env.ALLOWED_ORIGIN);
  }

  if (request.method === 'POST' && url.pathname === '/api/login') {
    const length = Number(request.headers.get('Content-Length') || 0);
    if (length > 4096) return json({ error: 'Request body is too large' }, 413, env.ALLOWED_ORIGIN);
    const body = await request.json().catch(() => ({})) as { login?: unknown; password?: unknown };
    const login = typeof body.login === 'string' ? body.login.slice(0, 40) : '';
    if (typeof body.password !== 'string' || body.password.length > 1024) {
      return json({ error: 'Password is required' }, 400, env.ALLOWED_ORIGIN);
    }
    const session = await authenticatePassword(login, body.password, request, env);
    return json({ success: true, ...session }, 200, env.ALLOWED_ORIGIN);
  }

  if (request.method === 'GET' && url.pathname === '/api/session') {
    const editor = await verifySession(request, env);
    return json(
      { authenticated: Boolean(editor), editor: editor ? { login: editor.login, name: editor.name } : null, personalAccounts: usesPersonalAccounts(env) },
      editor ? 200 : 401,
      env.ALLOWED_ORIGIN
    );
  }

  const actor = await requireEditor(request, env);
  if (request.method === 'GET' && url.pathname === '/api/articles') {
    const status = url.searchParams.get('status') || 'review';
    const collection = url.searchParams.get('collection') === 'library' ? 'library' : 'news';
    const all = await listArticles(env, collection);
    const filtered = status === 'all' ? all : all.filter(item => item.article.status === status);
    filtered.sort((a, b) => String(b.article.generated_at || b.article.created_at || '').localeCompare(String(a.article.generated_at || a.article.created_at || '')));
    return json({ articles: filtered.map(item => ({ filename: item.filename, sha: item.sha, article: ensureReview(item.article) })) }, 200, env.ALLOWED_ORIGIN);
  }

  if (url.pathname.startsWith('/api/articles/')) {
    const filename = filenameFromPath(url.pathname);
    const action = url.pathname.match(/^\/api\/articles\/[^/]+\/(approve|revision|reject|history|diff|restore)\/?$/)?.[1];
    if (request.method === 'GET' && !action) {
      const file = await getFile(env, filename);
      return json({ filename, sha: file.sha, article: ensureReview(file.article) }, 200, env.ALLOWED_ORIGIN);
    }
    if (request.method === 'GET' && action === 'history') {
      const [file, commits] = await Promise.all([getFile(env, filename), getCommitHistory(env, filename)]);
      return json({
        review: ensureReview(file.article).review,
        commits: commits.map(commit => ({ sha: commit.sha, message: commit.commit?.message || '', author: commit.commit?.author?.name || commit.author?.login || 'unknown', date: commit.commit?.author?.date || '', url: commit.html_url }))
      }, 200, env.ALLOWED_ORIGIN);
    }
    if (request.method === 'GET' && action === 'diff') {
      const commit = url.searchParams.get('commit') || '';
      if (!/^[0-9a-f]{40}$/i.test(commit)) return json({ error: 'Invalid commit SHA' }, 400, env.ALLOWED_ORIGIN);
      const [current, commits] = await Promise.all([getFile(env, filename), getCommitHistory(env, filename)]);
      if (!commits.some(item => item.sha === commit)) return json({ error: 'Commit does not belong to this article history.' }, 400, env.ALLOWED_ORIGIN);
      const previous = await getFileAtCommit(env, filename, commit);
      const pick = (article: Article) => ({
        title: article.title, summary: article.summary || '',
        kids: article.content?.kids || '', general: article.content?.general || '', pro: article.content?.pro || '',
        tags: article.tags || [], status: article.status
      });
      return json({ commit, previous: pick(previous), current: pick(current.article) }, 200, env.ALLOWED_ORIGIN);
    }

    if (request.method === 'PUT' && !action) {
      const body = await request.json() as any;
      const file = await getFile(env, filename);
      if (!body.sha || body.sha !== file.sha) return json({ error: 'Conflict: article was changed by another editor. Reload the latest version.' }, 409, env.ALLOWED_ORIGIN);
      const article = ensureReview(file.article);
      if (!['review', 'revision'].includes(article.status)) return json({ error: 'Only review/revision articles can be edited.' }, 409, env.ALLOWED_ORIGIN);
      applyEditableFields(article, body.article);
      addEvent(article, 'edited', article.status, actor, safeComment(body.comment || 'Editorial draft saved'));
      const saved = await saveFile(env, filename, article, file.sha, `editorial: save ${article.slug} by ${actor.login}`, actor);
      return json({ ok: true, status: article.status, commit: saved.commit, sha: saved.sha }, 200, env.ALLOWED_ORIGIN);
    }

    if (request.method === 'POST' && ['approve', 'revision', 'reject'].includes(action || '')) {
      const body = await request.json().catch(() => ({})) as any;
      const file = await getFile(env, filename);
      if (!body.sha || body.sha !== file.sha) return json({ error: 'Conflict: article was changed by another editor. Reload the latest version.' }, 409, env.ALLOWED_ORIGIN);
      const article = ensureReview(file.article);
      if (!['review', 'revision'].includes(article.status)) return json({ error: `Cannot ${action} an article with status ${article.status}.` }, 409, env.ALLOWED_ORIGIN);
      if (body.article) applyEditableFields(article, body.article);
      const comment = safeComment(body.comment || '');
      if (action === 'revision' && !comment) return json({ error: 'A comment is required for revision.' }, 422, env.ALLOWED_ORIGIN);
      const reason = action === 'reject' ? rejectReason(body.reason, comment) : undefined;
      const nextStatus = action === 'approve' ? 'approved' : action === 'revision' ? 'revision' : 'rejected';
      addEvent(article, action!, nextStatus, actor, comment, reason);
      const saved = await saveFile(env, filename, article, file.sha, `editorial: ${action} ${article.slug} by ${actor.login}`, actor);
      return json({ ok: true, status: nextStatus, commit: saved.commit, sha: saved.sha }, 200, env.ALLOWED_ORIGIN);
    }

    if (request.method === 'POST' && action === 'restore') {
      const body = await request.json() as any;
      const targetCommit = String(body.commit || '');
      if (!/^[0-9a-f]{40}$/i.test(targetCommit)) return json({ error: 'Invalid commit SHA' }, 400, env.ALLOWED_ORIGIN);
      const [current, commits] = await Promise.all([getFile(env, filename), getCommitHistory(env, filename)]);
      if (!commits.some(commit => commit.sha === targetCommit)) return json({ error: 'Commit does not belong to this article history.' }, 400, env.ALLOWED_ORIGIN);
      if (body.sha !== current.sha) return json({ error: 'Conflict: article was changed by another editor. Reload the latest version.' }, 409, env.ALLOWED_ORIGIN);
      const restored = ensureReview(await getFileAtCommit(env, filename, targetCommit));
      restored.review = current.article.review || {};
      ensureReview(restored);
      if (!['review', 'revision'].includes(restored.status)) restored.status = 'review';
      addEvent(restored, 'restored', restored.status, actor, `Restored content from commit ${targetCommit.slice(0, 7)}`);
      const saved = await saveFile(env, filename, restored, current.sha, `editorial: restore ${restored.slug} from ${targetCommit.slice(0, 7)} by ${actor.login}`, actor);
      return json({ ok: true, status: restored.status, commit: saved.commit, sha: saved.sha }, 200, env.ALLOWED_ORIGIN);
    }
  }
  return json({ error: 'Not found' }, 404, env.ALLOWED_ORIGIN);
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    try {
      return await handle(request, env);
    } catch (error) {
      const status = Number((error as any)?.status) || 500;
      const where = `${request.method} ${new URL(request.url).pathname}`;
      if (error instanceof ConfigError) {
        console.error(`[editorial-api] ${where} -> ${status} configuration error: ${error.message}`);
        return json({ error: `${error.publicMessage} Details are in the Worker logs.` }, status, env.ALLOWED_ORIGIN || '*');
      }
      if (status >= 500) {
        console.error(`[editorial-api] ${where} -> ${status}:`, error instanceof Error ? (error.stack || error.message) : error);
      }
      const message = status >= 500 ? 'Editorial API request failed. Check Worker logs.' : (error as Error).message;
      return json({ error: message }, status, env.ALLOWED_ORIGIN || '*');
    }
  }
};
