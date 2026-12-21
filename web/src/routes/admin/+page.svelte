<script lang="ts">
	import { onMount } from 'svelte';
	import type { FilterOptions } from '#lib/feed.ts';

	type Flagged = {
		card_id: number;
		title: string;
		publisher: string | null;
		url: string;
		capsule: { lines: { label: string; text: string }[] } | null;
		correct: number;
		wrong: number;
		notes: string[];
		flagged_at: string;
	};
	type BrokenCard = {
		card_id: number;
		title: string;
		publisher: string | null;
		url: string;
		published_at: string | null;
		source_status: 'ok' | 'removed';
		source_checked_at: string | null;
		hidden: boolean;
		has_summary: boolean;
		summary_status: string | null;
		summary_error: string | null;
		broken_reports: number;
	};
	type Note = {
		id: number;
		kind: string;
		title: string;
		body: string;
		audience: 'all' | 'country';
		country: string | null;
		status: 'queued' | 'sent' | 'failed' | 'not_configured';
		error: string | null;
		created_at: string;
	};
	type Switches = { auto_digest: boolean; auto_country_alerts: boolean };

	const TOKEN_KEY = 'feed:admin';
	const STATUS: Record<Note['status'], string> = {
		queued: 'Waiting',
		sent: 'Sent',
		failed: 'Failed',
		not_configured: 'Saved, push not set up yet'
	};

	let token = $state('');
	let typed = $state('');
	let phase = $state<'login' | 'checking' | 'ready'>('login');
	let loginError = $state('');

	let flagged = $state<Flagged[]>([]);
	let broken = $state<BrokenCard[]>([]);
	let notes = $state<Note[]>([]);
	let switches = $state<Switches>({ auto_digest: false, auto_country_alerts: false });
	let countries = $state<FilterOptions['countries']>([]);

	let title = $state('');
	let body = $state('');
	let audience = $state<'all' | 'country'>('all');
	let country = $state('');
	let sendError = $state('');
	let sending = $state(false);
	let message = $state('');

	async function api(path: string, init: RequestInit = {}) {
		const res = await fetch(`/api/admin/${path}`, {
			...init,
			headers: { authorization: `Bearer ${token}`, ...(init.headers ?? {}) }
		});
		if (res.status === 401) {
			signOut('The token was not accepted. Enter it again.');
			throw new Error('401');
		}
		if (res.status === 429) {
			signOut('Too many wrong tokens from this address. Try again in an hour.');
			throw new Error('429');
		}
		return res;
	}

	function signOut(reason = '') {
		sessionStorage.removeItem(TOKEN_KEY);
		token = '';
		phase = 'login';
		loginError = reason;
	}

	async function signIn(candidate: string) {
		token = candidate.trim();
		phase = 'checking';
		loginError = '';
		try {
			const res = await api('me');
			if (res.status === 404) {
				signOut('The admin panel is switched off on this server.');
				return;
			}
			if (!res.ok) throw new Error(String(res.status));
			sessionStorage.setItem(TOKEN_KEY, token);
			phase = 'ready';
			await refresh();
		} catch {
			if (phase === 'checking') signOut('Could not reach the server. Try again.');
		}
	}

	async function refresh() {
		const [f, b, n, s] = await Promise.all([
			api('flagged'),
			api('broken'),
			api('notifications'),
			api('switches')
		]);
		flagged = ((await f.json()) as { items: Flagged[] }).items;
		broken = ((await b.json()) as { items: BrokenCard[] }).items;
		notes = ((await n.json()) as { items: Note[] }).items;
		switches = (await s.json()) as Switches;
	}

	async function actBroken(item: BrokenCard, action: 'hide' | 'mark_removed' | 'restore') {
		const res = await api(`broken/${item.card_id}/${action}`, { method: 'POST' });
		message = res.ok
			? {
					hide: 'Card hidden from the feed.',
					mark_removed: 'Card kept with a "source removed" notice.',
					restore: 'Card restored to the feed.'
				}[action]
			: 'That did not work. Refresh and try again.';
		await refresh();
	}

	async function act(item: Flagged, action: 'restore' | 'regenerate' | 'remove') {
		const res = await api(`flagged/${item.card_id}/${action}`, { method: 'POST' });
		message = res.ok
			? {
					restore: 'Key facts are back on the card.',
					regenerate: 'Removed. The next reader who opens the card gets new key facts.',
					remove: 'Removed for good. The card shows its excerpt only.'
				}[action]
			: 'That did not work. Refresh and try again.';
		await refresh();
	}

	async function send(e: SubmitEvent) {
		e.preventDefault();
		sendError = '';
		if (!title.trim() || !body.trim()) {
			sendError = 'Write a title and a text first.';
			return;
		}
		if (audience === 'country' && !country) {
			sendError = 'Choose a country.';
			return;
		}
		sending = true;
		try {
			const res = await api('notifications', {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify({
					title: title.trim(),
					body: body.trim(),
					audience,
					country: audience === 'country' ? country : null
				})
			});
			if (!res.ok) {
				sendError = 'The server refused it. Check the length of the title and text.';
				return;
			}
			const note = (await res.json()) as Note;
			message =
				note.status === 'sent'
					? 'Notification sent.'
					: `Notification saved: ${STATUS[note.status].toLowerCase()}.`;
			title = '';
			body = '';
			await refresh();
		} finally {
			sending = false;
		}
	}

	async function toggle(key: keyof Switches) {
		const res = await api('switches', {
			method: 'PUT',
			headers: { 'content-type': 'application/json' },
			body: JSON.stringify({ [key]: !switches[key] })
		});
		if (res.ok) switches = (await res.json()) as Switches;
	}

	function when(iso: string) {
		return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
	}

	onMount(() => {
		const saved = sessionStorage.getItem(TOKEN_KEY);
		if (saved) void signIn(saved);
		void fetch('/api/filters')
			.then((r) => r.json() as Promise<FilterOptions>)
			.then((f) => (countries = f.countries))
			.catch(() => {});
	});
