import { error, json } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestEvent, RequestHandler } from './$types';

async function relay(method: 'PUT' | 'DELETE', event: RequestEvent) {
	const { id } = event.params;
	if (!/^\d{1,12}$/.test(id)) error(404, 'Not found');
	const res = await forward(event, method, `/feed/v1/items/${id}/like`).catch(() => null);
	if (!res) error(502, 'Likes unavailable');
	if (res.status === 429) error(429, 'Too many likes, slow down');
	if (!res.ok) error(res.status === 404 ? 404 : 400, 'Like not saved');
	return json(await res.json(), { headers: { 'cache-control': 'no-store' } });
}

export const PUT: RequestHandler = (event) => relay('PUT', event);
export const DELETE: RequestHandler = (event) => relay('DELETE', event);
