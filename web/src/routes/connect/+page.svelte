<script lang="ts">
	import { resolve } from '$app/paths';
	import { SIGHTLINE_CONNECT_GUIDE, SIGHTLINE_MCP_URL, SIGHTLINE_URL } from '#lib/brand.ts';

	const clients = [
		{
			name: 'Claude',
			steps: 'Settings → Connectors → Add custom connector → paste the address → sign in.'
		},
		{
			name: 'ChatGPT',
			steps:
				'Settings → Connectors → Advanced (developer mode) → Add custom connector → paste the address. Availability depends on your plan and workspace.'
		},
		{
			name: 'Claude Code',
			code: `claude mcp add --transport http sightline ${SIGHTLINE_MCP_URL}`
		},
		{
			name: 'Cursor',
			steps: 'Settings → MCP → Add new server → paste the address. A browser opens to sign in.'
		},
		{
			name: 'VS Code (Copilot agent mode)',
			code: `{ "servers": { "sightline": { "type": "http", "url": "${SIGHTLINE_MCP_URL}" } } }`
		}
	];

	let copied = $state('');
	async function copy(text: string, label: string) {
		try {
			await navigator.clipboard.writeText(text);
			copied = label;
			setTimeout(() => (copied = ''), 2000);
		} catch {
			copied = '';
		}
	}
</script>

<svelte:head>
	<title>Connect your AI · Sightline Feed</title>
	<meta
		name="description"
		content="Ask your own AI assistant about humanitarian reports, with citations, through Sightline."
	/>
</svelte:head>

<main class="page">
	<a class="back" href={resolve('/')}><span aria-hidden="true">←</span> Back to the feed</a>

	<h1>Ask your own AI about these reports</h1>
	<p class="lead">
		The feed shows one report at a time. To ask questions across thousands of them, connect
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a href={SIGHTLINE_URL} rel="noopener" target="_blank">Sightline</a> to the AI assistant you already
		use. Answers come with links to the original reports.
	</p>

	<ul class="examples" aria-label="Example questions">
		<li>“What changed in Sudan's displacement figures this week?”</li>
		<li>“Which organizations are responding to cholera in Yemen?”</li>
		<li>“Summarize funding gaps for the Sahel, with sources.”</li>
	</ul>

	<section aria-labelledby="address">
		<h2 id="address">1. Copy the address</h2>
		<div class="copy">
			<code>{SIGHTLINE_MCP_URL}</code>
			<button type="button" onclick={() => copy(SIGHTLINE_MCP_URL, 'address')}>
				{copied === 'address' ? 'Copied' : 'Copy'}
			</button>
		</div>
	</section>

	<section aria-labelledby="add">
		<h2 id="add">2. Add it to your assistant</h2>
		{#each clients as c (c.name)}
			<details>
				<summary>{c.name}</summary>
				{#if c.steps}<p>{c.steps}</p>{/if}
				{#if c.code}
					<div class="copy">
						<code>{c.code}</code>
						<button type="button" onclick={() => copy(c.code ?? '', c.name)}>
							{copied === c.name ? 'Copied' : 'Copy'}
						</button>
					</div>
				{/if}
			</details>
		{/each}
	</section>

	<section aria-labelledby="ask">
		<h2 id="ask">3. Sign in once and ask</h2>
		<p>
			The first time, your assistant opens a Sightline page to sign in and allow access. Access is
			read-only: it can search and read reports, never change anything.
		</p>
	</section>

	<p class="more">
		Other assistants, API keys and scripts:
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a href={SIGHTLINE_CONNECT_GUIDE} rel="noopener" target="_blank">full connection guide ↗</a>
	</p>
	<p class="more">
		<a href={resolve('/terms')}>How the feed works and terms of use</a> ·
		<a href={resolve('/feedback')}>Send feedback</a>
	</p>
	<p class="status" role="status">{copied ? 'Copied to clipboard' : ''}</p>
</main>

<style>
	.page {
		max-width: 40rem;
		margin: 0 auto;
		padding: calc(var(--space-5) + env(safe-area-inset-top)) var(--space-5) var(--space-6);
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
		font-size: clamp(1.9rem, 8vw, 2.6rem);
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
	.examples {
		display: grid;
		gap: var(--space-2);
		margin: var(--space-5) 0 0;
		padding: 0;
		list-style: none;
	}
	.examples li {
		padding: var(--space-3) var(--space-4);
		border-radius: var(--radius);
		background: var(--color-surface);
		border: 1px solid var(--color-border);
		font-style: italic;
	}
	.copy {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		padding: var(--space-2) var(--space-2) var(--space-2) var(--space-4);
		border: 1px solid var(--color-border);
		border-radius: var(--radius-small);
		background: var(--color-surface);
	}
	.copy code {
		flex: 1;
		overflow-x: auto;
		white-space: nowrap;
		font-size: 0.875rem;
	}
	.copy button {
		min-height: var(--tap);
		padding: 0 var(--space-4);
		border: none;
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-weight: 700;
		cursor: pointer;
	}
	details {
		border-bottom: 1px solid var(--color-border);
	}
	summary {
		display: flex;
		align-items: center;
		min-height: 52px;
		font-weight: 700;
		cursor: pointer;
	}
	details p,
	details .copy {
		margin: 0 0 var(--space-4);
	}
	.more {
		margin-top: var(--space-6);
		color: var(--color-secondary);
	}
	.status:empty {
		display: none;
	}
	.status {
		position: fixed;
		left: 50%;
		bottom: max(var(--space-5), env(safe-area-inset-bottom));
		transform: translateX(-50%);
		margin: 0;
		padding: var(--space-2) var(--space-4);
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-size: 0.875rem;
	}
</style>
