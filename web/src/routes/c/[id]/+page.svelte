<script lang="ts">
	import { resolve } from '$app/paths';
	import FeedCard from '#lib/components/FeedCard.svelte';
	import FeedHeader from '#lib/components/FeedHeader.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const description = $derived(
		[data.card.publisher, data.card.countries.map((c) => c.name).join(', ')]
			.filter(Boolean)
			.join(' · ')
	);
</script>

<svelte:head>
	<title>{data.card.title} · Sightline Feed</title>
	<meta name="description" content={description} />
	<meta property="og:title" content={data.card.title} />
	<meta property="og:description" content={description} />
	<meta property="og:type" content="article" />
</svelte:head>

<FeedHeader />

<main aria-label="Shared report">
	<FeedCard card={data.card} />
	<div class="more">
		<a class="button" href={resolve('/')}>See the latest reports</a>
	</div>
</main>

<style>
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
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-weight: 700;
		text-decoration: none;
	}
</style>
