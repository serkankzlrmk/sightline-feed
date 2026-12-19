// Feed types (mirror the backend's /feed/v1 responses) and pure helpers.

export type Country = { name: string; iso3: string | null };

/** AI summary: 1-4 short labeled lines, chosen by the model to fit the report. */
export type Capsule = { lines: { label: string; text: string }[] };

export type SummaryResult = {
	status:
		'none' | 'generating' | 'published' | 'failed' | 'in_review' | 'quota' | 'unavailable' | 'busy';
	capsule: Capsule | null;
};

export type Card = {
	id: number;
	title: string;
	publisher: string | null;
	published_at: string | null;
	format_type: string | null;
	language: string | null;
	countries: Country[];
	themes: string[];
	event: { id: string; name: string | null } | null;
	quote: string | null;
	trust_label: 'official' | 'context' | 'unverified';
	license_policy: 'full' | 'quote_only' | 'link_only';
	summary_available: boolean;
	like_count: number;
	summary: Capsule | null;
	source_url: string | null;
	source_redirect: string;
	/** When the report reached Sightline (UTC); null for cards from before this was kept. */
	added_at: string | null;
};

/** Reports that arrived in the last day: the Today strip. */
export type Today = {
	count: number;
	/** Arrived after the `after` time asked for; null when none was given. */
	after_count: number | null;
	since: string;
	newest_added_at: string | null;
	countries: { iso3: string; name: string; count: number }[];
};

export type Freshness = { data_as_of: string | null; synced_at: string | null };

export type FeedPage = { cards: Card[]; next_cursor: string | null; freshness: Freshness };

export type FilterOptions = {
	countries: { iso3: string; name: string; count: number }[];
	themes: { name: string; count: number }[];
	freshness: Freshness;
};

// ---- Filters ---------------------------------------------------------------

export const DATE_OPTIONS = [
	{ value: '', label: 'Any time', days: null },
	// Arrival, not publication: reports are often published a day before they reach us.
	{ value: 'today', label: 'New today', days: null },
	{ value: '3d', label: 'Past 3 days', days: 2 },
	{ value: 'week', label: 'Past week', days: 6 }
] as const;

export type DateValue = (typeof DATE_OPTIONS)[number]['value'];

export type Filters = { countries: string[]; theme: string; date: DateValue };

export const EMPTY_FILTERS: Filters = { countries: [], theme: '', date: '' };

const ISO3 = /^[A-Z]{3}$/;

export function filtersFromParams(params: URLSearchParams): Filters {
	const countries = (params.get('country') ?? '')
		.split(',')
		.map((c) => c.trim().toUpperCase())
		.filter((c) => ISO3.test(c));
	const date = params.get('date') ?? '';
	return {
		countries: [...new Set(countries)],
		theme: (params.get('theme') ?? '').trim(),
		date: DATE_OPTIONS.some((o) => o.value === date) ? (date as DateValue) : ''
	};
}

export function filtersToParams(filters: Filters): URLSearchParams {
	const params = new URLSearchParams();
	if (filters.countries.length) params.set('country', filters.countries.join(','));
	if (filters.theme) params.set('theme', filters.theme);
	if (filters.date) params.set('date', filters.date);
	return params;
}

export function activeFilterCount(filters: Filters): number {
	return filters.countries.length + (filters.theme ? 1 : 0) + (filters.date ? 1 : 0);
}

/** Publication dates have no time, so date filters are whole UTC days. */
export function sinceDate(date: DateValue, now: Date = new Date()): string | null {
	const option = DATE_OPTIONS.find((o) => o.value === date);
	if (!option || option.days === null) return null;
	const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
	d.setUTCDate(d.getUTCDate() - option.days);
	return d.toISOString().slice(0, 10);
}

/** Query string for the backend feed endpoint. */
export function backendQuery(filters: Filters, cursor?: string | null, now?: Date): string {
	const params = new URLSearchParams();
	if (filters.countries.length) params.set('country', filters.countries.join(','));
	if (filters.theme) params.set('theme', filters.theme);
	const since = sinceDate(filters.date, now);
	if (since) params.set('since', since);
	if (filters.date === 'today') params.set('new', 'true');
	if (cursor) params.set('cursor', cursor);
	return params.toString();
}

/** "Sudan, Chad and Yemen": the countries with most of today's reports. */
export function todayCountries(today: Today): string {
	const names = today.countries.map((c) => c.name);
	if (names.length <= 1) return names.join('');
	return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** Did this card arrive after the reader's last visit? Never true on a first visit. */
export function arrivedSince(card: Pick<Card, 'added_at'>, lastVisit: string | null): boolean {
	return Boolean(card.added_at && lastVisit && card.added_at > lastVisit);
}

// ---- Display -----------------------------------------------------------------

/** "12 Jun 2026". Date-only values are read as UTC so they never shift a day. */
export function formatDate(value: string | null): string | null {
	if (!value) return null;
	const d = new Date(value.length === 10 ? `${value}T00:00:00Z` : value);
	if (Number.isNaN(d.getTime())) return null;
	return new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC'
	}).format(d);
}

