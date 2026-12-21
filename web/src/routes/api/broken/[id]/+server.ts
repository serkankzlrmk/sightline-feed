import { error, json } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Reader reported that the official source link is broken or removed (404).
export const POST: RequestHandler = async (event) => {
	if (!/^\d{1,12}$/.test(event.params.id)) error(404, 'Not found');
	const res = await forward(event, 'POST', `/feed/v1/items/${event.params.id}/broken`).catch(
		() => null
	);
	if (!res) error(502, 'Could not report broken link');
	if (!res.ok) return new Response(await res.text(), { status: res.status });
	return json(await res.json());
};
