import { error, json } from '@sveltejs/kit';
import { filtersFromParams } from '#lib/feed.ts';
import { fetchFilters } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Countries and themes for the filter sheet. ?country=SDN,TCD limits themes to those countries.
export const GET: RequestHandler = async ({ url, fetch }) => {
	const { countries } = filtersFromParams(url.searchParams);
	try {
		return json(await fetchFilters(fetch, countries), {
			headers: { 'cache-control': 'public, max-age=300' }
		});
	} catch {
		error(502, 'Filters unavailable');
	}
};
