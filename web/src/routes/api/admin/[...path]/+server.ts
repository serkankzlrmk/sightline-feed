import { FEED_API_URL } from '$app/env/private';
import type { RequestHandler } from './$types';

// Relays the admin panel to the backend's /admin/v1 API, with the token the person typed.
// The backend checks the token and limits failed tries per address.
const relay: RequestHandler = async ({ params, request, fetch, getClientAddress }) => {
	if (!/^[a-z0-9/_-]{1,80}$/.test(params.path)) return new Response(null, { status: 404 });
	const headers: Record<string, string> = {
		authorization: request.headers.get('authorization')?.slice(0, 200) ?? '',
		'x-feed-client-ip': getClientAddress()
	};
	const hasBody = request.method === 'POST' || request.method === 'PUT';
	if (hasBody) headers['content-type'] = 'application/json';
	const res = await fetch(`${FEED_API_URL}/admin/v1/${params.path}`, {
		method: request.method,
		headers,
		body: hasBody ? (await request.text()).slice(0, 4000) : undefined
	});
	return new Response(res.status === 204 ? null : await res.text(), {
		status: res.status,
		headers: {
			'content-type': res.headers.get('content-type') ?? 'application/json',
			'cache-control': 'no-store'
		}
	});
};

export const GET = relay;
export const POST = relay;
export const PUT = relay;
