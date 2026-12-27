import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import { MOVED_TOPICS } from './src/data/topics.ts';

// The Pages workflow passes the address the site is served from, so changing the
// custom domain in the repository settings only needs a new deployment.
// GitHub reports http:// until "Enforce HTTPS" is on; public links are always https.
const address = new URL(process.env.SITE_URL || 'https://aiponyatno.ru/');
address.protocol = 'https:';

// Sitemap dates of articles and library entries: when the page went live.
const data = new URL('../data/', import.meta.url);
const modified = new Map();
function addDates(directory, section) {
  const folder = new URL(directory, data);
  if (!existsSync(folder)) return;
  for (const name of readdirSync(folder).filter((file) => file.endsWith('.json'))) {
    const item = JSON.parse(readFileSync(new URL(name, folder), 'utf8'));
    const date = new Date(item.site_published_at || item.review?.reviewed_at || '');
    if (item.slug && !Number.isNaN(date.getTime())) modified.set(`${section}${item.slug}/`, date.toISOString());
  }
}
addDates('news/', 'news/');
for (const category of ['terms', 'models', 'tools', 'guides', 'cases']) {
  addDates(`library/${category}/`, `library/${category}/`);
}

// The service pages have nothing to offer in search results.
const HIDDEN = ['/editorial/', '/search/'];

export default defineConfig({
  site: address.origin,
  base: address.pathname,
  // GitHub Pages cannot redirect, so Astro writes small pages that do.
  redirects: Object.fromEntries(Object.entries(MOVED_TOPICS).map(([from, to]) => [
    `/library/topics/${from}`, `${address.pathname.replace(/\/$/, '')}/library/topics/${to}/`,
  ])),
  integrations: [sitemap({
    filter: (page) => !HIDDEN.some((path) => page.endsWith(path)),
    serialize(item) {
      const path = decodeURI(new URL(item.url).pathname).slice(address.pathname.replace(/\/?$/, '/').length);
      const lastmod = modified.get(path);
      return lastmod ? { ...item, lastmod } : item;
    },
  })],
});
