<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import FeedCard from '#lib/components/FeedCard.svelte';
	import FeedHeader from '#lib/components/FeedHeader.svelte';
	import { savedIds } from '#lib/device.ts';
	import type { Card } from '#lib/feed.ts';

	let cards = $state<Card[]>([]);
	let phase = $state<'loading' | 'ready' | 'error'>('loading');

	async function load() {
		const ids = savedIds();
		if (!ids.length) {
			cards = [];
			phase = 'ready';
			return;
		}
		phase = 'loading';
		try {
			const res = await fetch(`/api/items?ids=${ids.join(',')}`);
			if (!res.ok) throw new Error(String(res.status));
			cards = ((await res.json()) as { cards: Card[] }).cards;
			phase = 'ready';
		} catch {
			phase = 'error';
		}
	}

	onMount(() => void load());
</script>

<svelte:head>
	<title>Saved reports · Sightline Feed</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<FeedHeader />

<main aria-label="Saved reports">
	{#if phase === 'loading'}
		<div class="state"><p>Loading your saved reports…</p></div>
	{:else if phase === 'error'}
		<div class="state" role="alert">
			<h1>Saved reports could not be loaded</h1>
			<p>Check your connection and try again.</p>
			<button type="button" class="button" onclick={load}>Try again</button>
		</div>
	{:else if cards.length === 0}
		<div class="state">
			<h1>Your reading list is empty</h1>
			<p>Tap Save on any report to keep it here. The list stays on this device only.</p>
			<a class="button" href={resolve('/')}>Browse the latest reports</a>
		</div>
	{:else}
		{#each cards as card (card.id)}
			<FeedCard {card} />
		{/each}
		<div class="more">
			<a class="button" href={resolve('/')}>Back to the latest reports</a>
		</div>
	{/if}
</main>

<style>
	.state {
		display: grid;
		place-content: center;
		justify-items: center;
		gap: var(--space-3);
		min-height: 100dvh;
		padding: var(--space-6);
		text-align: center;
	}
	.state h1 {
		margin: 0;
		font-family: var(--font-display);
		font-size: 1.5rem;
		letter-spacing: -0.02em;
	}
	.state p {
		max-width: 22rem;
		margin: 0;
		color: var(--color-secondary);
	}
	.more {
		display: grid;
		place-items: center;
		min-height: 40dvh;
		scroll-snap-align: end;
	}
	.button {
		display: inline-flex;
		align-items: center;
		min-height: 48px;
		padding: 0 var(--space-5);
		border: none;
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font: inherit;
		font-weight: 700;
		text-decoration: none;
		cursor: pointer;
	}
</style>
