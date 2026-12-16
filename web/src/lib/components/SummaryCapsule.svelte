<script lang="ts">
	import { resolve } from '$app/paths';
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
	<p class="label">
		<span aria-hidden="true">✦</span> Picked by AI and can be wrong.
		<strong>Check them in the report before you use them.</strong>
		<a href={resolve('/terms')}>How this works</a>
	</p>
</section>

<style>
	.capsule {
		display: grid;
		gap: var(--space-3);
	}
	dl {
		display: grid;
		gap: var(--space-3);
		margin: 0;
	}
	.row {
		display: grid;
		gap: 2px;
		padding-left: var(--space-3);
		border-left: 3px solid var(--kicker);
	}
	dt {
		font-size: 0.6875rem;
		font-weight: 800;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: var(--kicker);
	}
	dd {
		margin: 0;
		font-size: 1.0625rem;
		line-height: 1.4;
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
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
	.label {
		margin: 0;
		font-size: 0.75rem;
		line-height: 1.45;
		color: var(--ink-2);
	}
	.label strong {
		color: var(--ink);
		font-weight: 800;
	}
	.label a {
		color: inherit;
		text-underline-offset: 2px;
	}
</style>
