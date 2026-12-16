import { describe, expect, it } from 'vitest';
import {
	activeFilterCount,
	compactCount,
	countryHue,
	publishedLabel,
	backendQuery,
	filtersFromParams,
	filtersToParams,
	formatDate,
	sinceDate,
	splitCountries,
	updatedLabel
} from './feed';

const NOW = new Date('2026-12-16T18:00:00Z');

describe('filters in the URL', () => {
	it('round-trips', () => {
		const filters = { countries: ['SDN', 'TCD'], theme: 'Health', date: 'week' as const };
		expect(filtersFromParams(filtersToParams(filters))).toEqual(filters);
	});

	it('drops invalid values', () => {
		const params = new URLSearchParams('country=sdn,XX,sdn,<b>&date=forever&theme=');
		expect(filtersFromParams(params)).toEqual({ countries: ['SDN'], theme: '', date: '' });
	});

	it('counts active filters', () => {
		expect(activeFilterCount({ countries: ['SDN', 'TCD'], theme: 'Health', date: '' })).toBe(3);
	});
});

describe('sinceDate', () => {
	it('maps presets to whole UTC days', () => {
		expect(sinceDate('', NOW)).toBeNull();
		expect(sinceDate('today', NOW)).toBe('2026-12-16');
		expect(sinceDate('3d', NOW)).toBe('2026-12-14');
		expect(sinceDate('week', NOW)).toBe('2026-12-10');
	});

	it('builds the backend query', () => {
		const q = backendQuery({ countries: ['SDN'], theme: 'Health', date: 'today' }, 'abc', NOW);
		expect(Object.fromEntries(new URLSearchParams(q))).toEqual({
			country: 'SDN',
			theme: 'Health',
			since: '2026-12-16',
			cursor: 'abc'
		});
	});
});

describe('display helpers', () => {
	it('formats date-only values without shifting the day', () => {
		expect(formatDate('2026-12-14')).toBe('14 Dec 2026');
		expect(formatDate(null)).toBeNull();
		expect(formatDate('not a date')).toBeNull();
	});

	it('labels freshness honestly', () => {
		expect(updatedLabel('2026-12-16T16:00:00Z', NOW)).toBe('Updated 2 hours ago');
		expect(updatedLabel('2026-12-15T06:05:23.402633+00:00', NOW)).toBe('Updated yesterday');
		expect(updatedLabel('2026-12-16T17:59:30Z', NOW)).toBe('Updated just now');
		expect(updatedLabel(null, NOW)).toBeNull();
	});

	it('never loses a country', () => {
		const countries = ['A', 'B', 'C', 'D'].map((n) => ({ name: n, iso3: null }));
		const { visible, hidden } = splitCountries(countries);
		expect([...visible, ...hidden]).toEqual(countries);
		expect(hidden).toHaveLength(2);
	});
});

describe('story helpers', () => {
	it('labels publication days', () => {
		expect(publishedLabel('2026-12-16', NOW)).toBe('Today');
		expect(publishedLabel('2026-12-15', NOW)).toBe('Yesterday');
		expect(publishedLabel('2026-12-13', NOW)).toBe('3 days ago');
		expect(publishedLabel('2026-12-01', NOW)).toBe('1 Dec 2026');
		expect(publishedLabel(null, NOW)).toBeNull();
	});

	it('keeps a stable hue per country', () => {
		expect(countryHue('Sudan')).toBe(countryHue('Sudan'));
		expect(countryHue('Sudan')).not.toBe(countryHue('Chad'));
		expect(countryHue(undefined)).toBe(210);
	});

	it('compacts counts', () => {
		expect(compactCount(7)).toBe('7');
		expect(compactCount(1234)).toBe('1.2K');
	});
});
