<script lang="ts">
	import { resolve } from '$app/paths';
	import { SIGHTLINE_URL } from '#lib/brand.ts';
</script>

<svelte:head>
	<title>How Sightline Feed works · terms of use</title>
	<meta
		name="description"
		content="Read the original reports. AI key facts are a pointer, not a source: check them before you use them."
	/>
</svelte:head>

<main class="page">
	<a class="back" href={resolve('/')}><span aria-hidden="true">←</span> Back to the feed</a>

	<h1>How this works</h1>
	<p class="lead">
		Sightline Feed shows the latest humanitarian reports from their publishers, so you can see what
		is new at a glance and go straight to the source.
	</p>

	<section class="rule">
		<h2>Read the reports. Don't rely on the AI key facts.</h2>
		<p>
			"Key facts" are picked from a report by an AI model, only when you ask for them. They can
			leave things out, mix figures up or lose context. They are a pointer to the report, not a
			replacement for it.
		</p>
		<ul>
			<li>
				<strong>Always check figures and claims in the original report before you use them.</strong>
			</li>
			<li>Do not quote or cite the key facts. Cite the report and its publisher.</li>
			<li>Do not base decisions about people's safety, aid or funding on key facts alone.</li>
		</ul>
	</section>

	<h2>What we do to keep them honest</h2>
	<ul>
		<li>Every number in the key facts must appear in the report, or they are not shown.</li>
		<li>If the report does not say something, the key facts leave it out instead of guessing.</li>
		<li>Some publishers do not allow summaries. Their reports get no key facts.</li>
		<li>
			Readers who opened the report can tell us whether the key facts match it. When enough of them
			say something is wrong, the key facts are taken down and checked.
		</li>
	</ul>

	<h2>Reports belong to their publishers</h2>
	<p>
		Titles, excerpts and links come from the publishers through ReliefWeb and
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a href={SIGHTLINE_URL} target="_blank" rel="noopener">Sightline</a>. We show short excerpts and
		always link to the original. Rights stay with each publisher.
	</p>

	<h2>Privacy</h2>
	<p>
		No account and no sign-in. Your browser keeps a random ID so likes and feedback are counted
		once; the server stores only a one-way hash of it. We count report opens and shares in total,
		and only note that a device opened a report so its feedback can be trusted. Your filters stay on
		your device.
	</p>

	<h2>Tell us</h2>
	<p>
		Missing a language, found a bug, have an idea? <a href={resolve('/feedback')}>Send feedback</a>.
		It is anonymous.
	</p>

	<h2>No warranty</h2>
	<p>
		The feed is provided as is. We do our best to keep it accurate and up to date, but reports can
		arrive late, change or be withdrawn by their publishers.
	</p>
</main>

<style>
	.page {
		max-width: 40rem;
		margin: 0 auto;
		padding: calc(var(--space-5) + env(safe-area-inset-top)) var(--space-5) var(--space-6);
		line-height: 1.55;
	}
	.back {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		min-height: var(--tap);
		font-weight: 600;
		text-decoration: none;
	}
	h1 {
		margin: var(--space-4) 0 var(--space-3);
		font-family: var(--font-display);
		font-size: clamp(2rem, 8vw, 2.75rem);
		font-weight: 600;
		line-height: 1.1;
		letter-spacing: -0.02em;
	}
	h2 {
		margin: var(--space-6) 0 var(--space-3);
		font-size: 1.125rem;
	}
	.lead {
		font-size: 1.125rem;
		color: var(--color-secondary);
	}
	.rule {
		margin-top: var(--space-5);
		padding: var(--space-1) var(--space-5) var(--space-4);
		border-radius: var(--radius);
		border: 1.5px solid var(--color-border);
		border-left: 3px solid var(--color-ember);
		background: var(--color-surface);
	}
	.rule h2 {
		margin-top: var(--space-4);
	}
	ul {
		display: grid;
		gap: var(--space-2);
		padding-left: 1.25rem;
	}
</style>
