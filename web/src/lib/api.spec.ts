import { describe, expect, it } from 'vitest';
import { getHealth } from './api';

const respond = (body: unknown, status = 200) =>
	(() =>
		Promise.resolve(new Response(JSON.stringify(body), { status }))) as unknown as typeof fetch;

describe('getHealth', () => {
	it('returns the parsed health payload', async () => {
		const body = { status: 'ok', source: { ok: true, reports: 2, newest_report: '2026-12-14' } };
		expect(await getHealth(respond(body), 'http://api')).toEqual(body);
	});

	it('returns null on an error status', async () => {
		expect(await getHealth(respond({}, 500), 'http://api')).toBeNull();
	});

	it('returns null when the backend is unreachable', async () => {
		const failing = (() => {
			return Promise.reject(new TypeError('fetch failed'));
		}) as unknown as typeof fetch;
		expect(await getHealth(failing, 'http://api')).toBeNull();
	});
});
