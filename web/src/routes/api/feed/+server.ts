import { error, json } from '@sveltejs/kit';
import { filtersFromParams } from '#lib/feed.ts';
import { BackendError, fetchFeed } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Next pages of the feed, for infinite scrolling. Same filter params as the page URL.
export const GET: RequestHandler = async ({ url, fetch }) => {
	const cursor = url.searchParams.get('cursor');
	try {
		const page = await fetchFeed(fetch, filtersFromParams(url.searchParams), cursor);
		return json(page, { headers: { 'cache-control': 'public, max-age=60' } });
	} catch (e) {
		if (e instanceof BackendError && e.status === 422) error(400, 'Invalid request');
		error(502, 'Feed unavailable');
	}
};
