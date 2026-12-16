<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import SummaryCapsule from '#lib/components/SummaryCapsule.svelte';
	import {
		deviceId,
		hasRated,
		isLiked,
		openedAt,
		rememberLike,
		rememberOpen,
		rememberRating
	} from '#lib/device.ts';
	import {
		compactCount,
		depthStyle,
		publishedLabel,
		splitCountries,
		type Capsule,
		type Card,
		type SummaryResult
	} from '#lib/feed.ts';

	let { card, index = 0, hint = false }: { card: Card; index?: number; hint?: boolean } = $props();

	let showAllCountries = $state(false);
	let liked = $state(false);
	// Starts from the server count; local changes override it until the card changes.
	let likeCount = $derived(card.like_count);
	let busy = $state(false);
	let notice = $state('');
	// Key facts show only when the reader asks. A stored capsule comes with the card,
	// so it opens at once; otherwise it is generated (once, for everyone) on the first tap.
	let capsule = $derived<Capsule | null>(card.summary);
	let summaryState = $state<'idle' | 'loading' | 'failed' | 'quota' | 'busy'>('idle');
	let showFacts = $state(false);
	// Feedback on key facts is asked only after the reader opened the report and spent
	// a while there (the server enforces the same rule; this just avoids asking early).
	const MIN_READ_MS = 20_000;
	let feedback = $state<'hidden' | 'ask' | 'wrong' | 'sending' | 'thanks' | 'error'>('hidden');
	let note = $state('');

	// Bring the question into view inside the card when it appears.
	function reveal(node: HTMLElement) {
		requestAnimationFrame(() => node.scrollIntoView({ block: 'nearest', behavior: 'smooth' }));
	}

	function maybeAskFeedback() {
		if (feedback !== 'hidden' || !capsule || !showFacts || hasRated(card.id)) return;
		const opened = openedAt(card.id);
		if (opened && Date.now() - opened >= MIN_READ_MS) feedback = 'ask';
	}

	function sourceOpened() {
		rememberOpen(card.id);
		fetch(`/api/opened/${card.id}`, {
			method: 'POST',
			headers: { 'x-device-id': deviceId() },
			keepalive: true
		}).catch(() => {});
	}

	async function sendVerdict(verdict: 'correct' | 'wrong') {
		feedback = 'sending';
		try {
			const res = await fetch(`/api/verdict/${card.id}`, {
				method: 'PUT',
				headers: { 'content-type': 'application/json', 'x-device-id': deviceId() },
				body: JSON.stringify({ verdict, note: note.trim() || undefined })
			});
			// 404: the key facts were already pulled for review, which is what the reader wanted.
			if (!res.ok && res.status !== 404) throw new Error(String(res.status));
			rememberRating(card.id);
			feedback = 'thanks';
		} catch {
			feedback = 'error';
		}
	}

	onMount(() => {
		liked = isLiked(card.id);
		const onReturn = () => {
			if (document.visibilityState === 'visible') maybeAskFeedback();
		};
		document.addEventListener('visibilitychange', onReturn);
		return () => document.removeEventListener('visibilitychange', onReturn);
	});

	const split = $derived(splitCountries(card.countries, 1));
	const look = $derived(depthStyle(index));
	const when = $derived(publishedLabel(card.published_at));
	const byline = $derived(
		[card.publisher, when, card.language?.toUpperCase()].filter(Boolean).join(' · ')
	);
	const titleId = $derived(`card-${card.id}-title`);
	const size = $derived(card.title.length > 110 ? 'long' : card.title.length > 60 ? 'mid' : '');
	const sourceHref = $derived(resolve('/r/[id]', { id: String(card.id) }));

	async function toggleLike() {
		if (busy) return;
		busy = true;
		const next = !liked;
		// Optimistic: show the change at once, undo it if the server says no.
		liked = next;
		likeCount = Math.max(0, likeCount + (next ? 1 : -1));
		try {
			const res = await fetch(`/api/like/${card.id}`, {
				method: next ? 'PUT' : 'DELETE',
				headers: { 'x-device-id': deviceId() }
			});
			if (!res.ok) throw new Error(String(res.status));
			const body = (await res.json()) as { liked: boolean; like_count: number };
			liked = body.liked;
			likeCount = body.like_count;
			rememberLike(card.id, body.liked);
		} catch (err) {
			liked = !next;
			likeCount = Math.max(0, likeCount + (next ? -1 : 1));
			say(
				err instanceof Error && err.message === '429'
					? 'Slow down a little, then try again.'
					: 'Like not saved. Try again.'
			);
		} finally {
			busy = false;
		}
	}

	async function share() {
		const url = new URL(resolve('/c/[id]', { id: String(card.id) }), location.origin).href;
		try {
			if (navigator.share) {
				await navigator.share({ title: card.title, url });
			} else {
				await navigator.clipboard.writeText(url);
				say('Link copied');
			}
			void fetch(`/api/share/${card.id}`, { method: 'POST' });
		} catch {
			// Closing the share sheet is not an error.
		}
	}

	const POLL_MS = 1500;
	const MAX_POLLS = 20;

	async function toggleFacts() {
		if (showFacts) {
			showFacts = false;
			return;
		}
		if (capsule) {
			showFacts = true;
			maybeAskFeedback();
			return;
		}
		await summarize();
	}

	async function summarize() {
		if (summaryState === 'loading') return;
		summaryState = 'loading';
		try {
			for (let i = 0; i < MAX_POLLS; i++) {
				const res = await fetch(`/api/summary/${card.id}`, {
					method: 'POST',
					headers: { 'x-device-id': deviceId() }
				});
				const body = (await res.json()) as SummaryResult;
				if (body.status === 'published' && body.capsule) {
					capsule = body.capsule;
					showFacts = true;
					summaryState = 'idle';
					maybeAskFeedback();
					return;
				}
				if (body.status !== 'generating') {
					summaryState =
						body.status === 'quota' ? 'quota' : body.status === 'busy' ? 'busy' : 'failed';
					return;
				}
				await new Promise((r) => setTimeout(r, POLL_MS)); // someone else is generating it
			}
			summaryState = 'failed';
		} catch {
			summaryState = 'failed';
		}
	}

	function say(text: string) {
		notice = text;
		setTimeout(() => (notice = ''), 2500);
	}