/** "15 Dec, 06:05 UTC" in the given time zone (year shown only if not this year). Null when unknown: never guess freshness. */
export function updatedAt(
	value: string | null,
	timeZone = 'UTC',
	now: Date = new Date()
): string | null {
	if (!value) return null;
	const d = new Date(value);
	if (Number.isNaN(d.getTime())) return null;
	const sameYear = d.getUTCFullYear() === now.getUTCFullYear();
	const parts = new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		year: sameYear ? undefined : 'numeric',
		hour: '2-digit',
		minute: '2-digit',
		hourCycle: 'h23',
		timeZone,
		timeZoneName: 'short'
	}).formatToParts(d);
	const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
	const year = sameYear ? '' : ` ${get('year')}`;
	return `${get('day')} ${get('month')}${year}, ${get('hour')}:${get('minute')} ${get('timeZoneName')}`;
}

// ---- Depth: starts warm neutral light, deepens smoothly as you scroll down ---

/** 0 at the first card, approaching 1 deep in the feed. */
export function depth(index: number): number {
	return 1 - Math.exp(-Math.max(0, index) / 14);
}

const SWITCH = 0.42; // dark charcoal ink above this depth, warm paper ink below

function surfaceColor(d: number): string {
	if (d < SWITCH) {
		const t = d / SWITCH;
		// Warm archival paper (#F8F7F4) -> deeper warm stone (#CCC6BA), always crisp for dark ink.
		const sat = 20 - 8 * t;
		const light = 97.6 - 20.6 * t;
		return `hsl(38 ${sat.toFixed(1)}% ${light.toFixed(1)}%)`;
	}
	const t = (d - SWITCH) / (1 - SWITCH);
	// Skip the low-contrast mid-gray band: step cleanly into editorial charcoal -> matte obsidian.
	const sat = 12 + 6 * t;
	const light = 22 - 15 * t;
	return `hsl(222 ${sat.toFixed(1)}% ${light.toFixed(1)}%)`;
}

/** CSS variables for a card's background and whether text must switch to light ink. */
export function depthStyle(index: number) {
	const top = depth(index);
	const bottom = depth(index + 1);
	// Never cross the ink-contrast switch inside a single card.
	const bottomClamped = top < SWITCH ? Math.min(bottom, SWITCH - 0.001) : bottom;
	return {
		vars: `--bg-top: ${surfaceColor(top)}; --bg-bottom: ${surfaceColor(bottomClamped)}`,
		deep: top >= SWITCH
	};
}

/**
 * Background for a scroll position measured in cards (1.5 = halfway from card 1 to card 2).
 * The page paints this behind every card, so colours flow while scrolling instead of
 * meeting at a hard edge, including the step from light to dark ink.
 */
export function surfaceAt(position: number) {
	const p = Math.max(0, position);
	const i = Math.floor(p);
	const t = p - i;
	return `--from: ${surfaceColor(depth(i))}; --to: ${surfaceColor(depth(i + 1))}; --t: ${(t * 100).toFixed(1)}%`;
}

/** Split countries into the ones shown on the card and the rest behind "+N". */
export function splitCountries(countries: Country[], shown = 2) {
	return { visible: countries.slice(0, shown), hidden: countries.slice(shown) };
}

/** "Today", "Yesterday", "3 days ago", else the date. Publication dates have no time. */
export function publishedLabel(value: string | null, now: Date = new Date()): string | null {
	if (!value) return null;
	const day = Date.parse(`${value.slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(day)) return null;
	const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
	const days = Math.round((today - day) / 86400000);
	if (days <= 0) return 'Today';
	if (days === 1) return 'Yesterday';
	if (days < 7) return `${days} days ago`;
	return formatDate(value);
}

/** Arrivals within this long say when they came: "Added 3 h ago". */
const ADDED_WINDOW_HOURS = 48;

/** "Added just now", "Added 3 h ago"; null for older or unknown arrivals. */
export function addedLabel(value: string | null, now: Date = new Date()): string | null {
	if (!value) return null;
	const at = Date.parse(value);
	if (Number.isNaN(at)) return null;
	const hours = Math.floor((now.getTime() - at) / 3600000);
	if (hours >= ADDED_WINDOW_HOURS) return null;
	return hours < 1 ? 'Added just now' : `Added ${hours} h ago`;
}

/** Publication label for a byline that also says when the report arrived. */
export function publishedPhrase(label: string): string {
	const word = label === 'Today' || label === 'Yesterday' ? label.toLowerCase() : label;
	return `Published ${word}`;
}

/** A stable hue per country, so each place keeps its own tint across cards. */
export function countryHue(name: string | undefined): number {
	if (!name) return 210;
	let h = 0;
	for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
	return h % 360;
}

/** Compact counts: 999, 1.2K, 15K. */
export function compactCount(n: number): string {
	return new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(n);
}
