import { error } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

const KINDS = new Set(['language', 'feature', 'bug', 'other']);

// Anonymous general feedback.
export const POST: RequestHandler = async (event) => {
	const body = (await event.request.json().catch(() => null)) as {
		kind?: unknown;
		message?: unknown;
	} | null;
	const message = typeof body?.message === 'string' ? body.message.trim().slice(0, 2000) : '';
	if (!body || typeof body.kind !== 'string' || !KINDS.has(body.kind) || !message) {
		error(400, 'Bad feedback');
	}
	const res = await forward(event, 'POST', '/feed/v1/feedback', {
		kind: body.kind,
		message
	}).catch(() => null);
	if (!res) error(502, 'Feedback unavailable');
	return new Response(null, { status: res.ok ? 204 : res.status === 429 ? 429 : 502 });
};
