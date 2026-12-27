import type { APIRoute } from 'astro';
import { drawCard } from '../../data/card-image';
import { cards } from '../../data/cards';

export const getStaticPaths = () => [...cards].map(([page, card]) => ({ params: { page: page.slice(0, -1) }, props: { card } }));

export const GET: APIRoute = async ({ props, site }) =>
  new Response(await drawCard(props.card, site!.host), { headers: { 'Content-Type': 'image/png' } });
