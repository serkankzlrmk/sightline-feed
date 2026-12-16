import { error } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Counts a share. No record of who shared or where.
export const POST: RequestHandler = async ({ params, fetch }) => {
	if (!/^\d{1,12}$/.test(params.id)) error(404, 'Not found');
	const res = await forward(fetch, 'POST', `/feed/v1/items/${params.id}/share`).catch(() => null);
	return new Response(null, { status: res?.ok ? 204 : 502 });
};
