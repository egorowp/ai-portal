import type { APIRoute } from 'astro';
import { articles, excerpt } from '../data/articles';

const escapeXml = (value: unknown): string =>
  String(value ?? '').replace(/[<>&'"]/g, (char) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', "'": '&apos;', '"': '&quot;' })[char]!);

const rfc822 = (value: unknown): string => {
  const date = new Date(String(value || ''));
  return Number.isNaN(date.getTime()) ? new Date(0).toUTCString() : date.toUTCString();
};

/** The 50 newest published news articles. */
export const GET: APIRoute = ({ site }) => {
  const root = new URL(import.meta.env.BASE_URL, site).href.replace(/\/?$/, '/');
  const items = articles.slice(0, 50).map((article) => {
    const link = `${root}news/${article.slug}/`;
    return `    <item>
      <title>${escapeXml(article.title)}</title>
      <link>${escapeXml(link)}</link>
      <guid isPermaLink="true">${escapeXml(link)}</guid>
      <pubDate>${rfc822(article.site_published_at || article.published_at || article.created_at)}</pubDate>
      <description>${escapeXml(excerpt(article.summary || article.content?.general || article.description, 600))}</description>
${(article.tags || []).slice(0, 6).map((tag: string) => `      <category>${escapeXml(tag)}</category>`).join('\n')}
    </item>`;
  });
  const body = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>AI Portal — новости</title>
    <link>${escapeXml(root)}</link>
    <atom:link href="${escapeXml(`${root}rss.xml`)}" rel="self" type="application/rss+xml"/>
    <description>Новости искусственного интеллекта на русском языке, на трёх уровнях сложности.</description>
    <language>ru</language>
${items.join('\n')}
  </channel>
</rss>
`;
  return new Response(body, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } });
};
