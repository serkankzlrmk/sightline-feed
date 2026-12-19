import { error, json } from '@sveltejs/kit';
import { BackendError, fetchToday } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Today's arrivals; ?after= adds how many came since then (the in-app new reports notice).
export const GET: RequestHandler = async ({ url, fetch }) => {
	try {
		const after = url.searchParams.get('after');
		const today = await fetchToday(fetch, after);
		// A check for new reports must never get an older answer from a cache.
		const cache = after ? 'no-store' : 'public, max-age=60';
		return json(today, { headers: { 'cache-control': cache } });
	} catch (e) {
		if (e instanceof BackendError && e.status === 422) error(400, 'Invalid request');
		error(502, 'Feed unavailable');
	}
};
