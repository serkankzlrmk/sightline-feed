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
	dateRange,
	DATE_OPTIONS,
	addedLabel,
	publishedPhrase,
	todayCountries,
	arrivedSince,
	splitCountries,
	updatedAt,
	depth,
	depthStyle,
	surfaceAt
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

describe('date filter', () => {
	// NOW is 2026-12-16 18:00 UTC.
	it('lists the options in order, Any time last', () => {
		expect(DATE_OPTIONS.map((o) => o.label)).toEqual([
			'Today',
			'Yesterday',
			'Past 3 days',
			'Past week',
			'Any time'
		]);
	});

	it('maps each option to whole UTC publication days', () => {
		expect(dateRange('today', NOW)).toEqual({ since: '2026-12-16', before: null });
		expect(dateRange('yesterday', NOW)).toEqual({ since: '2026-12-15', before: '2026-12-16' });
		expect(dateRange('3d', NOW)).toEqual({ since: '2026-12-14', before: null });
		expect(dateRange('week', NOW)).toEqual({ since: '2026-12-10', before: null });
		expect(dateRange('', NOW)).toBeNull();
	});

	it('uses the UTC day, even just after midnight UTC', () => {
		const justAfter = new Date('2027-01-01T00:05:00Z');
		expect(dateRange('today', justAfter)).toEqual({ since: '2027-01-01', before: null });
		expect(dateRange('yesterday', justAfter)).toEqual({
			since: '2026-12-31',
			before: '2027-01-01'
		});
	});

	it('builds the backend query', () => {
		const q = backendQuery({ countries: ['SDN'], theme: 'Health', date: '3d' }, 'abc', NOW);
		expect(Object.fromEntries(new URLSearchParams(q))).toEqual({
			country: 'SDN',
			theme: 'Health',
			since: '2026-12-14',
			cursor: 'abc'
		});
	});

	it('asks for reports dated today, not reports that arrived today', () => {
		const q = backendQuery({ countries: [], theme: '', date: 'today' }, null, NOW);
		expect(Object.fromEntries(new URLSearchParams(q))).toEqual({ since: '2026-12-16' });
	});

	it('bounds Yesterday on both sides', () => {
		const q = backendQuery({ countries: [], theme: '', date: 'yesterday' }, null, NOW);
		expect(Object.fromEntries(new URLSearchParams(q))).toEqual({
			since: '2026-12-15',
			before: '2026-12-16'
		});
	});

	it('asks for arrivals when the Today strip was tapped, and keeps it in the URL', () => {
		const filters = { countries: [], theme: '', date: '' as const, arrived: true };
		expect(backendQuery(filters, null, NOW)).toBe('new=true');
		expect(filtersToParams(filters).toString()).toBe('new=1');
		expect(filtersFromParams(new URLSearchParams('new=1')).arrived).toBe(true);
		expect(filtersFromParams(new URLSearchParams('new=yes')).arrived).toBeUndefined();
		expect(activeFilterCount(filters)).toBe(1);
	});

	it('sends no date for Any time', () => {
		expect(backendQuery({ countries: [], theme: '', date: '' }, null, NOW)).toBe('');
	});

	it('keeps old links working', () => {
		expect(filtersFromParams(new URLSearchParams('date=today')).date).toBe('today');
		expect(filtersFromParams(new URLSearchParams('date=yesterday')).date).toBe('yesterday');
		expect(filtersFromParams(new URLSearchParams('date=new')).date).toBe('');
	});
});

describe('today', () => {
	const today = (names: string[]) => ({
		count: 9,
		after_count: null,
		since: '',
		newest_added_at: null,
		countries: names.map((name, i) => ({ iso3: `X${i}X`, name, count: 1 }))
	});

	it('names the top countries in a sentence', () => {
		expect(todayCountries(today([]))).toBe('');
		expect(todayCountries(today(['Sudan']))).toBe('Sudan');
		expect(todayCountries(today(['Sudan', 'Chad', 'Yemen']))).toBe('Sudan, Chad and Yemen');
	});

	it('marks cards that arrived after the last visit only', () => {
		const card = { added_at: '2026-12-18T06:05:00Z' };
		expect(arrivedSince(card, null)).toBe(false);
		expect(arrivedSince(card, '2026-12-17T20:00:00Z')).toBe(true);
		expect(arrivedSince(card, '2026-12-18T07:00:00Z')).toBe(false);
		expect(arrivedSince({ added_at: null }, '2026-12-17T20:00:00Z')).toBe(false);
	});
});

describe('display helpers', () => {
	it('formats date-only values without shifting the day', () => {
		expect(formatDate('2026-12-14')).toBe('14 Dec 2026');
		expect(formatDate(null)).toBeNull();
		expect(formatDate('not a date')).toBeNull();
	});

	it('shows the exact update time', () => {
		expect(updatedAt('2026-12-15T06:05:23.402633+00:00', 'UTC', NOW)).toBe('15 Dec, 06:05 UTC');
		expect(updatedAt('2026-12-15T06:05:23Z', 'Europe/Istanbul', NOW)).toBe('15 Dec, 09:05 GMT+3');
		expect(updatedAt('2025-12-31T22:00:00Z', 'UTC', NOW)).toBe('31 Dec 2025, 22:00 UTC');
		expect(updatedAt(null)).toBeNull();
		expect(updatedAt('garbage')).toBeNull();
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

describe('depth', () => {
	it('gets darker the further down', () => {
		expect(depth(0)).toBe(0);
		expect(depth(10)).toBeGreaterThan(depth(5));
		expect(depth(1000)).toBeLessThanOrEqual(1);
	});

	it('switches to light ink once, and stays there', () => {
		const styles = Array.from({ length: 60 }, (_, i) => depthStyle(i));
		const first = styles.findIndex((s) => s.deep);
		expect(first).toBeGreaterThan(3);
		expect(styles.slice(first).every((s) => s.deep)).toBe(true);
		expect(styles[0].vars).toContain('--bg-top:');
	});
});

describe('surfaceAt', () => {
	it('matches the card colour at rest and mixes between cards while scrolling', () => {
		expect(surfaceAt(3)).toContain('--t: 0.0%');
		expect(surfaceAt(3.5)).toContain('--t: 50.0%');
		expect(surfaceAt(-2)).toBe(surfaceAt(0));
		const at = (p: number) => surfaceAt(p).match(/--from: ([^;]+);/)?.[1];
		expect(at(4.9)).toBe(at(4));
		expect(at(5)).not.toBe(at(4));
	});
});

describe('arrival labels', () => {
	const now = new Date('2026-12-19T14:30:00Z');

	it('says when a recent report arrived', () => {
		expect(addedLabel('2026-12-19T14:10:00Z', now)).toBe('Added just now');
		expect(addedLabel('2026-12-19T06:02:11Z', now)).toBe('Added 8 h ago');
		expect(addedLabel('2026-12-17T14:00:00Z', now)).toBeNull();
		expect(addedLabel(null, now)).toBeNull();
	});

	it('words the publication date next to it', () => {
		expect(publishedPhrase('Yesterday')).toBe('Published yesterday');
		expect(publishedPhrase('3 days ago')).toBe('Published 3 days ago');
		expect(publishedPhrase('12 Dec')).toBe('Published 12 Dec');
	});
});
