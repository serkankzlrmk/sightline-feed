import { error, json } from '@sveltejs/kit';
import { fetchFilters } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Countries and themes for the filter sheet. Loaded only when the sheet opens.
export const GET: RequestHandler = async ({ fetch }) => {
	try {
		return json(await fetchFilters(fetch), { headers: { 'cache-control': 'public, max-age=300' } });
	} catch {
		error(502, 'Filters unavailable');
	}
};
