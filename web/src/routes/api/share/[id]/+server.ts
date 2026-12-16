import { error } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Counts a share. No record of who shared or where.
export const POST: RequestHandler = async (event) => {
	if (!/^\d{1,12}$/.test(event.params.id)) error(404, 'Not found');
	const res = await forward(event, 'POST', `/feed/v1/items/${event.params.id}/share`).catch(
		() => null
	);
	return new Response(null, { status: res?.ok ? 204 : 502 });
};
