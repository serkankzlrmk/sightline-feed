<script lang="ts">
	import { CAPSULE_LABELS, type Capsule } from '#lib/feed.ts';

	let { capsule }: { capsule: Capsule } = $props();
	const rows = $derived(CAPSULE_LABELS.filter(([key]) => capsule[key]));
</script>

<section class="capsule" aria-label="AI summary">
	<dl>
		{#each rows as [key, label] (key)}
			<div class="row">
				<dt>{label}</dt>
				<dd>{capsule[key]}</dd>
			</div>
		{/each}
	</dl>
	<p class="label">
		<span aria-hidden="true">✦</span> AI summary of the report. Check the source for details.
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
		font-size: 1rem;
		line-height: 1.4;
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.label {
		margin: 0;
		font-size: 0.75rem;
		color: var(--ink-2);
	}
</style>
