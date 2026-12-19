import type { RequestEvent } from '@sveltejs/kit';
// Server-only access to the Feed backend. The browser talks to SvelteKit routes,
// never to the backend directly, so the backend address stays private.
import { FEED_API_URL } from '$app/env/private';
import type { Card, FeedPage, FilterOptions, Filters, Today } from '#lib/feed.ts';
import { backendQuery } from '#lib/feed.ts';

export class BackendError extends Error {
	constructor(public status: number) {
		super(`Backend responded ${status}`);
	}
}

async function getJson<T>(fetchFn: typeof fetch, path: string): Promise<T> {
	const res = await fetchFn(`${FEED_API_URL}${path}`);
	if (!res.ok) throw new BackendError(res.status);
	return (await res.json()) as T;
}

export function fetchFeed(fetchFn: typeof fetch, filters: Filters, cursor?: string | null) {
	const query = backendQuery(filters, cursor);
	return getJson<FeedPage>(fetchFn, `/feed/v1${query ? `?${query}` : ''}`);
}

/** Reports that arrived in the last day. */
export function fetchToday(fetchFn: typeof fetch, after?: string | null) {
	const query = after ? `?after=${encodeURIComponent(after)}` : '';
	return getJson<Today>(fetchFn, `/feed/v1/today${query}`);
}

/** Filter options; with countries, themes are limited to those countries' cards. */
export function fetchFilters(fetchFn: typeof fetch, countries: string[] = []) {
	const query = countries.length ? `?country=${encodeURIComponent(countries.join(','))}` : '';
	return getJson<FilterOptions>(fetchFn, `/feed/v1/filters${query}`);
}

/** Where the backend would send the reader for this card, or null. */
export async function sourceLocation(fetchFn: typeof fetch, id: number): Promise<string | null> {
	const res = await fetchFn(`${FEED_API_URL}/r/${id}`, { redirect: 'manual' });
	return res.status === 302 ? res.headers.get('location') : null;
}

export function fetchCards(fetchFn: typeof fetch, ids: number[]) {
	return getJson<{ cards: Card[] }>(fetchFn, `/feed/v1/items?ids=${ids.join(',')}`);
}

export function fetchCard(fetchFn: typeof fetch, id: number) {
	return getJson<Card>(fetchFn, `/feed/v1/items/${id}`);
}

/** Pass a like/unlike or share through to the backend, keeping its status. */
type Caller = Pick<RequestEvent, 'fetch' | 'request' | 'getClientAddress'>;

/** Relay a reader action to the backend, with their device id and address for rate limits. */
export function forward(
	event: Caller,
	method: 'PUT' | 'DELETE' | 'POST',
	path: string,
	body?: unknown
) {
	const headers: Record<string, string> = {};
	const deviceId = event.request.headers.get('x-device-id');
	if (deviceId) headers['x-device-id'] = deviceId.slice(0, 64);
	try {
		headers['x-feed-client-ip'] = event.getClientAddress();
	} catch {
		// no address (e.g. prerendering): the backend falls back to ours
	}
	if (body !== undefined) headers['content-type'] = 'application/json';
	return event.fetch(`${FEED_API_URL}${path}`, {
		method,
		headers,
		body: body === undefined ? undefined : JSON.stringify(body)
	});
}
