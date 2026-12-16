<script lang="ts">
	import type { Capsule } from '#lib/feed.ts';

	let { capsule, compact = false }: { capsule: Capsule; compact?: boolean } = $props();
</script>

<section class="capsule" class:compact aria-label="Key facts, AI summary">
	<dl>
		{#each capsule.lines as line (line.label)}
			<div class="row">
				<dt>{line.label}</dt>
				<dd>{line.text}</dd>
			</div>
		{/each}
	</dl>
</section>

<style>
	.capsule {
		display: grid;
		gap: var(--space-3);
	}
	dl {
		display: grid;
		gap: 0.625rem;
		margin: 0;
	}
	.row {
		display: grid;
		grid-template-columns: minmax(4.5rem, 6rem) 1fr;
		gap: var(--space-3);
		align-items: baseline;
	}
	dt {
		position: relative;
		padding-left: 0.75rem;
		font-size: 0.8125rem;
		font-weight: 500;
		line-height: 1.45;
		color: var(--color-secondary);
	}
	dt::before {
		content: '';
		position: absolute;
		left: 0;
		top: 0.52em;
		width: 4px;
		height: 4px;
		border-radius: 999px;
		background: var(--color-muted);
	}
	dd {
		margin: 0;
		font-size: 0.9375rem;
		line-height: 1.4;
		color: var(--color-text);
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.compact dd {
		-webkit-line-clamp: 2;
		line-clamp: 2;
		font-size: 0.9375rem;
	}
	.compact,
	.compact dl {
		gap: var(--space-2);
	}
	@media (max-width: 340px) {
		.row {
			grid-template-columns: 1fr;
			gap: 2px;
		}
	}
</style>
