import type { APIRoute } from 'astro';
import { LIBRARY_CATEGORIES, articles, comparisons, dayLabel, excerpt, libraryEntries, publicDate } from '../data/articles';

/** Compact index of every public page for the client-side search. */
export const GET: APIRoute = () => {
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const news = articles.map((article) => ({
    t: article.title,
    s: excerpt(article.summary || article.description, 220),
    k: [...(article.tags || []), article.source || '', article.original_title || ''].join(' '),
    b: excerpt([article.content?.general, article.content?.pro].join(' '), 3000),
    u: `${base}/news/${article.slug}/`,
    g: article.source || 'Новости',
    d: dayLabel(publicDate(article)),
  }));
  const library = libraryEntries.map((entry) => ({
    t: entry.title,
    s: excerpt(entry.summary, 220),
    k: (entry.related || []).join(' '),
    b: excerpt([entry.content?.general, entry.content?.pro].join(' '), 3000),
    u: `${base}/library/${entry.category}/${entry.slug}/`,
    g: `Библиотека · ${LIBRARY_CATEGORIES[entry.category].title}`,
    d: '',
    l: true,
  }));
  const compared = comparisons.map((item) => ({
    t: item.title,
    s: excerpt(item.summary, 220),
    k: ['нейросеть сервис сравнение цены тарифы подписка бесплатно', ...item.services.map((service: any) => `${service.name} ${service.maker}`)].join(' '),
    b: excerpt(item.choose.map((row: any) => `${row.need}. ${row.answer}`).join(' '), 3000),
    u: `${base}/library/compare/${item.slug}/`,
    g: 'Библиотека · Сравнения',
    d: '',
    l: true,
  }));
  const start = {
    t: 'С чего начать',
    s: 'Маршрут для новичка: статьи библиотеки по порядку, от простого к сложному.',
    k: 'новичок новичкам начинающим основы введение обучение курс маршрут ИИ',
    b: '',
    u: `${base}/start/`,
    g: 'Библиотека',
    d: '',
    l: true,
  };
  return new Response(JSON.stringify([start, ...compared, ...library, ...news]), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
