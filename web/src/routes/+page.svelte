<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import FeedCard from '#lib/components/FeedCard.svelte';
	import FeedHeader from '#lib/components/FeedHeader.svelte';
	import FilterSheet from '#lib/components/FilterSheet.svelte';
	import {
		activeFilterCount,
		arrivedSince,
		EMPTY_FILTERS,
		filtersToParams,
		todayCountries,
		depthStyle,
		surfaceAt,
		updatedAt,
		type Card,
		type FeedPage,
		type Filters,
		type Today
	} from '#lib/feed.ts';
	import { syncStatusBar } from '#lib/native.ts';
	import type { PageProps } from './$types';

	const FILTERS_KEY = 'feed:filters';
	const HINT_KEY = 'feed:hint-seen';
	const VISIT_KEY = 'feed:last-visit';

	let { data }: PageProps = $props();

	// Cards beyond the first server-rendered page are appended here.
	let extra: Card[] = $state([]);
	let cursor: string | null = $state(null);
	let loadingMore = $state(false);
	let moreError = $state(false);

	// Endless Reels continuation: once a filtered feed finishes, stream global reports below.
	let beyondCards: Card[] = $state([]);
	let beyondCursor: string | null = $state(null);
	let beyondStarted = $state(false);
	let loadingBeyond = $state(false);
	let beyondError = $state(false);

	let showHint = $state(false);
	// The previous visit, read once: cards that arrived after it are marked New all visit long.
	let lastVisit: string | null = $state(null);
	// Arrived since the last visit (strip) and since this page loaded (the in-app notice).
	let sinceVisit = $state(0);
	let arrived = $state(0);
	let filtersOpen = $state(false);
	let sentinel: HTMLElement | undefined = $state();
	// Server renders UTC; the browser switches to the reader's own time zone.
	let timeZone = $state('UTC');
	// Track active card so the header smoothly adapts when scrolled onto deep cards.
	let current = $state(0);
	// Scroll position in cards, for the background that darkens as you go.
	let position = $state(0);
	const backdrop = $derived(surfaceAt(position));
	let minimalHeader = $state(false);

	const cards = $derived([...(data.page?.cards ?? []), ...extra]);
	const seenIds = $derived(new Set(cards.map((c) => c.id)));
	const uniqueBeyond = $derived(beyondCards.filter((c) => !seenIds.has(c.id)));
	const updated = $derived(updatedAt(data.page?.freshness.data_as_of ?? null, timeZone));
	const totalCount = $derived(cards.length + uniqueBeyond.length);
	const caughtUpStyle = $derived(depthStyle(cards.length));
	const endStyle = $derived(depthStyle(totalCount));
	const activeCount = $derived(activeFilterCount(data.filters));
	const showCaughtUp = $derived(activeCount > 0 && !cursor && cards.length > 0);
	const today = $derived(
		activeCount === 0 && data.today && data.today.count > 0 ? data.today : null
	);
	// The notice counts arrivals, so it only shows where a refresh brings every one of them
	// in: the full feed and the arrivals view. Date filters follow the report's own date.
	const arrivalsOnly = $derived(activeCount === 1 && !!data.filters.arrived);
	const noticeOn = $derived(activeCount === 0 || arrivalsOnly);
	const newestLoaded = $derived(
		data.today?.newest_added_at ??
			cards.reduce<string | null>(
				(max, c) => (c.added_at && (!max || c.added_at > max) ? c.added_at : max),
				null
			)
	);
	const headerDeep = $derived(cards.length > 0 && depthStyle(Math.min(current, totalCount)).deep);

	$effect(() => {
		void syncStatusBar(headerDeep);
	});

	// New filters -> new first page from the server: reset appended pages and continuation.
	$effect.pre(() => {
		extra = [];
		cursor = data.page?.next_cursor ?? null;
		moreError = false;
		beyondCards = [];
		beyondCursor = null;
		beyondStarted = false;
		beyondError = false;
	});

	async function loadMore() {
		if (cursor) {
			if (loadingMore) return;
			loadingMore = true;
			moreError = false;
			try {
				const params = filtersToParams(data.filters);
				params.set('cursor', cursor);
				const res = await fetch(`/api/feed?${params}`);
				if (!res.ok) throw new Error(String(res.status));
				const page = (await res.json()) as FeedPage;
				extra = [...extra, ...page.cards];
				cursor = page.next_cursor;
			} catch {
				moreError = true;
			} finally {
				loadingMore = false;
			}
			return;
		}

		// Filtered feed ended: seamlessly continue into the latest global feed.
		if (activeCount > 0 && (!beyondStarted || beyondCursor)) {
			await loadBeyond();
		}
	}

	async function loadBeyond() {
		if (loadingBeyond) return;
		loadingBeyond = true;
		beyondError = false;
		try {
			const query = beyondCursor ? `?cursor=${encodeURIComponent(beyondCursor)}` : '';
			const res = await fetch(`/api/feed${query}`);
			if (!res.ok) throw new Error(String(res.status));
			const page = (await res.json()) as FeedPage;
			const existing = new Set(beyondCards.map((c) => c.id));
			const fresh = page.cards.filter((c) => !existing.has(c.id));
			beyondCards = [...beyondCards, ...fresh];
			beyondCursor = page.next_cursor;
			beyondStarted = true;
		} catch {
			beyondError = true;
		} finally {
			loadingBeyond = false;
		}
	}

	const CHECK_EVERY_MS = 5 * 60 * 1000;

	async function arrivalsAfter(after: string): Promise<number> {
		try {
			const res = await fetch(`/api/today?after=${encodeURIComponent(after)}`, {
				cache: 'no-store'
			});
			if (!res.ok) return 0;
			return ((await res.json()) as Today).after_count ?? 0;
		} catch {
			return 0;
		}
	}

	async function checkArrivals() {
		if (document.visibilityState !== 'visible' || !newestLoaded) return;
		arrived = await arrivalsAfter(newestLoaded);
	}

	async function showArrivals() {
		arrived = 0;
		await invalidateAll();
		if (lastVisit) sinceVisit = await arrivalsAfter(lastVisit);
		window.scrollTo({ top: 0, behavior: 'smooth' });
	}

	function applyFilters(next: Filters) {
		// The arrivals view is a one-off from the Today strip: never restore it on a later visit.
		localStorage.setItem(FILTERS_KEY, JSON.stringify({ ...next, arrived: undefined }));
		void goto(feedUrl(next));
	}

	onMount(() => {
		timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
		let lastY = window.scrollY;
		const track = () => {
			const y = window.scrollY;
			position = y / window.innerHeight;
			current = Math.round(position);
			if (y < 40) {
				minimalHeader = false;
			} else if (y > lastY + 12) {
				minimalHeader = true;
			} else if (y < lastY - 12) {
				minimalHeader = false;
			}
			lastY = y;
		};
		window.addEventListener('scroll', track, { passive: true });

		// Filters live on the device. Restore them when the URL has none.
		const url = new URL(location.href);
		const saved = localStorage.getItem(FILTERS_KEY);
		if (!url.search && saved) {
			try {
				const filters = JSON.parse(saved) as Filters;
				if (activeFilterCount(filters)) void goto(feedUrl(filters), { replace: true });
			} catch {
				localStorage.removeItem(FILTERS_KEY);
			}
		}

		lastVisit = localStorage.getItem(VISIT_KEY);
		if (lastVisit) void arrivalsAfter(lastVisit).then((n) => (sinceVisit = n));
		// The app often resumes from the background with an old page: check on return too.
		const timer = window.setInterval(() => void checkArrivals(), CHECK_EVERY_MS);
		const onShow = () => {
			if (document.visibilityState === 'visible') void checkArrivals();
		};
		document.addEventListener('visibilitychange', onShow);
		const rememberVisit = () => localStorage.setItem(VISIT_KEY, new Date().toISOString());
		const onHide = () => {
			if (document.visibilityState === 'hidden') rememberVisit();
		};
		document.addEventListener('visibilitychange', onHide);
		window.addEventListener('pagehide', rememberVisit);

		if (!localStorage.getItem(HINT_KEY)) {
			showHint = true;
			const hide = () => {
				showHint = false;
				localStorage.setItem(HINT_KEY, '1');
				window.removeEventListener('scroll', hide);
			};
			window.addEventListener('scroll', hide, { passive: true });
		}
		return () => {
			window.removeEventListener('scroll', track);
			document.removeEventListener('visibilitychange', onHide);
			document.removeEventListener('visibilitychange', onShow);
			window.clearInterval(timer);
			window.removeEventListener('pagehide', rememberVisit);
		};
	});

	// Load the next page a little before the reader reaches the end.
	$effect(() => {
		if (!sentinel) return;
		const observer = new IntersectionObserver(
			(entries) => {
				if (entries.some((e) => e.isIntersecting)) void loadMore();
			},
			{ rootMargin: '150% 0px' }
		);
		observer.observe(sentinel);
		return () => observer.disconnect();
	});

	function feedUrl(filters: Filters) {
		const query = filtersToParams(filters).toString();
		return resolve(query ? `/?${query}` : '/');
	}

	function clearFilters() {
		applyFilters({ countries: [], theme: '', date: '' });
	}

	function backToTop() {
		window.scrollTo({ top: 0, behavior: 'smooth' });
	}

	function refreshFeed(e: MouseEvent) {
		e.preventDefault();
		window.scrollTo({ top: 0, behavior: 'smooth' });
		extra = [];
		beyondCards = [];
		beyondCursor = null;
		beyondStarted = false;
		void invalidateAll();
	}
