<script lang="ts">
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
</script>

<svelte:head>
	<title>Sightline Feed</title>
</svelte:head>

<main>
	<h1>Sightline Feed</h1>
	<p class="muted">Skeleton. The feed comes next.</p>

	{#if !data.health}
		<p class="status bad">Backend not reachable.</p>
	{:else if data.health.source.ok}
		<p class="status good">
			Backend ok. {data.health.source.reports.toLocaleString('en')} reports, newest
			{data.health.source.newest_report}.
		</p>
	{:else}
		<p class="status bad">Backend up, source data missing ({data.health.source.error}).</p>
	{/if}
</main>

<style>
	main {
		max-width: 40rem;
		margin: 0 auto;
		padding: var(--space-4);
	}
	.muted {
		color: var(--color-muted);
	}
	.status {
		padding: var(--space-2) var(--space-3);
		border-radius: var(--radius);
	}
	.good {
		background: var(--color-ok-bg);
	}
	.bad {
		background: var(--color-warn-bg);
	}
</style>
