import { isAbout, isMentioned } from './links';

const PUBLIC_STATUSES = ['approved', 'published'];

/** When readers could first see the article: deployment, else approval, else the source date. */
export const publicDate = (item: any): string => String(
  item.site_published_at
  || (item.review?.decision === 'approve' && item.review.reviewed_at)
  || item.published_at || item.created_at || ''
);

// Batches go live on one day, so the source date orders articles within a day.
const sortKey = (item: any): string => `${publicDate(item).slice(0, 10)} ${item.published_at || item.created_at || ''}`;

/** Approved and published news, newest first. */
export const articles = (Object.values(
  import.meta.glob('../../../data/news/*.json', { eager: true, import: 'default' })
) as any[])
  .filter((item) => PUBLIC_STATUSES.includes(item.status))
  .sort((a, b) => sortKey(b).localeCompare(sortKey(a)));

/** Shorten text to a whole-word excerpt for cards. */
export function excerpt(text: unknown, limit = 260): string {
  const value = String(text || '').replace(/\s+/g, ' ').trim();
  if (value.length <= limit) return value;
  const cut = value.slice(0, limit);
  const lastSpace = cut.lastIndexOf(' ');
  return `${(lastSpace > limit * 0.6 ? cut.slice(0, lastSpace) : cut).replace(/[\s.,;:—-]+$/, '')}…`;
}

/** "25 декабря", with the year only when it is not the current one. */
export function dayLabel(value: unknown): string {
  const date = new Date(String(value || ''));
  if (Number.isNaN(date.getTime())) return '';
  const year = (d: Date) => d.toLocaleDateString('ru-RU', { year: 'numeric', timeZone: 'Europe/Moscow' });
  return date.toLocaleDateString('ru-RU', {
    day: 'numeric', month: 'long', timeZone: 'Europe/Moscow',
    ...(year(date) === year(new Date()) ? {} : { year: 'numeric' }),
  });
}

/** Russian plural: plural(4, 'материал', 'материала', 'материалов'). */
export function plural(n: number, one: string, few: string, many: string): string {
  const tens = n % 100, units = n % 10;
  if (units === 1 && tens !== 11) return one;
  return units >= 2 && units <= 4 && (tens < 12 || tens > 14) ? few : many;
}

/** URL-safe slug that keeps Cyrillic letters. */
export function tagSlug(tag: string): string {
  return tag.trim().toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '');
}

// Source names and the generic "AI" tag appear on almost every card and do not
// describe a topic.
const NON_TOPIC_KEYS = new Set(['ai', 'ии', 'github', 'arxiv', 'hackernews', 'huggingface', 'model', 'models', 'модели']);

const tagKey = (tag: string): string => tag.trim().toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');

/** Topics that group at least `minimum` public articles. */
export function topics(minimum = 2): Array<{ slug: string; label: string; items: any[] }> {
  const groups = new Map<string, { slug: string; label: string; items: any[] }>();
  for (const article of articles) {
    const seen = new Set<string>();
    for (const tag of article.tags || []) {
      if (typeof tag !== 'string') continue;
      const key = tagKey(tag);
      if (!key || seen.has(key) || NON_TOPIC_KEYS.has(key)) continue;
      seen.add(key);
      if (!groups.has(key)) groups.set(key, { slug: tagSlug(tag), label: tag.trim(), items: [] });
      groups.get(key)!.items.push(article);
    }
  }
  return [...groups.values()]
    .filter((group) => group.items.length >= minimum)
    .sort((a, b) => b.items.length - a.items.length || a.label.localeCompare(b.label, 'ru'));
}

export const LIBRARY_CATEGORIES: Record<string, { title: string; description: string }> = {
  terms: { title: 'Термины', description: 'Базовые понятия искусственного интеллекта на трёх уровнях сложности.' },
  models: { title: 'Модели', description: 'Известные модели и семейства моделей.' },
  tools: { title: 'Инструменты', description: 'Библиотеки, сервисы и программы для работы с ИИ.' },
  guides: { title: 'Руководства', description: 'Пошаговые практические материалы.' },
  cases: { title: 'Кейсы', description: 'Примеры применения ИИ.' },
};

/** Published evergreen library entries from data/library/<category>/*.json. */
export const libraryEntries = Object.entries(
  import.meta.glob('../../../data/library/*/*.json', { eager: true, import: 'default' })
)
  .map(([path, entry]: [string, any]) => ({ ...entry, category: path.split('/').slice(-2)[0] }))
  .filter((entry) => PUBLIC_STATUSES.includes(entry.status) && entry.category in LIBRARY_CATEGORIES)
  .sort((a, b) => String(a.title).localeCompare(String(b.title), 'ru')) as any[];

/** Reading order for newcomers: each concept builds on the previous one. */
const START_PATH = ['iskusstvennyj-intellekt', 'mashinnoe-obuchenie', 'nejronnaya-set', 'transformer', 'bolshaya-yazykovaya-model'];
export const startPath = START_PATH
  .map((slug) => libraryEntries.find((entry) => entry.category === 'terms' && entry.slug === slug))
  .filter(Boolean) as any[];

/** Public news about each library entry, newest first. */
const newsByEntry = new Map<any, any[]>(
  libraryEntries.map((entry) => [entry, articles.filter((article) => isAbout(article, entry))])
);

/** Fresh news for a library page. */
export const newsAbout = (entry: any, limit = 3): any[] => (newsByEntry.get(entry) || []).slice(0, limit);

/** Library entries by how rarely they come up in the news: rare ones say more about an article. */
export const linkTargets = [...libraryEntries].sort((a, b) => newsByEntry.get(a)!.length - newsByEntry.get(b)!.length);

/** Library entries an article is about, the most specific first; failing that, the ones it mentions. */
export function libraryFor(article: any, limit = 3): any[] {
  const about = linkTargets.filter((entry) => newsByEntry.get(entry)!.includes(article));
  return (about.length ? about : linkTargets.filter((entry) => isMentioned(article, entry))).slice(0, limit);
}

/** Service comparisons from data/comparisons/*.json. The category makes their links work in TermList. */
export const comparisons = (Object.values(
  import.meta.glob('../../../data/comparisons/*.json', { eager: true, import: 'default' })
) as any[])
  .filter((item) => PUBLIC_STATUSES.includes(item.status))
  .map((item) => ({ ...item, category: 'compare' }))
  .sort((a, b) => String(a.title).localeCompare(String(b.title), 'ru'));

/** Comparisons that include or recommend a library entry. */
export const comparisonsWith = (entry: any): any[] => {
  const key = `${entry.category}/${entry.slug}`;
  return comparisons.filter((item) => item.related.includes(key) || item.services.some((service: any) => service.entry === key));
};

/** Weekly digests from data/digests/*.json, newest first. */
export const digests = (Object.values(
  import.meta.glob('../../../data/digests/*.json', { eager: true, import: 'default' })
) as any[])
  .filter((digest) => digest && digest.status === 'published' && Array.isArray(digest.items))
  .sort((a, b) => String(b.id).localeCompare(String(a.id)));