</script>

<svelte:head>
	<title>Sightline Feed</title>
	<meta
		name="description"
		content="Humanitarian reports, one at a time. Every card links to its source."
	/>
</svelte:head>

{#snippet todayStrip()}
	{#if today}
		<button
			type="button"
			class="today"
			onclick={() => applyFilters({ ...EMPTY_FILTERS, arrived: true })}
		>
			<span class="today-dot" aria-hidden="true"></span>
			<span class="today-text">
				{#if sinceVisit > 0}
					<strong>{sinceVisit} new since your last visit</strong>
					<span class="today-where">
						{today.count} today{today.countries.length
							? `, most from ${todayCountries(today)}`
							: ''}
					</span>
				{:else}
					<strong>{today.count} new {today.count === 1 ? 'report' : 'reports'} today</strong>
					{#if today.countries.length}<span class="today-where">
							Most from {todayCountries(today)}
						</span>{/if}
				{/if}
			</span>
			<svg class="today-go" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
				<path d="m9 6 6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" />
			</svg>
		</button>
	{/if}
{/snippet}

{#snippet arrivalsHead()}
	<div class="today arrivals-head">
		<span class="today-dot" aria-hidden="true"></span>
		<span class="today-text">
			<strong>Arrived in the last day</strong>
			<span class="today-where">Newest arrivals first</span>
		</span>
		<button type="button" class="arrivals-all" onclick={clearFilters}>Show all</button>
	</div>
{/snippet}

{#if arrived > 0 && noticeOn}
	<div class="arrivals" role="status">
		<button type="button" onclick={showArrivals}>
			<span class="today-dot" aria-hidden="true"></span>
			{arrived} new {arrived === 1 ? 'report' : 'reports'} arrived. Show
		</button>
	</div>
{/if}

<FeedHeader
	{updated}
	{activeCount}
	deep={headerDeep}
	minimal={minimalHeader}
	onFilters={() => (filtersOpen = true)}
	onHome={refreshFeed}
/>

<main class="feed" aria-label="Reports">
	<div class="backdrop" style={backdrop} aria-hidden="true"></div>
	{#if data.error}
		<div class="state" role="alert">
			<h2>The feed could not be loaded</h2>
			<p>Check your connection and try again.</p>
			<button type="button" class="button" onclick={() => location.reload()}>Try again</button>
		</div>
	{:else if cards.length === 0}
		<div class="state">
			<h2>No reports match these filters</h2>
			<p>Try widening the date range or clearing a filter to see the latest reports.</p>
			<button type="button" class="button" onclick={clearFilters}>Clear filters</button>
		</div>
	{:else}
		{#each cards as card, i (card.id)}
			<FeedCard
				{card}
				index={i}
				hint={i === 0 && showHint}
				isNew={arrivedSince(card, lastVisit)}
				lead={i === 0
					? today
						? todayStrip
						: data.filters.arrived
							? arrivalsHead
							: undefined
					: undefined}
			/>
		{/each}

		{#if showCaughtUp}
			<section
				class="caught-up"
				class:deep={caughtUpStyle.deep}
				style={caughtUpStyle.vars}
				aria-label="End of filtered reports"
			>
				<div class="caught-up-inner">
					<span class="check" aria-hidden="true">
						<svg viewBox="0 0 24 24" width="20" height="20">
							<path
								d="m5 12.5 4.5 4.5L19 7.5"
								fill="none"
								stroke="currentColor"
								stroke-width="2"
								stroke-linecap="round"
								stroke-linejoin="round"
							/>
						</svg>
					</span>
					<h2>You're up to date</h2>
					<p>
						You've read all reports matching your filters. Keep scrolling for the latest global
						reports.
					</p>
					<div class="caught-up-actions">
						<button type="button" class="button" onclick={clearFilters}>Clear filters</button>
					</div>
				</div>
				<p class="continue-cue" aria-hidden="true">
					<svg viewBox="0 0 24 24" width="16" height="16">
						<path
							d="m6 9 6 6 6-6"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
						/>
					</svg>
					Latest global reports below
				</p>
			</section>
		{/if}

		{#each uniqueBeyond as card, j (card.id)}
			<FeedCard {card} index={cards.length + j} />
		{/each}

		<div
			bind:this={sentinel}
			class="end"
			class:deep={endStyle.deep}
			style={endStyle.vars}
			aria-live="polite"
		>
			{#if loadingMore || loadingBeyond}
				<p class="end-note">Loading more reports…</p>
			{:else if moreError || beyondError}
				<p class="end-note">More reports could not be loaded.</p>
				<button type="button" class="button" onclick={() => void loadMore()}>Try again</button>
			{:else if !cursor && (!activeCount || (beyondStarted && !beyondCursor))}
				<h2>You're up to date</h2>
				<p class="end-note">No newer reports right now.</p>
				<button type="button" class="button" onclick={backToTop}>Back to top</button>
			{/if}
			<p class="end-links">
				<a href={resolve('/feedback')}>Send feedback</a>
				<a href={resolve('/terms')}>How this works</a>
			</p>
		</div>
	{/if}
</main>

<FilterSheet bind:open={filtersOpen} filters={data.filters} onApply={applyFilters} />

<style>
	/* Today strip: sits above the first card's kicker. */
	.today {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		width: 100%;
		min-height: var(--tap);
		margin: 0 0 var(--space-1);
		padding: 0.5rem 0.75rem;
		border: 1px solid color-mix(in srgb, var(--color-accent) 35%, transparent);
		border-radius: 12px;
		background: color-mix(in srgb, var(--color-accent) 9%, transparent);
		color: var(--color-text);
		font: inherit;
		font-size: 0.9375rem;
		line-height: 1.3;
		text-align: left;
		cursor: pointer;
	}
	.today:hover {
		background: color-mix(in srgb, var(--color-accent) 14%, transparent);
	}
	.arrivals-head,
	.arrivals-head:hover {
		background: color-mix(in srgb, var(--color-accent) 9%, transparent);
		cursor: default;
	}
	.arrivals-all {
		flex: none;
		min-height: var(--tap);
		margin: -0.5rem -0.5rem -0.5rem 0;
		padding: 0 0.5rem;
		border: 0;
		background: none;
		color: var(--color-accent);
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}
	.today-dot {
		flex: none;
		width: 8px;
		height: 8px;
		border-radius: 999px;
		background: var(--color-accent);
	}
	.today-text {
		flex: 1;
		min-width: 0;
		display: flex;
		flex-direction: column;
	}
	.today-where {
		overflow: hidden;
		color: var(--color-secondary);
		font-size: 0.875rem;
		white-space: nowrap;
		text-overflow: ellipsis;
	}
	/* In-app notice: new reports came in while the page was open or in the background. */
	.arrivals {
		position: fixed;
		z-index: 30;
		top: calc(env(safe-area-inset-top, 0px) + 4.5rem);
		left: 0;
		right: 0;
		display: flex;
		justify-content: center;
		pointer-events: none;
	}
	.arrivals button {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		min-height: var(--tap);
		padding: 0 1rem;
		border: none;
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font: inherit;
		font-size: 0.9375rem;
		font-weight: 600;
		box-shadow: 0 6px 20px rgb(0 0 0 / 0.18);
		cursor: pointer;
		pointer-events: auto;
		animation: arrive 240ms ease-out;
	}
	@keyframes arrive {
		from {
			transform: translateY(-8px);
			opacity: 0;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.arrivals button {
			animation: none;
		}
	}
	.today-go {
		flex: none;
		color: var(--color-secondary);
	}
	.feed {
		margin: 0;
	}
	/* One colour behind all cards, mixed by scroll position: no seams between cards. */
	.backdrop {
		position: fixed;
		inset: 0;
		z-index: -1;
		background: color-mix(in oklab, var(--from), var(--to) var(--t));
	}
	.state,
	.caught-up,
	.end {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: var(--space-3);
		padding: calc(var(--header-height) + var(--space-6)) var(--space-5) var(--space-6);
		text-align: center;
		color: var(--color-secondary);
	}
	.state {
		min-height: 100dvh;
	}
	.caught-up {
		position: relative;
		height: 100dvh;
		min-height: 32rem;
		scroll-snap-align: start;
		scroll-snap-stop: always;
		border-top: 1px solid var(--color-border);
		border-bottom: 1px solid var(--color-border);
	}
	.caught-up-inner {
		display: grid;
		justify-items: center;
		gap: var(--space-3);
		max-width: 24rem;
	}
	.check {
		display: grid;
		place-items: center;
		width: 40px;
		height: 40px;
		border-radius: 999px;
		border: 1px solid var(--color-border);
		color: var(--color-accent);
	}
	.caught-up-actions {
		margin-top: var(--space-2);
	}
	.continue-cue {
		position: absolute;
		bottom: max(var(--space-5), env(safe-area-inset-bottom));
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-muted);
	}
	h2 {
		margin: 0;
		font-family: var(--font-display);
		font-size: 1.75rem;
		font-weight: 600;
		line-height: 1.15;
		letter-spacing: -0.015em;
		color: var(--color-text);
	}
	.state p,
	.caught-up p,
	.end-note {
		margin: 0;
		max-width: 24rem;
		font-size: 0.9375rem;
		line-height: 1.5;
	}
	.end {
		min-height: 55dvh;
		scroll-snap-align: end;
	}
	.caught-up.deep,
	.end.deep {
		--color-bg: #0e1014;
		--color-surface: #171a21;
		--color-text: #f4f1ea;
		--color-secondary: #9a9da6;
		--color-muted: #767a84;
		--color-accent: #f2a11f;
		--color-border: #282c36;
	}
	.end-links {
		display: flex;
		gap: var(--space-4);
		margin: var(--space-3) 0 0;
		font-size: 0.8125rem;
		color: var(--color-muted);
	}
	.end-links a {
		color: inherit;
		text-underline-offset: 3px;
	}
	.button {
		min-height: var(--tap);
		padding: 0 var(--space-5);
		border: 1px solid var(--color-border);
		border-radius: 999px;
		background: var(--color-surface);
		color: var(--color-text);
		font-size: 0.9375rem;
		font-weight: 600;
		cursor: pointer;
		transition:
			border-color 0.15s ease,
			background-color 0.15s ease;
	}
	.button:hover {
		border-color: var(--color-text);
		background: var(--color-text);
		color: var(--color-bg);
	}
</style>
