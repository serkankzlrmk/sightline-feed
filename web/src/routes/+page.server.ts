import { FEED_API_URL } from '$app/env/private';
import { getHealth } from '#lib/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ fetch }) => {
	return { health: await getHealth(fetch, FEED_API_URL) };
};
