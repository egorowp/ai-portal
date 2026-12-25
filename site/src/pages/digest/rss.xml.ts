import type { APIRoute } from 'astro';
import { digests } from '../../data/articles';

const escapeXml = (value: unknown): string =>
  String(value ?? '').replace(/[<>&'"]/g, (char) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', "'": '&apos;', '"': '&quot;' })[char]!);

/**
 * One item per weekly digest, with the full list as HTML in the description,
 * so RSS-to-email services can send it as a newsletter.
 */
export const GET: APIRoute = ({ site }) => {
  const root = new URL(import.meta.env.BASE_URL, site).href.replace(/\/?$/, '/');
  const items = digests.slice(0, 20).map((digest) => {
    const link = `${root}digest/${digest.id}/`;
    const html = [
      '<ol>',
      ...digest.items.map((item: any) =>
        `<li><p><a href="${escapeXml(`${root}news/${item.slug}/`)}"><strong>${escapeXml(item.title)}</strong></a></p><p>${escapeXml(item.summary)}</p></li>`),
      '</ol>',
      ...(digest.library?.length
        ? ['<h3>Новое в библиотеке</h3><ul>', ...digest.library.map((item: any) =>
            `<li><a href="${escapeXml(`${root}library/${item.category}/${item.slug}/`)}">${escapeXml(item.title)}</a> — ${escapeXml(item.summary)}</li>`), '</ul>']
        : []),
    ].join('');
    const published = new Date(digest.created_at);
    return `    <item>
      <title>${escapeXml(digest.title)}</title>
      <link>${escapeXml(link)}</link>
      <guid isPermaLink="true">${escapeXml(link)}</guid>
      <pubDate>${(Number.isNaN(published.getTime()) ? new Date(0) : published).toUTCString()}</pubDate>
      <description>${escapeXml(html)}</description>
    </item>`;
  });
  const body = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>AI Portal — еженедельный дайджест</title>
    <link>${escapeXml(`${root}digest/`)}</link>
    <atom:link href="${escapeXml(`${root}digest/rss.xml`)}" rel="self" type="application/rss+xml"/>
    <description>Лучшие материалы AI Portal за неделю.</description>
    <language>ru</language>
${items.join('\n')}
  </channel>
</rss>
`;
  return new Response(body, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } });
};
