import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

// The Pages workflow passes the address the site is served from, so changing the
// custom domain in the repository settings only needs a new deployment.
// GitHub reports http:// until "Enforce HTTPS" is on; public links are always https.
const address = new URL(process.env.SITE_URL || 'https://aiponyatno.ru/');
address.protocol = 'https:';

export default defineConfig({
  site: address.origin,
  base: address.pathname,
  integrations: [sitemap({ filter: (page) => !page.includes('/editorial/') })],
});
