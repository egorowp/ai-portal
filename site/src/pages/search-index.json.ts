import type { APIRoute } from 'astro';
import { LIBRARY_CATEGORIES, articles, excerpt, libraryEntries } from '../data/articles';

/** Compact index of every public page for the client-side search. */
export const GET: APIRoute = () => {
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const news = articles.map((article) => ({
    t: article.title,
    s: excerpt(article.summary || article.description, 220),
    k: [...(article.tags || []), article.source || ''].join(' '),
    b: excerpt([article.content?.general, article.content?.pro].join(' '), 1200),
    u: `${base}/news/${article.slug}/`,
    g: article.source || 'Новости',
    d: String(article.site_published_at || article.published_at || article.created_at || '').slice(0, 10),
  }));
  const library = libraryEntries.map((entry) => ({
    t: entry.title,
    s: excerpt(entry.summary, 220),
    k: (entry.related || []).join(' '),
    b: excerpt([entry.content?.general, entry.content?.pro].join(' '), 1200),
    u: `${base}/library/${entry.category}/${entry.slug}/`,
    g: `Библиотека · ${LIBRARY_CATEGORIES[entry.category].title}`,
    d: '',
  }));
  return new Response(JSON.stringify([...library, ...news]), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
