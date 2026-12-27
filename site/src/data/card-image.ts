import satori from 'satori';
import sharp from 'sharp';
import cyrillic from '../assets/og/geologica-cyrillic-700.ttf?inline';
import latin from '../assets/og/geologica-latin-700.ttf?inline';
import type { Card } from './cards';

// Geologica Bold without other weights: satori reads neither woff2 nor variable fonts.
const font = (name: string, uri: string) => ({ name, data: Buffer.from(uri.slice(uri.indexOf(',') + 1), 'base64'), weight: 700 as const });
const fonts = [font('Cyrillic', cyrillic), font('Latin', latin)];

const THEMES = {
  blue: { background: '#2447d8', color: '#fff', accent: '#ffd233' },
  yellow: { background: '#ffd233', color: '#15172b', accent: '#2447d8' },
  ink: { background: '#15172b', color: '#fff', accent: '#ffd233' },
};

const box = (style: Record<string, unknown>, ...children: unknown[]) => ({ type: 'div', props: { style: { display: 'flex', ...style }, children } });

/** The level mark of the site: seven circles, the middle one in the accent colour. */
function mark(size: number, color: string, accent: string) {
  const step = size / 3;
  const circles = [[-1, -0.5], [-1, 0.5], [0, -1], [0, 0], [0, 1], [1, -0.5], [1, 0.5]].map(([row, column]) => ({
    type: 'circle',
    props: { cx: size / 2 + column * step, cy: size / 2 + row * step * 0.866, r: step * 0.43, fill: row === 0 && column === 0 ? accent : color },
  }));
  return { type: 'svg', props: { width: size, height: size, viewBox: `0 0 ${size} ${size}`, children: circles } };
}

const titleSize = (length: number) => length <= 30 ? 92 : length <= 60 ? 72 : length <= 95 ? 60 : 50;

/** Draws a 1200×630 PNG. */
export async function drawCard(card: Card, host: string): Promise<Uint8Array<ArrayBuffer>> {
  const { background, color, accent } = THEMES[card.theme];
  // The font has the ordinary hyphen only.
  const title = card.title.replace(/‑/g, '-');
  const tree = box(
    { boxSizing: 'border-box', width: '100%', height: '100%', flexDirection: 'column', justifyContent: 'space-between', padding: '56px 64px', background, color, fontFamily: 'Cyrillic, Latin' },
    box({ justifyContent: 'space-between', alignItems: 'center', fontSize: 34 },
      box({ alignItems: 'center', gap: 18 }, mark(60, color, accent), 'AI Portal'),
      box({}, card.label)),
    box({ display: 'block', fontSize: titleSize(title.length), lineHeight: 1.12, letterSpacing: '-0.025em', lineClamp: 5, overflowWrap: 'anywhere' }, title),
    box({ justifyContent: 'space-between', alignItems: 'center', fontSize: 30 }, box({}, 'Понятный искусственный интеллект'), box({}, host)),
  );
  const svg = await satori(tree as any, { width: 1200, height: 630, fonts });
  return new Uint8Array(await sharp(Buffer.from(svg)).png({ palette: true }).toBuffer());
}
