<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { SIGHTLINE_APP_URL } from '#lib/brand.ts';

	let {
		updated = null,
		activeCount = 0,
		deep = false,
		minimal = false,
		onFilters,
		onHome
	}: {
		updated?: string | null;
		activeCount?: number;
		/** Light ink and obsidian glass when scrolled onto deep cards. */
		deep?: boolean;
		/** While scrolling down, fade header text/links away so only the logo stays. */
		minimal?: boolean;
		onFilters?: (e: MouseEvent) => void;
		onHome?: (e: MouseEvent) => void;
	} = $props();
</script>

<header class="header" class:deep class:minimal>
	<div class="bar">
		<a href={resolve('/')} class="brand" onclick={onHome}>
			<img class="brand-mark" src="/brand/logo.webp" alt="" width="30" height="30" />
			<span class="brand-home">
				<span class="name">Sightline Feed</span>
				{#if onFilters}
					<span class="updated">
						{#if updated}{updated}{:else}Update time unavailable{/if}
					</span>
				{/if}
			</span>
		</a>

		<div class="right">
			{#if onFilters}
				<button
					type="button"
					class="filters"
					aria-haspopup="dialog"
					aria-label={activeCount ? `Filters, ${activeCount} active` : 'Filters'}
					onclick={onFilters}
				>
					<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
						<path
							d="M4 7h10M18 7h2M4 17h4M12 17h8"
							fill="none"
							stroke="currentColor"
							stroke-width="1.75"
							stroke-linecap="round"
						/>
						<circle cx="16" cy="7" r="2" fill="none" stroke="currentColor" stroke-width="1.75" />
						<circle cx="10" cy="17" r="2" fill="none" stroke="currentColor" stroke-width="1.75" />
					</svg>
					{#if activeCount}
						<span class="badge" aria-hidden="true">{activeCount}</span>
					{/if}
				</button>
			{/if}

			<a
				class="filters"
				class:current={page.url.pathname === '/saved'}
				href={resolve('/saved')}
				aria-label="Saved reports"
				aria-current={page.url.pathname === '/saved' ? 'page' : undefined}
			>
				<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
					<path
						d="M7 4.5h10a1 1 0 0 1 1 1v14l-6-3.8-6 3.8v-14a1 1 0 0 1 1-1Z"
						fill="none"
						stroke="currentColor"
						stroke-width="1.75"
						stroke-linejoin="round"
					/>
				</svg>
			</a>

			<a class="nav-link" href={resolve('/connect')}>Connect</a>
			<span class="nav-sep" aria-hidden="true"></span>
			<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
			<a class="nav-link" href={SIGHTLINE_APP_URL} rel="noopener" target="_blank">
				App<span class="visually-hidden"> (opens Sightline App in a new tab)</span>
			</a>
		</div>
	</div>
</header>

<style>
	.header {
		position: fixed;
		inset: 0 0 auto;
		z-index: 10;
		padding-top: env(safe-area-inset-top);
		color: var(--color-text);
		background: color-mix(in srgb, var(--color-bg) 88%, transparent);
		backdrop-filter: blur(12px);
		-webkit-backdrop-filter: blur(12px);
		border-bottom: 1px solid var(--color-border);
		transition:
			color 0.3s ease,
			background-color 0.3s ease,
			border-color 0.3s ease;
	}
	.header.deep {
		--color-bg: #0e1014;
		--color-surface: #171a21;
		--color-text: #f4f1ea;
		--color-secondary: #9a9da6;
		--color-muted: #767a84;
		--color-accent: #f2a11f;
		--color-border: #252932;
	}
	.header.minimal {
		background: transparent;
		backdrop-filter: none;
		-webkit-backdrop-filter: none;
		border-bottom-color: transparent;
		pointer-events: none;
	}
	.header.minimal .brand {
		pointer-events: auto;
	}
	.header.minimal .brand-home,
	.header.minimal .right {
		opacity: 0;
		transform: translateY(-4px);
		pointer-events: none;
	}
	.bar {
		height: var(--header-height);
		max-width: var(--feed-width);
		margin: 0 auto;
		padding: 0 var(--space-3);
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.brand {
		display: inline-flex;
		align-items: center;
		gap: 0.55rem;
		min-height: var(--tap);
		min-width: 0;
		color: inherit;
		text-decoration: none;
	}
	.brand-mark {
		display: block;
		width: 30px;
		height: 30px;
		object-fit: contain;
		flex-shrink: 0;
	}
	.brand-home {
		display: flex;
		flex-direction: column;
		justify-content: center;
		min-width: 0;
		gap: 1px;
		transition:
			opacity 0.22s ease,
			transform 0.22s ease;
	}
	.name {
		font-size: 0.9375rem;
		font-weight: 600;
		line-height: 1.15;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}
	.updated {
		font-size: 0.72rem;
		line-height: 1.2;
		color: var(--color-muted);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.right {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		margin-left: auto;
		flex-shrink: 0;
		transition:
			opacity 0.22s ease,
			transform 0.22s ease;
	}
	.filters {
		position: relative;
		display: grid;
		place-items: center;
		width: var(--tap);
		height: var(--tap);
		border: none;
		border-radius: 999px;
		background: transparent;
		color: var(--color-secondary);
		cursor: pointer;
		transition:
			color 0.15s ease,
			background-color 0.15s ease;
	}
	.filters:hover {
		color: var(--color-text);
		background: color-mix(in srgb, var(--color-text) 6%, transparent);
	}
	.filters.current {
		color: var(--color-ember);
	}
	.filters.current path {
		fill: currentColor;
	}
	.badge {
		position: absolute;
		top: 5px;
		right: 4px;
		min-width: 1.1rem;
		height: 1.1rem;
		padding: 0 0.25rem;
		border-radius: 999px;
		font-size: 0.6875rem;
		font-weight: 700;
		line-height: 1.1rem;
		text-align: center;
		color: #ffffff;
		background: var(--color-accent);
	}
	.nav-link {
		display: inline-flex;
		align-items: center;
		min-height: var(--tap);
		padding: 0 0.375rem;
		border: none;
		background: none;
		color: var(--color-text);
		font-size: 0.8125rem;
		font-weight: 600;
		white-space: nowrap;
		text-decoration: none;
		text-underline-offset: 4px;
		transition: color 0.15s ease;
	}
	.nav-link:hover {
		color: var(--color-accent);
		text-decoration: underline;
	}
	.nav-sep {
		width: 1px;
		height: 12px;
		background: var(--color-border);
	}
</style>
