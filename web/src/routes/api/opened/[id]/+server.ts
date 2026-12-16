import { error } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// The reader opened the official report on this device: unlocks feedback on key facts.
export const POST: RequestHandler = async ({ params, request, fetch }) => {
	if (!/^\d{1,12}$/.test(params.id)) error(404, 'Not found');
	const res = await forward(
		fetch,
		'POST',
		`/feed/v1/items/${params.id}/opened`,
		request.headers.get('x-device-id')
	).catch(() => null);
	return new Response(null, { status: res?.ok ? 204 : 202 });
};
