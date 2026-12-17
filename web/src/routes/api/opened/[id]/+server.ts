import { error } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// The reader opened the official report on this device: unlocks feedback on key facts.
export const POST: RequestHandler = async (event) => {
	if (!/^\d{1,12}$/.test(event.params.id)) error(404, 'Not found');
	const res = await forward(event, 'POST', `/feed/v1/items/${event.params.id}/opened`).catch(
		() => null
	);
	return new Response(null, { status: res?.ok ? 204 : 202 });
};
