import { error, json } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Get the stored AI summary for a card, or have it generated once.
export const POST: RequestHandler = async (event) => {
	if (!/^\d{1,12}$/.test(event.params.id)) error(404, 'Not found');
	const res = await forward(event, 'POST', `/feed/v1/items/${event.params.id}/summary`).catch(
		() => null
	);
	if (!res) return json({ status: 'unavailable', capsule: null }, { status: 503 });
	if (res.status === 403 || res.status === 404) error(res.status, 'No summary for this report');
	if (res.status === 429) return json({ status: 'busy', capsule: null }, { status: 429 });
	return json(await res.json(), { status: res.status, headers: { 'cache-control': 'no-store' } });
};
