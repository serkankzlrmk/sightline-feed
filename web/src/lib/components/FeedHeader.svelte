<script lang="ts">
	import { resolve } from '$app/paths';
	import { SIGHTLINE_URL } from '#lib/brand.ts';

	let {
		updated = null,
		activeCount = 0,
		onFilters
	}: {
		updated?: string | null;
		activeCount?: number;
		onFilters?: (e: MouseEvent) => void;
	} = $props();
</script>

<header class="header">
	<div class="bar">
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a href={SIGHTLINE_URL} class="brand" rel="noopener" target="_blank">
			<img src="/brand/logo.webp" alt="" width="34" height="34" />
			<span class="visually-hidden">Sightline (opens in a new tab)</span>
		</a>
		{#if onFilters}
			<p class="updated">{updated ?? 'Update time unavailable'}</p>
		{/if}
		<div class="right">
			<a class="connect" href={resolve('/connect')}>Connect AI</a>
			{#if onFilters}
				<button
					type="button"
					class="filters"
					aria-haspopup="dialog"
					aria-label={activeCount ? `Filters, ${activeCount} active` : 'Filters'}
					onclick={onFilters}
				>
					<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
						<path
							d="M4 6h16M7 12h10M10 18h4"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
						/>
					</svg>
					{#if activeCount}
						<span class="badge" aria-hidden="true">{activeCount}</span>
					{/if}
				</button>
			{/if}
		</div>
	</div>
</header>

<style>
	.header {
		position: fixed;
		inset: 0 0 auto;
		z-index: 10;
		padding-top: env(safe-area-inset-top);
		background: linear-gradient(
			to bottom,
			color-mix(in srgb, var(--color-bg) 85%, transparent),
			transparent
		);
	}
	.bar {
		height: var(--header-height);
		max-width: 40rem;
		margin: 0 auto;
		padding: 0 var(--space-4);
		display: flex;
		align-items: center;
		gap: var(--space-3);
	}
	.brand {
		display: flex;
		align-items: center;
		min-height: var(--tap);
	}
	.brand img {
		display: block;
		border-radius: 8px;
	}
	.updated {
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	.right {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin-left: auto;
	}
	.connect {
		display: inline-flex;
		align-items: center;
		min-height: var(--tap);
		padding: 0 var(--space-3);
		border-radius: 999px;
		font-size: 0.875rem;
		font-weight: 700;
		text-decoration: none;
		color: var(--color-text);
		background: color-mix(in srgb, var(--color-text) 8%, transparent);
	}
	.filters {
		position: relative;
		display: grid;
		place-items: center;
		width: var(--tap);
		height: var(--tap);
		border: none;
		border-radius: 999px;
		background: color-mix(in srgb, var(--color-text) 8%, transparent);
		cursor: pointer;
	}
	.badge {
		position: absolute;
		top: -4px;
		right: -4px;
		min-width: 1.25rem;
		height: 1.25rem;
		padding: 0 0.3rem;
		border-radius: 999px;
		font-size: 0.75rem;
		font-weight: 700;
		line-height: 1.25rem;
		text-align: center;
		color: var(--color-surface);
		background: var(--color-accent);
	}
</style>
