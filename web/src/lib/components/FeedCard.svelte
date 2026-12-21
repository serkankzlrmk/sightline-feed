<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount, type Snippet } from 'svelte';
	import SummaryCapsule from '#lib/components/SummaryCapsule.svelte';
	import {
		deviceId,
		hasRated,
		isLiked,
		isSaved,
		openedAt,
		rememberLike,
		rememberOpen,
		rememberRating,
		rememberSaved
	} from '#lib/device.ts';
	import {
		compactCount,
		depthStyle,
		addedLabel,
		publishedLabel,
		publishedPhrase,
		splitCountries,
		type Capsule,
		type Card,
		type SummaryResult
	} from '#lib/feed.ts';
	import { copyText, hapticTap, shareLink } from '#lib/native.ts';

	let {
		card,
		index = 0,
		hint = false,
		isNew = false,
		lead
	}: {
		card: Card;
		index?: number;
		hint?: boolean;
		/** Arrived after the reader's last visit. */
		isNew?: boolean;
		/** Shown above the kicker (the Today strip on the first card). */
		lead?: Snippet;
	} = $props();

	let showAllCountries = $state(false);
	let liked = $state(false);
	let saved = $state(false);
	// Starts from the server count; local changes override it until the card changes.
	let likeCount = $derived(card.like_count);
	let busy = $state(false);
	let notice = $state('');
	// Stored key facts open right away; otherwise the reader can tap to generate them.
	let capsule = $derived<Capsule | null>(card.summary);
	let sourceStatus = $derived<'ok' | 'removed'>(card.source_status ?? 'ok');
	let openedSource = $state(false);
	let brokenState = $state<'idle' | 'sending' | 'sent'>('idle');
	let summaryState = $state<'idle' | 'loading' | 'failed' | 'quota' | 'busy'>('idle');
	let userFactsToggle = $state<boolean | null>(null);
	const showFacts = $derived(userFactsToggle ?? Boolean(capsule));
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
		openedSource = true;
		rememberOpen(card.id);
		fetch(`/api/opened/${card.id}`, {
			method: 'POST',
			headers: { 'x-device-id': deviceId() },
			keepalive: true
		}).catch(() => {});
	}

	async function reportBroken() {
		if (brokenState !== 'idle') return;
		brokenState = 'sending';
		try {
			const res = await fetch(`/api/broken/${card.id}`, {
				method: 'POST',
				headers: { 'x-device-id': deviceId() }
			});
			if (!res.ok) throw new Error(String(res.status));
			const body = (await res.json()) as { source_status?: 'ok' | 'removed' };
			brokenState = 'sent';
			if (body.source_status === 'removed') {
				sourceStatus = 'removed';
				say('Confirmed: source was removed by the publisher.');
			} else {
				say('Thanks — flagged for review.');
			}
		} catch {
			brokenState = 'idle';
			say('Could not send report. Try again.');
		}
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
		saved = isSaved(card.id);
		const onReturn = () => {
			if (document.visibilityState === 'visible') maybeAskFeedback();
		};
		document.addEventListener('visibilitychange', onReturn);
		return () => document.removeEventListener('visibilitychange', onReturn);
	});

	const split = $derived(splitCountries(card.countries, 1));
	const look = $derived(depthStyle(index));
	const when = $derived(publishedLabel(card.published_at));
	// A report published yesterday can reach us today: say both, so "New" never reads as stale.
	const added = $derived(addedLabel(card.added_at));
	const bylineParts = $derived(
		[
			card.publisher,
			when && added ? publishedPhrase(when) : when,
			added,
			card.language?.toUpperCase()
		].filter((v): v is string => Boolean(v))
	);
	const titleId = $derived(`card-${card.id}-title`);
	const size = $derived(card.title.length > 110 ? 'long' : card.title.length > 65 ? 'mid' : '');
	const sourceHref = $derived(resolve('/r/[id]', { id: String(card.id) }));

	async function toggleLike() {
		if (busy) return;
		busy = true;
		void hapticTap();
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

	function toggleSave() {
		saved = !saved;
		rememberSaved(card.id, saved);
		void hapticTap();
		say(saved ? 'Saved to your reading list' : 'Removed from your reading list');
	}

	async function share() {
		const url = new URL(resolve('/c/[id]', { id: String(card.id) }), location.origin).href;
		try {
			if (!(await shareLink(card.title, url))) {
				await copyText(url);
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
			userFactsToggle = false;
			return;
		}
		if (capsule) {
			userFactsToggle = true;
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
					userFactsToggle = true;
					summaryState = 'idle';
					maybeAskFeedback();
					return;
				}
				if (body.status !== 'generating') {
					if (body.source_status === 'removed') sourceStatus = 'removed';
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

	// Horizontal swipe between Summary (left tab) and Excerpt (right tab), without fighting vertical Reels scroll.
	const SWIPE_THRESHOLD = 44;
	let touchStartX = 0;
	let touchStartY = 0;
	let swipeAxis = $state<'none' | 'x' | 'y'>('none');
	let dragX = $state(0);

	function canSwipeTabs(): boolean {
		return Boolean(card.summary_available && card.quote && summaryState !== 'loading');
	}

	function onBodyTouchStart(e: TouchEvent) {
		if (!canSwipeTabs() || e.touches.length !== 1) return;
		touchStartX = e.touches[0].clientX;
		touchStartY = e.touches[0].clientY;
		swipeAxis = 'none';
		dragX = 0;
	}

	function onBodyTouchMove(e: TouchEvent) {
		if (!canSwipeTabs() || e.touches.length !== 1) return;
		const dx = e.touches[0].clientX - touchStartX;
		const dy = e.touches[0].clientY - touchStartY;
		if (swipeAxis === 'none') {
			if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;
			swipeAxis = Math.abs(dx) > Math.abs(dy) * 1.25 ? 'x' : 'y';
		}
		if (swipeAxis !== 'x') return;
		// Allow slight rubber-band feedback only in the direction of the other tab.
		const towardOther = showFacts ? dx < 0 : dx > 0;
		dragX = towardOther ? Math.max(-72, Math.min(72, dx * 0.45)) : dx * 0.12;
	}

	function onBodyTouchEnd(e: TouchEvent) {
		if (swipeAxis === 'x' && e.changedTouches.length) {
			const dx = e.changedTouches[0].clientX - touchStartX;
			if (showFacts && dx < -SWIPE_THRESHOLD) {
				userFactsToggle = false;
				void hapticTap();
			} else if (!showFacts && dx > SWIPE_THRESHOLD) {
				void hapticTap();
				void toggleFacts();
			}
		}
		swipeAxis = 'none';
		dragX = 0;
	}
</script>

<article class="story" class:deep={look.deep} style={look.vars} aria-labelledby={titleId}>
	<div class="stage">
		<div class="content" class:busy={showFacts && feedback !== 'hidden'}>
			{@render lead?.()}
			<p class="kicker">
				{#if isNew}<span class="new">New</span>{/if}
				<span class="countries">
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
				</span>
				{#if card.format_type}
					<span class="format">{card.format_type}</span>
				{/if}
			</p>

			<h2 id={titleId} class="title {size}">{card.title}</h2>

			{#if bylineParts.length}
				<p class="byline">
					{#each bylineParts as part, i (i)}
						<span class:publisher={i === 0 && part === card.publisher}>{part}</span>
					{/each}
				</p>
			{/if}

			{#if sourceStatus === 'removed'}
				<p class="source-removed" role="status">
					Original source was removed by the publisher.
					{#if capsule}Saved key facts remain available below.{/if}
				</p>
			{:else if openedSource && brokenState !== 'sent'}
				<p class="broken-prompt">
					Link didn't open?
					<button
						type="button"
						class="text-button"
						disabled={brokenState === 'sending'}
						onclick={reportBroken}
					>
						Report broken source
					</button>
				</p>
			{/if}

			<!-- Editorial underline tabs: fixed above the body so nothing shifts on switch. -->
			{#if card.summary_available}
				<div class="tabs" aria-live="polite">
					{#if summaryState === 'failed' || summaryState === 'busy'}
						<p class="quiet-note">
							{summaryState === 'busy'
								? 'Too many requests from here. Try again in a few minutes.'
								: sourceStatus === 'removed'
									? 'Summary unavailable — source was removed.'
									: 'Summary unavailable right now.'}
						</p>
						{#if sourceStatus !== 'removed'}
							<button type="button" class="text-button" onclick={summarize}>Try again</button>
							{#if brokenState !== 'sent'}
								<button
									type="button"
									class="text-button"
									disabled={brokenState === 'sending'}
									onclick={reportBroken}
								>
									Broken link?
								</button>
							{/if}
						{/if}
					{:else if summaryState === 'quota' && !capsule}
						<p class="quiet-note">
							Summaries are paused for this month. The original report is one tap away.
						</p>
					{:else}
						<button
							type="button"
							class="tab"
							class:active={showFacts}
							aria-pressed={showFacts}
							disabled={summaryState === 'loading'}
							onclick={() => {
								if (!showFacts) void toggleFacts();
							}}
						>
							{summaryState === 'loading' ? 'Preparing summary…' : 'Summary'}
						</button>
						{#if card.quote}
							<button
								type="button"
								class="tab"
								class:active={!showFacts}
								aria-pressed={!showFacts}
								disabled={summaryState === 'loading'}
								onclick={() => {
									if (showFacts) userFactsToggle = false;
								}}
							>
								Excerpt
							</button>
						{/if}
					{/if}
				</div>
			{/if}

			<div
				class="body-slot"
				class:dragging={swipeAxis === 'x'}
				role="tabpanel"
				tabindex="-1"
				style:transform={dragX ? `translateX(${dragX}px)` : undefined}
				ontouchstart={onBodyTouchStart}
				ontouchmove={onBodyTouchMove}
				ontouchend={onBodyTouchEnd}
				ontouchcancel={() => {
					swipeAxis = 'none';
					dragX = 0;
				}}
			>
				{#if showFacts && capsule}
					<div class="body-block">
						<SummaryCapsule {capsule} compact={['ask', 'wrong', 'sending'].includes(feedback)} />
						{#if feedback !== 'hidden'}
							<div class="feedback" aria-live="polite">
								{#if feedback === 'ask' || feedback === 'sending'}
									<div class="feedback-bar" {@attach reveal}>
										<p class="feedback-q">Accurate to the report?</p>
										<div class="choices">
											<button
												type="button"
												class="choice-yes"
												disabled={feedback === 'sending'}
												onclick={() => sendVerdict('correct')}
											>
												Yes
											</button>
											<span class="sep" aria-hidden="true"></span>
											<button
												type="button"
												class="choice-flag"
												disabled={feedback === 'sending'}
												onclick={() => (feedback = 'wrong')}
											>
												Report an error
											</button>
										</div>
									</div>
								{:else if feedback === 'wrong'}
									<div class="feedback-note" {@attach reveal}>
										<label for="note-{card.id}">What differs from the report? (optional)</label>
										<textarea
											id="note-{card.id}"
											bind:value={note}
											maxlength="280"
											rows="2"
											placeholder="e.g. a figure or date differs from the report"></textarea>
										<div class="choices">
											<button type="button" class="choice-yes" onclick={() => sendVerdict('wrong')}>
												Send
											</button>
											<span class="sep" aria-hidden="true"></span>
											<button type="button" class="choice-muted" onclick={() => (feedback = 'ask')}>
												Cancel
											</button>
										</div>
									</div>
								{:else if feedback === 'thanks'}
									<p class="feedback-done" {@attach reveal}>
										Thank you. Flagged summaries are paused and reviewed.
									</p>
								{:else}
									<p class="feedback-done" {@attach reveal}>Couldn't send that. Try again later.</p>
								{/if}
							</div>
						{/if}
					</div>
				{:else if card.quote}
					<blockquote class="quote" lang={card.language ?? undefined}>
						<p>{card.quote}</p>
					</blockquote>
				{/if}
			</div>
		</div>

		<div class="dock">
			<div class="rail">
				{#if card.source_url}
					{#if sourceStatus === 'removed'}
						<span class="rail-btn rail-muted" aria-label="Original source removed by publisher">
							<img class="rail-3d" src="/brand/icons/document.webp" alt="" width="34" height="34" />
							<span class="rail-label" aria-hidden="true">Removed</span>
						</span>
					{:else}
						<a
							class="rail-btn"
							href={sourceHref}
							data-sveltekit-reload
							rel="noopener"
							target="_blank"
							onclick={sourceOpened}
						>
							<img class="rail-3d" src="/brand/icons/document.webp" alt="" width="34" height="34" />
							<span class="rail-label" aria-hidden="true">Source</span>
							<span class="visually-hidden">Open original source (opens in a new tab)</span>
						</a>
					{/if}
				{/if}

				<button
					type="button"
					class="rail-btn"
					class:on={liked}
					aria-pressed={liked}
					onclick={toggleLike}
				>
					<svg viewBox="0 0 24 24" width="33" height="33" aria-hidden="true">
						<path
							d="M12 20.5s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.6-7.5 10.2-7.5 10.2Z"
							stroke="currentColor"
							stroke-width="1.7"
							stroke-linejoin="round"
						/>
					</svg>
					<span class="rail-label" aria-hidden="true">
						{likeCount ? compactCount(likeCount) : 'Like'}
					</span>
					<span class="visually-hidden">Like, {likeCount} likes</span>
				</button>

				<button
					type="button"
					class="rail-btn"
					class:on={saved}
					aria-pressed={saved}
					onclick={toggleSave}
				>
					<svg viewBox="0 0 24 24" width="31" height="31" aria-hidden="true">
						<path
							d="M7 4.5h10a1 1 0 0 1 1 1v14l-6-3.8-6 3.8v-14a1 1 0 0 1 1-1Z"
							stroke="currentColor"
							stroke-width="1.7"
							stroke-linejoin="round"
						/>
					</svg>
					<span class="rail-label" aria-hidden="true">{saved ? 'Saved' : 'Save'}</span>
					<span class="visually-hidden">Save to reading list</span>
				</button>

				<button type="button" class="rail-btn" onclick={share}>
					<img class="rail-3d" src="/brand/icons/send.webp" alt="" width="34" height="34" />
					<span class="rail-label" aria-hidden="true">Share</span>
					<span class="visually-hidden">Share</span>
				</button>
			</div>
		</div>

		<div class="disclaimer-slot">
			{#if showFacts && capsule}
				<p class="disclaimer">
					Picked by AI and can be wrong.
					<strong>Check them in the report before you use them.</strong>
					<a href={resolve('/terms')}>How this works</a>
				</p>
			{/if}
		</div>
	</div>

	<div class="cadence" aria-hidden="true">
		<span class="dot" class:active={index % 3 === 0}></span>
		<span class="dot" class:active={index % 3 === 1}></span>
		<span class="dot" class:active={index % 3 === 2}></span>
	</div>

	<p class="notice" role="status">{notice}</p>

	{#if hint}
		<p class="hint" aria-hidden="true">
			<svg viewBox="0 0 24 24" width="16" height="16">
				<path
					d="m6 15 6-6 6 6"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
				/>
			</svg>
			Swipe up for next
		</p>
	{/if}
</article>

<style>
	.story {
		position: relative;
		height: 100dvh;
		min-height: 34rem;
		scroll-snap-align: start;
		scroll-snap-stop: always;
		display: flex;
		flex-direction: column;
		padding: calc(var(--header-height) + env(safe-area-inset-top) + var(--space-3)) var(--space-5)
			max(var(--space-4), env(safe-area-inset-bottom));
		/* The page backdrop shows through; see .backdrop in the feed page. */
		color: var(--color-text);
		overflow: hidden;
		--rail-room: 18.5rem;
		/* The rail reaches this far into the text column; text stays clear of it. */
		--rail-gutter: 2.75rem;
	}
	.story.deep {
		--color-bg: #0e1014;
		--color-surface: #171a21;
		--color-text: #f4f1ea;
		--color-secondary: #9a9da6;
		--color-muted: #767a84;
		--color-accent: #f2a11f;
		--color-ember: #e06346;
		--color-border: #282c36;
	}
	.stage {
		position: relative;
		flex: 1;
		display: flex;
		flex-direction: column;
		width: 100%;
		max-width: 36rem;
		margin-inline: auto;
		min-height: 0;
	}
	.content {
		flex: 1;
		display: flex;
		flex-direction: column;
		/* Top-anchored so the kicker, headline, byline and tabs never shift when swapping text. */
		justify-content: flex-start;
		gap: 0.625rem;
		min-height: 0;
		padding-top: clamp(0.25rem, 1.8dvh, 1.25rem);
		padding-right: var(--space-2);
		overflow: hidden;
	}
	.content.busy {
		gap: var(--space-2);
	}
	.body-slot {
		flex: 1;
		min-height: 0;
		overflow-y: auto;
		scrollbar-width: none;
		padding-top: var(--space-1);
		/* Never under the action rail: a gutter on the right, and room below to scroll the last
		   lines up past it. */
		padding-right: var(--rail-gutter);
		padding-bottom: var(--rail-room);
		touch-action: pan-y;
		transition: transform 0.18s ease-out;
	}
	.body-slot.dragging {
		transition: none;
	}
	.kicker {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 0.25rem 0.75rem;
		margin: 0;
		font-size: 0.9375rem;
		line-height: 1.3;
	}
	.countries {
		font-weight: 700;
		color: var(--color-accent);
	}
	.new {
		align-self: center;
		padding: 1px 7px;
		border-radius: 999px;
		background: var(--color-accent);
		color: var(--color-bg);
		font-size: 0.75rem;
		font-weight: 700;
		line-height: 1.4;
	}
	.format {
		font-weight: 400;
		color: var(--color-secondary);
	}
	.more {
		min-width: var(--tap);
		min-height: var(--tap);
		margin: -0.75rem 0 -0.75rem 0.125rem;
		padding: 0 var(--space-2);
		border: none;
		background: none;
		color: var(--color-secondary);
		font: inherit;
		font-weight: 600;
		text-decoration: underline;
		text-underline-offset: 3px;
		cursor: pointer;
	}
	.title {
		margin: 0;
		font-family: var(--font-display);
		font-size: clamp(1.65rem, 6.8vw, 2.35rem);
		line-height: 1.12;
		font-weight: 750;
		letter-spacing: -0.028em;
		color: var(--color-text);
		overflow-wrap: break-word;
		text-wrap: balance;
	}
	.title.mid {
		font-size: clamp(1.5rem, 6vw, 2.05rem);
		line-height: 1.15;
	}
	.title.long {
		font-size: clamp(1.3rem, 5.1vw, 1.75rem);
		line-height: 1.2;
		letter-spacing: -0.02em;
	}
	.body-block {
		display: grid;
		gap: var(--space-3);
		margin-top: var(--space-1);
	}
	.quote {
		margin: var(--space-1) 0 0;
		padding-left: var(--space-4);
		border-left: 2px solid var(--color-ember);
		font-size: 1.03125rem;
		line-height: 1.55;
		color: color-mix(in srgb, var(--color-text) 90%, transparent);
	}
	.quote p {
		margin: 0;
		display: -webkit-box;
		-webkit-line-clamp: 12;
		line-clamp: 12;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.tabs {
		display: flex;
		align-items: center;
		gap: var(--space-5);
		border-bottom: 1px solid var(--color-border);
	}
	.tab {
		position: relative;
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		min-height: var(--tap);
		padding: 0 0 2px;
		border: none;
		background: none;
		color: var(--color-muted);
		font-size: 0.875rem;
		font-weight: 500;
		cursor: pointer;
		transition: color 0.15s ease;
	}
	.tab:hover:not(:disabled) {
		color: var(--color-text);
	}
	.tab.active {
		color: var(--color-text);
		font-weight: 600;
	}
	.tab.active::after {
		content: '';
		position: absolute;
		left: 0;
		right: 0;
		bottom: -1px;
		height: 2px;
		background: var(--color-accent);
	}
	.tab:disabled {
		cursor: progress;
		opacity: 0.7;
	}
	.rail-3d {
		display: block;
		width: 34px;
		height: 34px;
		object-fit: contain;
	}
	.byline {
		display: flex;
		flex-wrap: wrap;
		gap: 0.25rem 0.85rem;
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-muted);
	}
	/* Who published it matters as much as where: same accent as the country. */
	.byline .publisher {
		color: var(--color-accent);
		font-weight: 600;
	}
	.quiet-note {
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-muted);
	}
	.text-button {
		align-self: flex-start;
		min-height: var(--tap);
		padding: 0;
		border: none;
		background: none;
		color: var(--color-secondary);
		font-size: 0.875rem;
		text-decoration: underline;
		text-underline-offset: 3px;
		cursor: pointer;
	}
	.feedback {
		margin-top: var(--space-1);
		padding-top: var(--space-2);
		border-top: 1px solid var(--color-border);
	}
	.feedback-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
	}
	.feedback-q,
	.feedback-done {
		margin: 0;
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	.feedback-note {
		display: grid;
		gap: var(--space-2);
	}
	.feedback-note label {
		font-size: 0.8125rem;
		font-weight: 500;
		color: var(--color-secondary);
	}
	.feedback-note textarea {
		width: 100%;
		padding: var(--space-1) 0;
		border: none;
		border-bottom: 1.5px solid var(--color-border);
		border-radius: 0;
		background: transparent;
		color: var(--color-text);
		font: inherit;
		font-size: 0.9375rem;
		resize: none;
	}
	.feedback-note textarea:focus {
		outline: none;
		border-bottom-color: var(--color-accent);
	}
	.choices {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
	}
	.choices button {
		min-height: var(--tap);
		padding: 0 var(--space-1);
		border: none;
		background: none;
		font-size: 0.8125rem;
		font-weight: 600;
		white-space: nowrap;
		cursor: pointer;
		text-decoration: underline;
		text-decoration-color: transparent;
		text-underline-offset: 4px;
		transition:
			color 0.15s ease,
			text-decoration-color 0.15s ease;
	}
	.choices button:hover:not(:disabled) {
		text-decoration-color: currentColor;
	}
	.choice-yes {
		color: var(--color-text);
	}
	.choice-flag {
		color: var(--color-ember);
	}
	.choice-muted {
		color: var(--color-muted);
		font-weight: 500;
	}
	.sep {
		width: 1px;
		height: 12px;
		background: var(--color-border);
	}
	/* Reels-style: actions stacked on the right edge, above the disclaimer. */
	.dock {
		position: absolute;
		right: calc(-1 * var(--space-3));
		bottom: calc(1.75rem + var(--space-3));
		z-index: 1;
	}
	.rail {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: var(--space-2);
	}
	.rail-btn {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 3px;
		min-width: var(--tap);
		min-height: var(--tap);
		padding: 2px 6px;
		border: none;
		border-radius: 10px;
		background: transparent;
		color: var(--color-secondary);
		text-decoration: none;
		cursor: pointer;
		transition:
			color 0.15s ease,
			background-color 0.15s ease;
	}
	.rail-btn:hover {
		color: var(--color-text);
		background: color-mix(in srgb, var(--color-text) 6%, transparent);
	}
	.rail-btn path {
		fill: none;
	}
	.rail-btn.on {
		color: var(--color-ember);
	}
	.rail-btn.on path {
		fill: currentColor;
	}
	.rail-label {
		font-size: 0.8125rem;
		font-weight: 500;
		line-height: 1;
		font-variant-numeric: tabular-nums;
	}
	.disclaimer-slot {
		min-height: 1.75rem;
		margin-top: var(--space-2);
		display: flex;
		align-items: flex-end;
	}
	.disclaimer {
		margin: 0;
		font-size: 0.6875rem;
		line-height: 1.4;
		color: var(--color-muted);
	}
	.disclaimer strong {
		color: var(--color-secondary);
		font-weight: 600;
	}
	.disclaimer a {
		color: var(--color-secondary);
		text-underline-offset: 2px;
	}
	.cadence {
		position: absolute;
		right: 8px;
		top: 50%;
		transform: translateY(-50%);
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 5px;
		pointer-events: none;
	}
	.dot {
		width: 3px;
		height: 3px;
		border-radius: 999px;
		background: color-mix(in srgb, var(--color-text) 20%, transparent);
		transition: height 0.2s ease;
	}
	.dot.active {
		height: 16px;
		background: color-mix(in srgb, var(--color-text) 55%, transparent);
	}
	.notice {
		position: absolute;
		left: 50%;
		bottom: calc(var(--space-6) + 56px + env(safe-area-inset-bottom));
		margin: 0;
		transform: translateX(-50%);
		padding: var(--space-2) var(--space-4);
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-size: 0.875rem;
		font-weight: 500;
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
		margin: var(--space-2) 0 0;
		font-size: 0.75rem;
		color: var(--color-muted);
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
	.source-removed {
		margin: var(--space-3) 0 0;
		padding: var(--space-2) var(--space-3);
		border-left: 2.5px solid var(--color-ember);
		border-radius: 4px;
		background: color-mix(in srgb, var(--color-ember) 8%, transparent);
		font-size: 0.875rem;
		line-height: 1.4;
		color: var(--color-secondary);
	}
	.broken-prompt {
		margin: var(--space-2) 0 0;
		display: flex;
		align-items: center;
		gap: var(--space-2);
		font-size: 0.8125rem;
		color: var(--color-muted);
	}
	.rail-muted {
		opacity: 0.45;
		pointer-events: none;
	}
</style>
