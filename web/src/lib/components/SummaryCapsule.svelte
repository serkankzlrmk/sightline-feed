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
		container-type: inline-size;
	}
	dl {
		display: grid;
		gap: 0.875rem;
		margin: 0;
	}
	.row {
		display: grid;
		grid-template-columns: minmax(4.75rem, 6.25rem) 1fr;
		gap: var(--space-3);
		align-items: baseline;
	}
	dt {
		position: relative;
		padding-left: 0.75rem;
		font-size: 0.875rem;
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
		font-size: 1.0625rem;
		line-height: 1.45;
		color: var(--color-text);
		display: -webkit-box;
		-webkit-line-clamp: 4;
		line-clamp: 4;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.compact dd {
		-webkit-line-clamp: 2;
		line-clamp: 2;
		font-size: 1rem;
	}
	.compact,
	.compact dl {
		gap: var(--space-2);
	}
	/* Too narrow for a label column (small phones, beside the action rail): label above. */
	@container (max-width: 18.75rem) {
		.row {
			grid-template-columns: 1fr;
			gap: 2px;
		}
	}
</style>
