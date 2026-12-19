import { filtersFromParams } from '#lib/feed.ts';
import { fetchFeed, fetchToday } from '#lib/server/backend.ts';
import type { PageServerLoad } from './$types';

// First page is rendered on the server: the first card shows without waiting for JS.
export const load: PageServerLoad = async ({ url, fetch, setHeaders }) => {
	const filters = filtersFromParams(url.searchParams);
	// The Today strip is extra: the feed shows without it if it fails.
	const today = fetchToday(fetch).catch(() => null);
	try {
		const page = await fetchFeed(fetch, filters);
		setHeaders({ 'cache-control': 'public, max-age=60' });
		return { filters, page, today: await today, error: false };
	} catch {
		return { filters, page: null, today: null, error: true };
	}
};
