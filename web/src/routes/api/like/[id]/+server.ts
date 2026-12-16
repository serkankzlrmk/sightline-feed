import { error, json } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

async function relay(
	method: 'PUT' | 'DELETE',
	id: string,
	request: Request,
	fetchFn: typeof fetch
) {
	if (!/^\d{1,12}$/.test(id)) error(404, 'Not found');
	const res = await forward(
		fetchFn,
		method,
		`/feed/v1/items/${id}/like`,
		request.headers.get('x-device-id')
	).catch(() => null);
	if (!res) error(502, 'Likes unavailable');
	if (!res.ok) error(res.status === 404 ? 404 : 400, 'Like not saved');
	return json(await res.json(), { headers: { 'cache-control': 'no-store' } });
}

export const PUT: RequestHandler = ({ params, request, fetch }) =>
	relay('PUT', params.id, request, fetch);
export const DELETE: RequestHandler = ({ params, request, fetch }) =>
	relay('DELETE', params.id, request, fetch);
