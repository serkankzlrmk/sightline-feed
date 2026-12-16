<script lang="ts">
	import { resolve } from '$app/paths';
	import { formatDate, splitCountries, type Card } from '#lib/feed.ts';

	let { card, hint = false }: { card: Card; hint?: boolean } = $props();

	let showAllCountries = $state(false);
	const split = $derived(splitCountries(card.countries));
	const date = $derived(formatDate(card.published_at));
	const meta = $derived(
		[card.publisher, date, card.language?.toUpperCase()].filter(Boolean).join(' · ')
	);
	const titleId = $derived(`card-${card.id}-title`);
</script>

<article class="card" aria-labelledby={titleId}>
	<div class="inner">
		<ul class="tags" aria-label="Countries and format">
			{#each showAllCountries ? card.countries : split.visible as country (country.name)}
				<li class="tag">{country.name}</li>
			{/each}
			{#if split.hidden.length}
				<li>
					<button
						type="button"
						class="tag more"
						aria-expanded={showAllCountries}
						onclick={() => (showAllCountries = !showAllCountries)}
					>
						{showAllCountries ? 'Show fewer' : `+${split.hidden.length}`}
						<span class="visually-hidden">
							{showAllCountries
								? 'countries'
								: `more countries: ${split.hidden.map((c) => c.name).join(', ')}`}
						</span>
					</button>
				</li>
			{/if}
			{#if card.format_type}
				<li class="tag format">{card.format_type}</li>
			{/if}
		</ul>

		<h2 id={titleId} class="title">{card.title}</h2>

		{#if meta}
			<p class="meta">{meta}</p>
		{/if}

		{#if card.quote}
			<blockquote class="quote" lang={card.language ?? undefined}>
				<p>{card.quote}</p>
			</blockquote>
		{/if}

		<div class="actions">
			{#if card.source_url}
				<a
					class="source"
					href={resolve('/r/[id]', { id: String(card.id) })}
					data-sveltekit-reload
					rel="noopener"
					target="_blank"
				>
					View original report <span aria-hidden="true">↗</span>
					<span class="visually-hidden">(opens in a new tab)</span>
				</a>
			{:else}
				<p class="meta">Source unavailable</p>
			{/if}
		</div>

		{#if hint}
			<p class="hint" aria-hidden="true">Swipe for next</p>
		{/if}
	</div>
</article>

<style>
	.card {
		scroll-snap-align: start;
		min-height: calc(100dvh - var(--header-height));
		display: flex;
		padding: var(--space-3) var(--space-4) var(--space-4);
	}
	.inner {
		flex: 1;
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
		padding: var(--space-5) var(--space-5) var(--space-5);
		padding-bottom: max(var(--space-5), env(safe-area-inset-bottom));
		background: var(--color-surface);
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
	}
	.tags {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.tag {
		display: inline-flex;
		align-items: center;
		min-height: 1.75rem;
		padding: 0 var(--space-2);
		border: 1px solid var(--color-border);
		border-radius: var(--radius-small);
		font-size: 0.75rem;
		font-weight: 600;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--color-secondary);
		background: none;
	}
	.more {
		min-height: var(--tap);
		min-width: var(--tap);
		justify-content: center;
		margin-block: -0.5rem;
		cursor: pointer;
		color: var(--color-accent);
		border-color: var(--color-accent);
		background: var(--color-accent-soft);
		border-radius: var(--radius-small);
	}
	.format {
		color: var(--color-warm);
		border-color: currentColor;
	}
	.title {
		margin: 0;
		font-size: clamp(1.75rem, 7vw, 2.75rem);
		line-height: 1.12;
		font-weight: 700;
		letter-spacing: -0.02em;
		overflow-wrap: anywhere;
	}
	.meta {
		margin: 0;
		font-size: 0.875rem;
		color: var(--color-secondary);
	}
	.quote {
		margin: 0;
		padding-left: var(--space-4);
		border-left: 3px solid var(--color-border);
		color: var(--color-text);
	}
	.quote p {
		margin: 0;
	}
	.actions {
		margin-top: auto;
		padding-top: var(--space-2);
	}
	.source {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		min-height: var(--tap);
		font-weight: 600;
		text-decoration: none;
	}
	.source:hover {
		text-decoration: underline;
	}
	.hint {
		margin: 0;
		text-align: center;
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	@media (min-width: 48rem) {
		.card {
			padding-inline: 0;
		}
		.inner {
			padding: var(--space-6);
		}
		.title {
			font-size: 2.5rem;
		}
	}
</style>
