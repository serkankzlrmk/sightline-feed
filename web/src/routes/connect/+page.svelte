<script lang="ts">
	import { resolve } from '$app/paths';
	import { copyText } from '#lib/native.ts';
	import {
		SIGHTLINE_APP_URL,
		SIGHTLINE_CLAUDE_URL,
		SIGHTLINE_CONNECT_GUIDE,
		SIGHTLINE_MCP_URL,
		SIGHTLINE_URL
	} from '#lib/brand.ts';

	const otherTools = [
		{
			name: 'ChatGPT',
			steps:
				'Open Settings → Connectors → Advanced (developer mode) → Add custom connector, paste the Sightline address below, and sign in. Availability depends on your plan.'
		},
		{
			name: 'Claude Code',
			code: `claude mcp add --transport http sightline ${SIGHTLINE_MCP_URL}`
		},
		{
			name: 'Cursor',
			steps:
				'Open Settings → MCP → Add new server, paste the address below, and sign in when your browser opens.'
		},
		{
			name: 'VS Code (Copilot)',
			code: `{ "servers": { "sightline": { "type": "http", "url": "${SIGHTLINE_MCP_URL}" } } }`
		}
	];

	let copied = $state('');
	async function copy(text: string, label: string) {
		try {
			await copyText(text);
			copied = label;
			setTimeout(() => (copied = ''), 2000);
		} catch {
			copied = '';
		}
	}
</script>

<svelte:head>
	<title>Connect · Sightline Feed</title>
	<meta
		name="description"
		content="Search and ask questions across thousands of official humanitarian reports using Sightline Chat, Claude, or ChatGPT."
	/>
</svelte:head>

