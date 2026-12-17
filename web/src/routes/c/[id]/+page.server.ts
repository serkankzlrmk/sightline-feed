import { error } from '@sveltejs/kit';
import { BackendError, fetchCard } from '#lib/server/backend.ts';
import type { PageServerLoad } from './$types';

// A single shared card. Shared links open here, then the reader can continue to the feed.
export const load: PageServerLoad = async ({ params, fetch, setHeaders }) => {
	if (!/^\d{1,12}$/.test(params.id)) error(404, 'Report not found');
	try {
		const card = await fetchCard(fetch, Number(params.id));
		setHeaders({ 'cache-control': 'public, max-age=300' });
		return { card };
	} catch (e) {
		if (e instanceof BackendError && e.status === 404) error(404, 'Report not found');
		error(502, 'Report unavailable');
	}
};