</script>

<article class="story" class:deep={look.deep} style={look.vars} aria-labelledby={titleId}>
	<div class="content" class:busy={showFacts && feedback !== 'hidden'}>
		<p class="kicker">
			{#each showAllCountries ? card.countries : split.visible as country, i (country.name)}
				{#if i > 0}<span aria-hidden="true">, </span>{/if}<span>{country.name}</span>
			{/each}
			{#if split.hidden.length}
				<button
					type="button"
					class="more"
					aria-expanded={showAllCountries}
					onclick={() => (showAllCountries = !showAllCountries)}
				>
					{showAllCountries ? 'less' : `+${split.hidden.length}`}
					<span class="visually-hidden">
						{showAllCountries
							? 'countries'
							: `more countries: ${split.hidden.map((c) => c.name).join(', ')}`}
					</span>
				</button>
			{/if}
			{#if card.format_type}
				<span class="format"><span aria-hidden="true">·</span> {card.format_type}</span>
			{/if}
		</p>

		<h2 id={titleId} class="title {size}">{card.title}</h2>

		{#if byline}
			<p class="byline">{byline}</p>
		{/if}

		{#if showFacts && capsule}
			<SummaryCapsule {capsule} compact={['ask', 'wrong', 'sending'].includes(feedback)} />
			{#if feedback !== 'hidden'}
				<div class="feedback" aria-live="polite">
					{#if feedback === 'ask' || feedback === 'sending'}
						<p>You read the report. Do the key facts match it?</p>
						<div class="choices" {@attach reveal}>
							<button
								type="button"
								disabled={feedback === 'sending'}
								onclick={() => sendVerdict('correct')}
							>
								Yes, they match
							</button>
							<button
								type="button"
								disabled={feedback === 'sending'}
								onclick={() => (feedback = 'wrong')}
							>
								Something's wrong
							</button>
						</div>
					{:else if feedback === 'wrong'}
						<label for="note-{card.id}">What's wrong? (optional)</label>
						<textarea
							id="note-{card.id}"
							bind:value={note}
							maxlength="280"
							rows="2"
							placeholder="e.g. the figure is from last year"></textarea>
						<div class="choices" {@attach reveal}>
							<button type="button" onclick={() => sendVerdict('wrong')}>Send</button>
							<button type="button" class="plain" onclick={() => (feedback = 'ask')}>Back</button>
						</div>
					{:else if feedback === 'thanks'}
						<p {@attach reveal}>Thanks. Key facts that readers flag are pulled and checked.</p>
					{:else}
						<p {@attach reveal}>Couldn't send that. Try again later.</p>
					{/if}
				</div>
			{/if}
		{:else if card.quote}
			<blockquote class="quote" lang={card.language ?? undefined}>
				<p>{card.quote}</p>
			</blockquote>
		{/if}

		<!-- While feedback is open it is the next step; the toggle comes back after. -->
		{#if card.summary_available && !(showFacts && ['ask', 'wrong', 'sending'].includes(feedback))}
			<div class="ask" aria-live="polite">
				{#if summaryState === 'failed' || summaryState === 'busy'}
					<p class="byline">
						{summaryState === 'busy'
							? 'Too many requests from here. Try again in a few minutes.'
							: 'Key facts unavailable right now.'}
					</p>
					<button type="button" class="text-button" onclick={summarize}>Try again</button>
				{:else if summaryState === 'quota' && !capsule}
					<p class="byline">AI key facts are paused for this month. The source is one tap away.</p>
				{:else}
					<button
						type="button"
						class="summarize"
						aria-expanded={showFacts}
						disabled={summaryState === 'loading'}
						onclick={toggleFacts}
					>
						<span aria-hidden="true">✦</span>
						{summaryState === 'loading'
							? 'Getting the key facts…'
							: showFacts
								? 'Show the report text'
								: 'Key facts (AI)'}
					</button>
				{/if}
			</div>
		{/if}
	</div>

	<div class="bar">
		{#if card.source_url}
			<a
				class="source"
				href={sourceHref}
				data-sveltekit-reload
				rel="noopener"
				target="_blank"
				onclick={sourceOpened}
			>
				Read source <span aria-hidden="true">↗</span>
				<span class="visually-hidden">(opens in a new tab)</span>
			</a>
		{:else}
			<p class="byline">Source unavailable</p>
		{/if}

		<div class="side">
			<button type="button" class="icon" class:on={liked} aria-pressed={liked} onclick={toggleLike}>
				<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
					<path
						d="M12 20.5s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.6-7.5 10.2-7.5 10.2Z"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linejoin="round"
					/>
				</svg>
				<span class="count" aria-hidden="true">{likeCount ? compactCount(likeCount) : ''}</span>
				<span class="visually-hidden">Like, {likeCount} likes</span>
			</button>
			<button type="button" class="icon" onclick={share}>
				<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
					<path
						d="M12 15V3.5M7.5 8 12 3.5 16.5 8M5 12.5v6A2 2 0 0 0 7 20.5h10a2 2 0 0 0 2-2v-6"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
					/>
				</svg>
				<span class="visually-hidden">Share</span>
			</button>
		</div>
	</div>

	<p class="notice" role="status">{notice}</p>

	{#if hint}
		<p class="hint" aria-hidden="true">
			<svg viewBox="0 0 24 24" width="18" height="18">
				<path
					d="m6 15 6-6 6 6"
					fill="none"
					stroke="currentColor"
					stroke-width="2"
					stroke-linecap="round"
				/>
			</svg>
			Swipe up for next
		</p>
	{/if}
</article>

<style>
	/* Colours come from depth (see depthStyle): light near the top, dark further down. */
	.story {
		--ink: #14202b;
		--ink-2: #46525e;
		--kicker: #0d5c7a;
		--heart: #c0283f;
		position: relative;
		height: 100dvh;
		min-height: 32rem;
		scroll-snap-align: start;
		scroll-snap-stop: always;
		display: flex;
		flex-direction: column;
		padding: calc(var(--header-height) + env(safe-area-inset-top) + var(--space-4)) var(--space-5)
			max(var(--space-5), env(safe-area-inset-bottom));
		background: linear-gradient(to bottom, var(--bg-top-light), var(--bg-bottom-light));
		color: var(--ink);
		overflow: hidden;
	}
	.story.deep {
		--ink: #f2f6f9;
		--ink-2: #b9c6d1;
		--kicker: #8fd8f2;
		--heart: #ff8a9b;
	}
	@media (prefers-color-scheme: dark) {
		.story,
		.story.deep {
			--ink: #f2f6f9;
			--ink-2: #b9c6d1;
			--kicker: #8fd8f2;
			--heart: #ff8a9b;
			background: linear-gradient(to bottom, var(--bg-top-dark), var(--bg-bottom-dark));
		}
	}
	.content,
	.bar {
		width: 100%;
		max-width: 36rem;
		margin-inline: auto;
	}
	.content {
		flex: 1;
		display: flex;
		flex-direction: column;
		/* safe: if a long capsule does not fit, start at the top and scroll inside */
		justify-content: safe center;
		gap: var(--space-4);
		min-height: 0;
		overflow-y: auto;
		overscroll-behavior: contain;
		scrollbar-width: none;
	}
	.content.busy {
		gap: var(--space-3);
	}
	.kicker {
		margin: 0;
		font-size: 0.8125rem;
		font-weight: 700;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: var(--kicker);
	}
	.format {
		font-weight: 600;
		opacity: 0.85;
	}
	.more {
		min-width: var(--tap);
		min-height: var(--tap);
		margin: -0.75rem 0;
		padding: 0 var(--space-2);
		border: none;
		background: none;
		color: inherit;
		font: inherit;
		letter-spacing: inherit;
		text-transform: inherit;
		text-decoration: underline;
		text-underline-offset: 3px;
		cursor: pointer;
	}
	.title {
		margin: 0;
		font-size: clamp(2rem, 9vw, 3rem);
		line-height: 1.08;
		font-weight: 800;
		letter-spacing: -0.025em;
		overflow-wrap: break-word;
		text-wrap: balance;
	}
	.title.mid {
		font-size: clamp(1.75rem, 7.5vw, 2.6rem);
	}
	.title.long {
		font-size: clamp(1.45rem, 6vw, 2.1rem);
		line-height: 1.15;
	}
	.byline {
		margin: 0;
		font-size: 0.9375rem;
		color: var(--ink-2);
	}
	.quote {
		margin: 0;
		padding-left: var(--space-4);
		border-left: 3px solid var(--kicker);
		font-size: 1.0625rem;
		line-height: 1.5;
	}
	.quote p {
		margin: 0;
		display: -webkit-box;
		-webkit-line-clamp: 7;
		line-clamp: 7;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.summarize {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		min-height: var(--tap);
		padding: 0 var(--space-4);
		border: 1.5px solid var(--kicker);
		border-radius: 999px;
		background: none;
		color: var(--ink);
		font-weight: 700;
		cursor: pointer;
	}
	.summarize:disabled {
		cursor: progress;
		opacity: 0.75;
	}
	.ask {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.text-button {
		align-self: flex-start;
		min-height: var(--tap);
		padding: 0;
		border: none;
		background: none;
		color: var(--ink-2);
		font-size: 0.875rem;
		text-decoration: underline;
		text-underline-offset: 3px;
		cursor: pointer;
	}
	.feedback {
		display: grid;
		gap: var(--space-2);
		padding: var(--space-2) var(--space-3) var(--space-3);
		border-radius: 12px;
		background: color-mix(in srgb, var(--ink) 7%, transparent);
	}
	.feedback p,
	.feedback label {
		margin: 0;
		font-size: 0.875rem;
		font-weight: 700;
	}
	.feedback textarea {
		width: 100%;
		padding: var(--space-2);
		border: 1px solid color-mix(in srgb, var(--ink) 30%, transparent);
		border-radius: 8px;
		background: transparent;
		color: var(--ink);
		font: inherit;
		font-size: 1rem;
		resize: none;
	}
	.choices {
		display: flex;
		flex-wrap: nowrap;
		gap: var(--space-2);
	}
	.choices button {
		min-height: 40px;
		padding: 0 var(--space-3);
		white-space: nowrap;
		border: 1.5px solid var(--ink);
		border-radius: 999px;
		background: none;
		color: var(--ink);
		font-size: 0.875rem;
		font-weight: 700;
		cursor: pointer;
	}
	.choices button.plain {
		border-color: transparent;
		text-decoration: underline;
	}
	.bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		padding-top: var(--space-4);
	}
	.source {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		min-height: 48px;
		padding: 0 var(--space-5);
		border-radius: 999px;
		background: var(--ink);
		color: var(--bg-top-light);
		font-weight: 700;
		text-decoration: none;
	}
	@media (prefers-color-scheme: dark) {
		.source {
			color: var(--bg-top-dark);
		}
	}
	.side {
		display: flex;
		gap: var(--space-1);
	}
	.icon {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: var(--space-1);
		min-width: 48px;
		min-height: 48px;
		padding: 0 var(--space-2);
		border: none;
		border-radius: 999px;
		background: color-mix(in srgb, var(--ink) 10%, transparent);
		color: var(--ink);
		cursor: pointer;
	}
	.icon path {
		fill: none;
	}
	.icon.on {
		color: var(--heart);
	}
	.icon.on path {
		fill: currentColor;
	}
	.count {
		font-size: 0.9375rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}
	.count:empty {
		display: none;
	}
	.notice {
		position: absolute;
		left: 50%;
		bottom: calc(var(--space-6) + 56px + env(safe-area-inset-bottom));
		margin: 0;
		transform: translateX(-50%);
		padding: var(--space-2) var(--space-4);
		border-radius: 999px;
		background: var(--ink);
		color: var(--bg-top-light);
		font-size: 0.875rem;
		white-space: nowrap;
	}
	.notice:empty {
		display: none;
	}
	.hint {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: var(--space-1);
		margin: var(--space-3) 0 0;
		font-size: 0.8125rem;
		color: var(--ink-2);
	}
	@media (prefers-reduced-motion: no-preference) {
		.hint svg {
			animation: nudge 1.6s ease-in-out infinite;
		}
		@keyframes nudge {
			50% {
				transform: translateY(-4px);
			}
		}
	}
</style>