</script>

<svelte:head>
	<title>Admin · Sightline Feed</title>
	<meta name="robots" content="noindex, nofollow" />
</svelte:head>

<main class="admin">
	<header class="top">
		<h1>Sightline Feed admin</h1>
		{#if phase === 'ready'}
			<button type="button" class="link" onclick={() => signOut()}>Sign out</button>
		{/if}
	</header>

	{#if phase !== 'ready'}
		<form
			class="panel login"
			onsubmit={(e) => {
				e.preventDefault();
				if (typed.trim()) void signIn(typed);
			}}
		>
			<label for="token">Admin token</label>
			<input id="token" type="password" autocomplete="off" bind:value={typed} />
			{#if loginError}<p class="error" role="alert">{loginError}</p>{/if}
			<button type="submit" class="primary" disabled={phase === 'checking'}>
				{phase === 'checking' ? 'Checking…' : 'Sign in'}
			</button>
			<p class="hint">The token stays in this browser tab only.</p>
		</form>
	{:else}
		<p class="status" role="status">{message}</p>

		<section class="panel">
			<h2>Send a notification</h2>
			<form class="compose" onsubmit={send}>
				<label for="n-title">Title <span>{title.length}/80</span></label>
				<input id="n-title" maxlength="80" bind:value={title} />
				<label for="n-body">Text <span>{body.length}/240</span></label>
				<textarea id="n-body" rows="3" maxlength="240" bind:value={body}></textarea>
				<fieldset>
					<legend>Who gets it</legend>
					<label><input type="radio" value="all" bind:group={audience} /> Everyone</label>
					<label>
						<input type="radio" value="country" bind:group={audience} /> People following a country
					</label>
				</fieldset>
				{#if audience === 'country'}
					<label for="n-country">Country</label>
					<select id="n-country" bind:value={country}>
						<option value="">Choose a country</option>
						{#each countries as c (c.iso3)}
							<option value={c.iso3}>{c.name}</option>
						{/each}
					</select>
				{/if}
				{#if sendError}<p class="error" role="alert">{sendError}</p>{/if}
				<button type="submit" class="primary" disabled={sending}>
					{sending ? 'Sending…' : 'Send notification'}
				</button>
			</form>
		</section>

		<section class="panel">
			<h2>Automatic notifications</h2>
			<label class="switch">
				<input
					type="checkbox"
					checked={switches.auto_digest}
					onchange={() => toggle('auto_digest')}
				/>
				Daily digest to everyone
			</label>
			<label class="switch">
				<input
					type="checkbox"
					checked={switches.auto_country_alerts}
					onchange={() => toggle('auto_country_alerts')}
				/>
				New reports for followed countries (at most one a day per country)
			</label>
		</section>

		<section class="panel">
			<h2>Key facts readers flagged <span class="count">{flagged.length}</span></h2>
			{#if flagged.length === 0}
				<p class="hint">Nothing to review. Key facts show up here after readers flag them.</p>
			{/if}
			{#each flagged as item (item.card_id)}
				<article class="flag">
					<h3>
						<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external report -->
						<a href={item.url} rel="noopener" target="_blank">{item.title}</a>
					</h3>
					<p class="meta">
						{item.publisher ?? 'Unknown publisher'}, flagged {when(item.flagged_at)}:
						{item.wrong} wrong, {item.correct} correct
					</p>
					{#if item.capsule}
						<dl>
							{#each item.capsule.lines as line, i (i)}
								<dt>{line.label}</dt>
								<dd>{line.text}</dd>
							{/each}
						</dl>
					{/if}
					{#if item.notes.length}
						<ul class="notes">
							{#each item.notes as note, i (i)}<li>{note}</li>{/each}
						</ul>
					{/if}
					<div class="actions">
						<button type="button" onclick={() => act(item, 'restore')}>
							They're right, restore
						</button>
						<button type="button" onclick={() => act(item, 'regenerate')}>
							Make new key facts
						</button>
						<button type="button" class="danger" onclick={() => act(item, 'remove')}>
							Remove for good
						</button>
					</div>
				</article>
			{/each}
		</section>

		<section class="panel">
			<h2>Broken sources & failed summaries <span class="count">{broken.length}</span></h2>
			{#if broken.length === 0}
				<p class="hint">
					All clear. Cards appear here when a summary fails or readers report a broken source link.
				</p>
			{/if}
			{#each broken as item (item.card_id)}
				<article class="flag">
					<h3>
						<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- external report -->
						<a href={item.url} rel="noopener" target="_blank">{item.title}</a>
					</h3>
					<p class="meta">
						{item.publisher ?? 'Unknown publisher'} · #{item.card_id}
						{#if item.source_status === 'removed'}· <strong>Source 404/removed</strong>{/if}
						{#if item.broken_reports > 0}· {item.broken_reports} broken report(s){/if}
						{#if item.summary_status === 'failed'}· Summary failed{item.summary_error
								? ` (${item.summary_error})`
								: ''}{/if}
						{#if item.has_summary}· Has AI summary{/if}
						{#if item.hidden}· <strong>Hidden</strong>{/if}
					</p>
					<div class="actions">
						{#if !item.hidden}
							<button type="button" class="danger" onclick={() => actBroken(item, 'hide')}>
								Hide from feed
							</button>
						{/if}
						{#if item.source_status !== 'removed' || item.hidden}
							<button type="button" onclick={() => actBroken(item, 'mark_removed')}>
								Keep with "Source removed" note
							</button>
						{/if}
						<button type="button" onclick={() => actBroken(item, 'restore')}> Restore </button>
					</div>
				</article>
			{/each}
		</section>

		<section class="panel">
			<h2>Sent notifications</h2>
			{#if notes.length === 0}
				<p class="hint">None yet.</p>
			{:else}
				<ul class="sent">
					{#each notes as note (note.id)}
						<li>
							<strong>{note.title}</strong>
							<span>{note.body}</span>
							<small>
								{note.audience === 'all' ? 'Everyone' : `Following ${note.country}`},
								{note.kind === 'manual' ? 'manual' : 'automatic'}, {when(note.created_at)}:
								{STATUS[note.status]}
							</small>
						</li>
					{/each}
				</ul>
			{/if}
		</section>
	{/if}
</main>

<style>
	:global(html:has(.admin)) {
		scroll-snap-type: none;
	}
	.admin {
		max-width: 44rem;
		margin: 0 auto;
		padding: calc(env(safe-area-inset-top) + var(--space-5)) var(--space-4) var(--space-7);
	}
	.top {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: var(--space-3);
	}
	h1 {
		margin: 0 0 var(--space-4);
		font-family: var(--font-display);
		font-size: 1.5rem;
		letter-spacing: -0.02em;
	}
	h2 {
		margin: 0 0 var(--space-3);
		font-size: 1.125rem;
	}
	h3 {
		margin: 0;
		font-size: 1rem;
		line-height: 1.35;
	}
	h3 a {
		color: inherit;
	}
	.count {
		color: var(--color-secondary);
		font-weight: 500;
	}
	.panel {
		display: grid;
		gap: var(--space-3);
		margin-bottom: var(--space-5);
		padding: var(--space-4);
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		background: var(--color-surface);
	}
	.login {
		max-width: 24rem;
	}
	label {
		font-weight: 600;
		font-size: 0.9375rem;
	}
	label span {
		color: var(--color-muted);
		font-weight: 400;
	}
	input:not([type='radio'], [type='checkbox']),
	textarea,
	select {
		width: 100%;
		min-height: var(--tap);
		padding: var(--space-2) var(--space-3);
		border: 1px solid var(--color-border);
		border-radius: 10px;
		background: var(--color-bg);
		color: var(--color-text);
		font: inherit;
	}
	fieldset {
		display: grid;
		gap: var(--space-2);
		margin: 0;
		padding: 0;
		border: none;
	}
	legend {
		margin-bottom: var(--space-2);
		font-weight: 600;
		font-size: 0.9375rem;
	}
	fieldset label,
	.switch {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		font-weight: 400;
	}
	.compose {
		display: grid;
		gap: var(--space-2);
	}
	button {
		min-height: var(--tap);
		padding: 0 var(--space-4);
		border: 1px solid var(--color-border);
		border-radius: 999px;
		background: var(--color-bg);
		color: var(--color-text);
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}
	.primary {
		justify-self: start;
		border-color: var(--color-text);
		background: var(--color-text);
		color: var(--color-bg);
	}
	.danger {
		color: var(--color-ember);
	}
	.link {
		min-height: auto;
		padding: 0;
		border: none;
		background: none;
		text-decoration: underline;
	}
	.error {
		margin: 0;
		color: var(--color-ember);
		font-size: 0.875rem;
	}
	.hint,
	.status {
		margin: 0;
		color: var(--color-secondary);
		font-size: 0.875rem;
	}
	.status:empty {
		display: none;
	}
	.flag {
		display: grid;
		gap: var(--space-2);
		padding-top: var(--space-3);
		border-top: 1px solid var(--color-border);
	}
	.meta {
		margin: 0;
		color: var(--color-secondary);
		font-size: 0.875rem;
	}
	dl {
		display: grid;
		grid-template-columns: 7rem 1fr;
		gap: var(--space-1) var(--space-3);
		margin: 0;
		font-size: 0.9375rem;
	}
	dt {
		color: var(--color-secondary);
	}
	dd {
		margin: 0;
	}
	.notes {
		margin: 0;
		padding-left: 1.2rem;
		color: var(--color-ember);
		font-size: 0.875rem;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.sent {
		display: grid;
		gap: var(--space-3);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.sent li {
		display: grid;
		gap: 2px;
	}
	.sent small {
		color: var(--color-secondary);
	}
</style>
