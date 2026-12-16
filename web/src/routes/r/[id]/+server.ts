import { error, redirect } from '@sveltejs/kit';
import { sourceLocation } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// "View original report": the backend counts the click and gives the official link.
export const GET: RequestHandler = async ({ params, fetch, setHeaders }) => {
	const id = Number(params.id);
	if (!Number.isInteger(id) || id <= 0) error(404, 'Not found');
	const location = await sourceLocation(fetch, id).catch(() => null);
	if (!location || !/^https?:\/\//i.test(location)) error(404, 'Source unavailable');
	setHeaders({ 'cache-control': 'no-store' });
	// Location comes from our backend and is checked to be http(s) above.
	redirect(302, location, { external: true });
};
