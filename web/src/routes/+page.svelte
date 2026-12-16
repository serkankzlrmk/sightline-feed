<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import FeedCard from '#lib/components/FeedCard.svelte';
	import FeedHeader from '#lib/components/FeedHeader.svelte';
	import FilterSheet from '#lib/components/FilterSheet.svelte';
	import {
		activeFilterCount,
		filtersToParams,
		depthStyle,
		updatedAt,
		type Card,
		type FeedPage,
		type Filters
	} from '#lib/feed.ts';
	import type { PageProps } from './$types';

	const FILTERS_KEY = 'feed:filters';
	const HINT_KEY = 'feed:hint-seen';

	let { data }: PageProps = $props();

	// Cards beyond the first server-rendered page are appended here.
	let extra: Card[] = $state([]);
	let cursor: string | null = $state(null);
	let loadingMore = $state(false);
	let moreError = $state(false);
	let showHint = $state(false);
	let filtersOpen = $state(false);
	let sentinel: HTMLElement | undefined = $state();
	// Server renders UTC; the browser switches to the reader's own time zone.
	let timeZone = $state('UTC');
	// Which card is on screen, so the header text stays readable on dark cards.
	let current = $state(0);

	const cards = $derived([...(data.page?.cards ?? []), ...extra]);
	const updated = $derived(updatedAt(data.page?.freshness.data_as_of ?? null, timeZone));
	const endStyle = $derived(depthStyle(cards.length));
	const activeCount = $derived(activeFilterCount(data.filters));

	// New filters → new first page from the server: reset the appended pages.
	$effect.pre(() => {
		extra = [];
		cursor = data.page?.next_cursor ?? null;
		moreError = false;
	});

	async function loadMore() {
		if (!cursor || loadingMore) return;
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
	}

	function applyFilters(next: Filters) {
		localStorage.setItem(FILTERS_KEY, JSON.stringify(next));
		void goto(feedUrl(next));
	}

	onMount(() => {
		timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
		const track = () => (current = Math.round(window.scrollY / window.innerHeight));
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

		if (!localStorage.getItem(HINT_KEY)) {
			showHint = true;
			const hide = () => {
				showHint = false;
				localStorage.setItem(HINT_KEY, '1');
				window.removeEventListener('scroll', hide);
			};
			window.addEventListener('scroll', hide, { passive: true });
		}
		return () => window.removeEventListener('scroll', track);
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
</script>

<svelte:head>
	<title>Sightline Feed</title>
	<meta
		name="description"
		content="Humanitarian reports, one at a time. Every card links to its source."
	/>
</svelte:head>

<FeedHeader
	{updated}
	{activeCount}
	deep={cards.length > 0 && depthStyle(Math.min(current, cards.length)).deep}
	onFilters={() => (filtersOpen = true)}
/>

<main class="feed" aria-label="Reports">
	{#if data.error}
		<div class="state" role="alert">
			<p>The feed could not be loaded.</p>
			<button type="button" class="button" onclick={() => location.reload()}>Try again</button>
		</div>
	{:else if cards.length === 0}
		<div class="state">
			<p>No reports match these filters.</p>
			<button type="button" class="button" onclick={clearFilters}>Clear filters</button>
		</div>
	{:else}
		{#each cards as card, i (card.id)}
			<FeedCard {card} index={i} hint={i === 0 && showHint} />
		{/each}

		<div
			bind:this={sentinel}
			class="end"
			class:deep={endStyle.deep}
			style={endStyle.vars}
			aria-live="polite"
		>
			{#if loadingMore}
				<p>Loading more reports…</p>
			{:else if moreError}
				<p>More reports could not be loaded.</p>
				<button type="button" class="button" onclick={() => void loadMore()}>Try again</button>
			{:else if !cursor}
				<p>You have reached the end.</p>
			{/if}
			<p class="end-links">
				<a href={resolve('/feedback')}>Send feedback</a> ·
				<a href={resolve('/terms')}>How this works</a>
			</p>
		</div>
	{/if}
</main>

<FilterSheet bind:open={filtersOpen} filters={data.filters} onApply={applyFilters} />

<style>
	.feed {
		margin: 0;
	}
	.state,
	.end {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: var(--space-3);
		padding: var(--space-6) var(--space-4);
		text-align: center;
		color: var(--color-secondary);
	}
	.state,
	.end-links {
		font-size: 0.875rem;
	}
	.end-links a {
		color: inherit;
	}
	.end {
		min-height: 60dvh;
		scroll-snap-align: end;
	}
	.end {
		background: var(--bg-top-light);
	}
	.end.deep {
		color: #b9c6d1;
	}
	@media (prefers-color-scheme: dark) {
		.end {
			background: var(--bg-top-dark);
			color: #b9c6d1;
		}
	}
	.state {
		min-height: 100dvh;
		justify-content: center;
	}
	.state p,
	.end p {
		margin: 0;
	}
	.button {
		min-height: var(--tap);
		padding: 0 var(--space-5);
		border: 1px solid var(--color-accent);
		border-radius: 12px;
		background: var(--color-accent-soft);
		color: var(--color-accent);
		font-weight: 700;
		cursor: pointer;
	}
</style>
