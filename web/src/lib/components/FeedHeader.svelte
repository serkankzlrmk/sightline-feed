<script lang="ts">
	import { resolve } from '$app/paths';

	let {
		updated,
		activeCount,
		onFilters
	}: { updated: string | null; activeCount: number; onFilters: (e: MouseEvent) => void } = $props();
</script>

<header class="header">
	<div class="bar">
		<a href={resolve('/')} class="brand" aria-label="Sightline Feed, home">
			<img src="/brand/logo.webp" alt="Sightline Feed" width="36" height="36" />
		</a>
		<div class="right">
			<p class="updated">{updated ?? 'Update time unavailable'}</p>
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
		</div>
	</div>
</header>

<style>
	.header {
		position: sticky;
		top: 0;
		z-index: 10;
		height: var(--header-height);
		background: color-mix(in srgb, var(--color-bg) 92%, transparent);
		backdrop-filter: blur(8px);
		border-bottom: 1px solid var(--color-border);
		padding-top: env(safe-area-inset-top);
	}
	.bar {
		max-width: var(--feed-width);
		height: 100%;
		margin: 0 auto;
		padding: 0 var(--space-4);
		display: flex;
		align-items: center;
		justify-content: space-between;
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
	.right {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.updated {
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	.filters {
		position: relative;
		display: grid;
		place-items: center;
		width: var(--tap);
		height: var(--tap);
		border: 1px solid var(--color-border);
		border-radius: 12px;
		background: var(--color-surface);
		cursor: pointer;
	}
	.badge {
		position: absolute;
		top: -6px;
		right: -6px;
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
