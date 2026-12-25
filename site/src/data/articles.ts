const PUBLIC_STATUSES = ['approved', 'published'];

const sortKey = (item: any): string => String(item.published_at || item.created_at || '');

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

/** Weekly digests from data/digests/*.json, newest first. */
export const digests = (Object.values(
  import.meta.glob('../../../data/digests/*.json', { eager: true, import: 'default' })
) as any[])
  .filter((digest) => digest && digest.status === 'published' && Array.isArray(digest.items))
  .sort((a, b) => String(b.id).localeCompare(String(a.id)));
