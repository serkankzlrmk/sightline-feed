import { error, json } from '@sveltejs/kit';
import { forward } from '#lib/server/backend.ts';
import type { RequestHandler } from './$types';

// Feedback on AI key facts. The backend takes it only from devices that opened the report.
export const PUT: RequestHandler = async ({ params, request, fetch }) => {
	if (!/^\d{1,12}$/.test(params.id)) error(404, 'Not found');
	const body = (await request.json().catch(() => null)) as {
		verdict?: unknown;
		note?: unknown;
	} | null;
	if (!body || (body.verdict !== 'correct' && body.verdict !== 'wrong')) error(400, 'Bad verdict');
	const note = typeof body.note === 'string' ? body.note.slice(0, 1000) : undefined;
	const res = await forward(
		fetch,
		'PUT',
		`/feed/v1/items/${params.id}/verdict`,
		request.headers.get('x-device-id'),
		{ verdict: body.verdict, note }
	).catch(() => null);
	if (!res) error(502, 'Feedback unavailable');
	const payload: unknown = await res.json().catch(() => ({}));
	return json(payload, { status: res.status, headers: { 'cache-control': 'no-store' } });
};
