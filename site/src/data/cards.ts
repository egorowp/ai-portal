import { LIBRARY_CATEGORIES, articles, comparisons, digests, libraryEntries } from './articles';

/** Preview picture that messengers and social networks show next to a link. */
export interface Card { label: string; title: string; theme: 'blue' | 'yellow' | 'ink' }

const blue = (label: string, title: string): Card => ({ label, title, theme: 'blue' });

/** Pages with a picture of their own, by address; the rest use DEFAULT_CARD. */
export const cards = new Map<string, Card>([
  ['start/', { label: 'Для новичков', title: 'С чего начать знакомство с ИИ', theme: 'yellow' }],
  ['news/', blue('Новости', 'Новости об ИИ на трёх уровнях сложности')],
  ['library/', blue('Библиотека', 'Библиотека знаний об ИИ')],
  ['library/compare/', blue('Библиотека', 'Сравнения ИИ-сервисов')],
  ['digest/', { label: 'Дайджест', title: 'Главное об ИИ за неделю', theme: 'yellow' }],
  ['about/', blue('О проекте', 'Как мы пишем об искусственном интеллекте')],
  ['kids/', { label: 'Для школьников', title: 'ИИ для школьников', theme: 'yellow' }],
  ['pro/', { label: 'Для специалистов', title: 'ИИ для специалистов', theme: 'ink' }],
  ...Object.entries(LIBRARY_CATEGORIES).map(([key, meta]): [string, Card] => [`library/${key}/`, blue('Библиотека', meta.title)]),
  ...articles.map((item): [string, Card] => [`news/${item.slug}/`, blue('Новости', item.title)]),
  ...libraryEntries.map((item): [string, Card] => [`library/${item.category}/${item.slug}/`, blue(LIBRARY_CATEGORIES[item.category].title, item.title)]),
  ...comparisons.map((item): [string, Card] => [`library/compare/${item.slug}/`, blue('Сравнение сервисов', item.title)]),
  ...digests.map((item): [string, Card] => [`digest/${item.id}/`, { label: 'Дайджест за неделю', title: item.title.replace(/^Дайджест AI Portal: /, ''), theme: 'yellow' }]),
]);

export const DEFAULT_CARD = blue('', 'Искусственный интеллект на вашем уровне');

/** Address of the picture for a page such as "/news/slug/". */
export function cardImage(page: string): string {
  const key = page.replace(/^\//, '').replace(/\/?$/, '/');
  return cards.has(key) ? `/og/${key.slice(0, -1)}.png` : '/og-default.png';
}
