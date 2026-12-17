import { error, json } from '@sveltejs/kit';
import { MAX_SAVED } from '#lib/device.ts';
import { BackendError, fetchCards } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Cards for the device's reading list, by id, in the order given.
export const GET: RequestHandler = async ({ url, fetch }) => {
	const raw = url.searchParams.get('ids') ?? '';
	if (!/^\d{1,12}(,\d{1,12})*$/.test(raw)) return json({ cards: [] });
	const ids = raw.split(',').map(Number).slice(0, MAX_SAVED);
	try {
		return json(await fetchCards(fetch, ids), {
			headers: { 'cache-control': 'private, max-age=60' }
		});
	} catch (e) {
		if (e instanceof BackendError && e.status === 422) error(400, 'Invalid request');
		error(502, 'Saved reports unavailable');
	}
};
