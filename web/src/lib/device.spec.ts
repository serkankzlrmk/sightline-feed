import { afterEach, describe, expect, it, vi } from 'vitest';
import { newId } from './device.ts';

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe('newId', () => {
	afterEach(() => vi.unstubAllGlobals());

	it('makes a v4 uuid', () => {
		expect(newId()).toMatch(UUID_V4);
	});

	it('works on plain http pages, where randomUUID is missing', () => {
		vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) });
		const a = newId();
		expect(a).toMatch(UUID_V4);
		expect(newId()).not.toBe(a);
	});
});