<main class="page">
	<a class="back" href={resolve('/')}><span aria-hidden="true">←</span> Back to the feed</a>

	<h1>Ask questions across thousands of reports</h1>
	<p class="lead">
		This feed shows one humanitarian report at a time. With
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a href={SIGHTLINE_URL} rel="noopener" target="_blank">Sightline</a>, you can search across
		thousands of official reports at once and get clear answers that link back to the original
		sources.
	</p>
	<p class="intro">
		You can use the full Sightline library for free or with your own account inside tools like
		<strong>Claude</strong> or <strong>ChatGPT</strong>, or try it directly in
		<strong>Sightline Chat</strong> with no setup.
	</p>

	<ul class="examples" aria-label="Example questions">
		<li>“What changed in Sudan's displacement figures this week?”</li>
		<li>“Which organizations are responding to cholera in Yemen?”</li>
		<li>“Summarize funding gaps for the Sahel, with original sources.”</li>
	</ul>

	<section class="block" aria-labelledby="chat-heading">
		<p class="eyebrow">Easiest way to start</p>
		<h2 id="chat-heading">Try Sightline Chat directly</h2>
		<p>
			No setup or external account needed. Open Sightline Chat in your browser to search reports,
			compare updates across countries, and jump straight to the source documents.
		</p>
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a class="action-row" href={SIGHTLINE_APP_URL} rel="noopener" target="_blank">
			<span>Open Sightline Chat</span>
			<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
				<path
					d="M4.5 10h11m-4.5-4.5L15.5 10 11 14.5"
					fill="none"
					stroke="currentColor"
					stroke-width="1.75"
					stroke-linecap="round"
					stroke-linejoin="round"
				/>
			</svg>
		</a>
	</section>

	<section class="block" aria-labelledby="claude-heading">
		<p class="eyebrow">Official integration</p>
		<h2 id="claude-heading">Use Sightline inside Claude</h2>
		<p>
			Sightline is officially listed in Claude's connector directory and works with both free and
			paid accounts. Once connected, you can ask Claude about humanitarian situations and it will
			pull directly from official reports.
		</p>
		<ol class="steps">
			<li>Open Claude's connector settings in a web browser.</li>
			<li>Search for <strong>Sightline</strong> and select <strong>Connect</strong>.</li>
			<li>Sign in once to allow read-only access to public reports.</li>
		</ol>
		<p class="note">
			<strong>On a phone?</strong> Connector settings are easiest to enable once from a desktop or mobile
			web browser — after that, Sightline works automatically in the Claude mobile app too.
		</p>
		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a class="action-row" href={SIGHTLINE_CLAUDE_URL} rel="noopener" target="_blank">
			<span>Open Claude Connectors</span>
			<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
				<path
					d="M4.5 10h11m-4.5-4.5L15.5 10 11 14.5"
					fill="none"
					stroke="currentColor"
					stroke-width="1.75"
					stroke-linecap="round"
					stroke-linejoin="round"
				/>
			</svg>
		</a>
	</section>

	<section class="block" aria-labelledby="other-heading">
		<p class="eyebrow">Other assistants &amp; tools</p>
		<h2 id="other-heading">Connect with ChatGPT or developer tools</h2>
		<p>
			If your assistant asks for a connector address, copy the link below. Access is strictly
			read-only: your tool can search and read reports, never change anything.
		</p>

		<div class="copy">
			<code>{SIGHTLINE_MCP_URL}</code>
			<button type="button" onclick={() => copy(SIGHTLINE_MCP_URL, 'address')}>
				{copied === 'address' ? 'Copied' : 'Copy'}
			</button>
		</div>

		{#each otherTools as tool (tool.name)}
			<details>
				<summary>{tool.name}</summary>
				{#if tool.steps}<p>{tool.steps}</p>{/if}
				{#if tool.code}
					<div class="copy">
						<code>{tool.code}</code>
						<button type="button" onclick={() => copy(tool.code ?? '', tool.name)}>
							{copied === tool.name ? 'Copied' : 'Copy'}
						</button>
					</div>
				{/if}
			</details>
		{/each}

		<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external link -->
		<a class="action-row" href={SIGHTLINE_CONNECT_GUIDE} rel="noopener" target="_blank">
			<span>Read the full step-by-step guide on Sightline</span>
			<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
				<path
					d="M4.5 10h11m-4.5-4.5L15.5 10 11 14.5"
					fill="none"
					stroke="currentColor"
					stroke-width="1.75"
					stroke-linecap="round"
					stroke-linejoin="round"
				/>
			</svg>
		</a>
	</section>

	<section class="block" aria-labelledby="help-heading">
		<h2 id="help-heading">Need help or higher usage?</h2>
		<p>
			If you are unsure how to set this up, want to use Sightline with your team, or need help with
			a specific workflow, reach out to us anytime.
		</p>
		<p class="footer-links">
			<a href={resolve('/feedback')}>Send us a message</a>
			<a href={resolve('/terms')}>How Sightline Feed works</a>
		</p>
	</section>

	<p class="status" role="status">{copied ? 'Copied to clipboard' : ''}</p>
</main>

<style>
	.page {
		max-width: 38rem;
		margin: 0 auto;
		padding: calc(var(--space-5) + env(safe-area-inset-top)) var(--space-5) var(--space-6);
		color: var(--color-text);
	}
	.back {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		min-height: var(--tap);
		color: var(--color-secondary);
		font-size: 0.875rem;
		font-weight: 600;
		text-decoration: none;
	}
	.back:hover {
		color: var(--color-text);
	}
	h1 {
		margin: var(--space-3) 0 var(--space-3);
		font-family: var(--font-display);
		font-size: clamp(2rem, 8vw, 2.75rem);
		font-weight: 600;
		line-height: 1.1;
		letter-spacing: -0.02em;
	}
	.lead {
		margin: 0 0 var(--space-3);
		font-size: 1.0625rem;
		line-height: 1.55;
		color: var(--color-text);
	}
	.intro {
		margin: 0;
		font-size: 0.96875rem;
		line-height: 1.55;
		color: var(--color-secondary);
	}
	.examples {
		display: grid;
		gap: var(--space-2);
		margin: var(--space-5) 0 0;
		padding: 0 0 0 var(--space-4);
		border-left: 2px solid var(--color-ember);
		list-style: none;
		font-family: var(--font-display);
		font-size: 1.0625rem;
		line-height: 1.45;
		color: var(--color-text);
	}
	.block {
		margin-top: var(--space-6);
		padding-top: var(--space-5);
		border-top: 1px solid var(--color-border);
	}
	.eyebrow {
		margin: 0 0 var(--space-1);
		font-size: 0.8125rem;
		font-weight: 600;
		color: var(--color-accent);
	}
	h2 {
		margin: 0 0 var(--space-2);
		font-family: var(--font-display);
		font-size: 1.45rem;
		font-weight: 600;
		line-height: 1.2;
		letter-spacing: -0.015em;
	}
	.block p {
		margin: 0 0 var(--space-3);
		font-size: 0.96875rem;
		line-height: 1.55;
		color: var(--color-secondary);
	}
	.steps {
		margin: 0 0 var(--space-3);
		padding-left: 1.25rem;
		display: grid;
		gap: var(--space-2);
		font-size: 0.9375rem;
		line-height: 1.5;
		color: var(--color-text);
	}
	.note {
		padding-left: var(--space-3);
		border-left: 2px solid var(--color-border);
		font-size: 0.875rem;
	}
	.action-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		min-height: var(--tap);
		margin-top: var(--space-3);
		padding: 0.35rem 0;
		border-top: 1px solid var(--color-border);
		border-bottom: 1px solid var(--color-border);
		color: var(--color-text);
		font-size: 0.9375rem;
		font-weight: 600;
		text-decoration: none;
	}
	.action-row svg {
		color: var(--color-secondary);
		flex-shrink: 0;
		transition:
			transform 0.15s ease,
			color 0.15s ease;
	}
	.action-row:hover svg {
		color: var(--color-text);
		transform: translateX(3px);
	}
	.copy {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin-bottom: var(--space-3);
		padding: var(--space-2) 0;
		border-bottom: 1px solid var(--color-border);
	}
	.copy code {
		flex: 1;
		overflow-x: auto;
		white-space: nowrap;
		font-size: 0.84375rem;
		color: var(--color-text);
	}
	.copy button {
		min-height: var(--tap);
		padding: 0 var(--space-2);
		border: none;
		background: none;
		color: var(--color-accent);
		font-size: 0.875rem;
		font-weight: 600;
		cursor: pointer;
		text-underline-offset: 4px;
	}
	.copy button:hover {
		text-decoration: underline;
	}
	details {
		border-bottom: 1px solid var(--color-border);
	}
	summary {
		display: flex;
		align-items: center;
		min-height: 48px;
		font-size: 0.9375rem;
		font-weight: 600;
		color: var(--color-text);
		cursor: pointer;
	}
	details p,
	details .copy {
		margin: 0 0 var(--space-3);
	}
	.footer-links {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-4);
		margin-top: var(--space-3);
	}
	.footer-links a {
		color: var(--color-text);
		font-weight: 600;
		text-underline-offset: 3px;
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
