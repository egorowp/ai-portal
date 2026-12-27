import type { APIRoute } from 'astro';
import { drawCard } from '../data/card-image';
import { DEFAULT_CARD } from '../data/cards';

export const GET: APIRoute = async ({ site }) =>
  new Response(await drawCard(DEFAULT_CARD, site!.host), { headers: { 'Content-Type': 'image/png' } });
