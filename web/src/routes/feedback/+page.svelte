<script lang="ts">
	import { resolve } from '$app/paths';
	import { deviceId } from '#lib/device.ts';

	const kinds = [
		{ value: 'language', label: 'A language I need' },
		{ value: 'feature', label: 'An idea' },
		{ value: 'bug', label: 'Something broken' },
		{ value: 'other', label: 'Something else' }
	];

	let kind = $state('feature');
	let message = $state('');
	let phase = $state<'idle' | 'sending' | 'sent' | 'slow' | 'error'>('idle');

	async function send(event: SubmitEvent) {
		event.preventDefault();
		if (!message.trim() || phase === 'sending') return;
		phase = 'sending';
		try {
			const res = await fetch('/api/feedback', {
				method: 'POST',
				headers: { 'content-type': 'application/json', 'x-device-id': deviceId() },
				body: JSON.stringify({ kind, message })
			});
			phase = res.ok ? 'sent' : res.status === 429 ? 'slow' : 'error';
			if (res.ok) message = '';
		} catch {
			phase = 'error';
		}
	}
</script>

<svelte:head>
	<title>Send feedback · Sightline Feed</title>
	<meta name="description" content="Tell us what to fix or add. Anonymous, no sign-in." />
</svelte:head>

<main class="page">
	<a class="back" href={resolve('/')}><span aria-hidden="true">←</span> Back to the feed</a>

	<h1>Send feedback</h1>
	<p class="lead">
		A missing language, an idea, something broken. It goes to the team as plain text: no name, no
		address, no sign-in. Please don't include personal details.
	</p>

	{#if phase === 'sent'}
		<p class="done" role="status">Thanks, we got it.</p>
		<button type="button" class="link" onclick={() => (phase = 'idle')}>Send more</button>
	{:else}
		<form onsubmit={send}>
			<fieldset>
				<legend>What is it about?</legend>
				<div class="kinds">
					{#each kinds as k (k.value)}
						<label class="pill">
							<input type="radio" name="kind" value={k.value} bind:group={kind} />
							<span>{k.label}</span>
						</label>
					{/each}
				</div>
			</fieldset>

			<label for="message">Your message</label>
			<textarea
				id="message"
				bind:value={message}
				maxlength="2000"
				rows="6"
				required
				placeholder="e.g. Please add reports in Arabic"></textarea>
			<p class="count">{message.length} / 2000</p>

			<button type="submit" class="send" disabled={!message.trim() || phase === 'sending'}>
				{phase === 'sending' ? 'Sending…' : 'Send'}
			</button>
			<p class="status" role="status">
				{phase === 'slow'
					? 'Too many messages from here. Try again later.'
					: phase === 'error'
						? "Couldn't send. Try again later."
						: ''}
			</p>
		</form>
	{/if}

	<p class="more"><a href={resolve('/terms')}>How the feed works and terms of use</a></p>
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
	.lead {
		font-size: 1.0625rem;
		color: var(--color-secondary);
	}
	form {
		display: grid;
		gap: var(--space-3);
		margin-top: var(--space-5);
	}
	fieldset {
		margin: 0;
		padding: 0;
		border: none;
	}
	legend,
	label[for='message'] {
		margin-bottom: var(--space-2);
		font-weight: 700;
	}
	.kinds {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.pill {
		position: relative;
	}
	.pill input {
		position: absolute;
		opacity: 0;
	}
	.pill > span {
		display: inline-flex;
		align-items: center;
		min-height: var(--tap);
		padding: 0 var(--space-4);
		border-radius: 999px;
		border: 1px solid var(--color-border);
		background: var(--color-surface);
		cursor: pointer;
	}
	.pill input:checked + span {
		border-color: var(--color-text);
		background: var(--color-text);
		color: var(--color-bg);
		font-weight: 700;
	}
	.pill input:focus-visible + span {
		outline: 2px solid var(--color-accent, currentColor);
		outline-offset: 2px;
	}
	textarea {
		width: 100%;
		padding: var(--space-3);
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		background: var(--color-surface);
		color: var(--color-text);
		font: inherit;
		font-size: 1rem;
	}
	.count {
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-secondary);
		text-align: right;
	}
	.send {
		min-height: var(--tap);
		border: none;
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-weight: 700;
		font-size: 1rem;
		cursor: pointer;
	}
	.send:disabled {
		opacity: 0.5;
		cursor: default;
	}
	.done {
		margin-top: var(--space-5);
		font-size: 1.125rem;
		font-weight: 700;
	}
	.link {
		padding: 0;
		border: none;
		background: none;
		color: inherit;
		text-decoration: underline;
		cursor: pointer;
	}
	.status:empty {
		display: none;
	}
	.more {
		margin-top: var(--space-6);
	}
</style>
