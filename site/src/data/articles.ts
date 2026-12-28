import { isAbout, isMentioned } from './links';
import { PARTS } from './path';
import { topicsOf, type Topic } from './topics';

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

/** Topics that group at least `minimum` public articles, the largest first. */
export function topics(minimum = 2): Array<Topic & { items: any[] }> {
  const groups = new Map<string, Topic & { items: any[] }>();
  for (const article of articles) {
    for (const topic of topicsOf(article.tags)) {
      if (!groups.has(topic.slug)) groups.set(topic.slug, { ...topic, items: [] });
      groups.get(topic.slug)!.items.push(article);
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

/** Address of a library entry or a comparison, without the site base. */
export const entryPath = (entry: any): string => `/library/${entry.category}/${entry.slug}/`;

/** Parts of the route for newcomers with their published articles; `first` is the number of the first one. */
let steps = 0;
export const startParts = PARTS
  .map((part) => ({
    ...part,
    items: part.entries
      .map((key) => libraryEntries.find((entry) => `${entry.category}/${entry.slug}` === key))
      .filter(Boolean) as any[],
  }))
  .filter((part) => part.items.length > 0)
  .map((part, index) => {
    const first = steps + 1;
    steps += part.items.length;
    return { ...part, number: index + 1, first };
  });

/** All articles of the route in reading order. */
export const startSteps = startParts.flatMap((part) => part.items);

/** The opening articles, shown on the home page and in the library. */
export const startPath: any[] = startParts[0]?.items || [];

/** Rough reading time of the "general" texts, at an unhurried 150 words a minute. */
export const readingMinutes = (entries: any[]): number =>
  Math.max(1, Math.round(entries.reduce((sum, entry) => sum + String(entry.content?.general || '').split(/\s+/).length, 0) / 150));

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
