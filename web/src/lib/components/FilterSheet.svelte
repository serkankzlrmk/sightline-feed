<script lang="ts">
	import { DATE_OPTIONS, EMPTY_FILTERS, type FilterOptions, type Filters } from '#lib/feed.ts';

	let {
		filters,
		open = $bindable(false),
		onApply
	}: {
		filters: Filters;
		open?: boolean;
		onApply: (next: Filters) => void;
	} = $props();

	const MAX_MATCHES = 8;

	let dialog: HTMLDialogElement | undefined = $state();
	let options = $state<FilterOptions | null>(null);
	// Themes available for the countries in the draft (all themes when none chosen).
	let themes = $state<FilterOptions['themes'] | null>(null);
	let loadError = $state(false);
	let draft: Filters = $state({ ...EMPTY_FILTERS });
	let search = $state('');
	let themeSearch = $state('');
	let searchInput: HTMLInputElement | undefined = $state();

	const countryNames = $derived(
		new Map((options?.countries ?? []).map((c) => [c.iso3, c.name] as const))
	);
	// Typing first: the list only appears for what the reader types.
	const matches = $derived.by(() => {
		const q = search.trim().toLowerCase();
		if (!q || !options) return [];
		const starts = options.countries.filter((c) => c.name.toLowerCase().startsWith(q));
		const contains = options.countries.filter(
			(c) => !c.name.toLowerCase().startsWith(q) && c.name.toLowerCase().includes(q)
		);
		return [...starts, ...contains].slice(0, MAX_MATCHES);
	});
	const themeMatches = $derived.by(() => {
		const q = themeSearch.trim().toLowerCase();
		const list = themes ?? [];
		return q ? list.filter((t) => t.name.toLowerCase().includes(q)) : list;
	});

	// Parent sets `open`; the native dialog handles focus, Escape and returning focus.
	$effect(() => {
		if (open && dialog && !dialog.open) {
			draft = { countries: [...filters.countries], theme: filters.theme, date: filters.date };
			search = '';
			themeSearch = '';
			dialog.showModal();
			if (!options) void loadOptions();
		}
	});

	// Themes follow the chosen countries: never offer a theme that returns nothing.
	$effect(() => {
		const chosen = [...draft.countries];
		if (!open) return;
		void loadThemes(chosen);
	});

	async function loadOptions() {
		loadError = false;
		try {
			const res = await fetch('/api/filters');
			if (!res.ok) throw new Error(String(res.status));
			options = (await res.json()) as FilterOptions;
		} catch {
			loadError = true;
		}
	}

	let themeRequest = 0;
	async function loadThemes(countries: string[]) {
		const id = ++themeRequest;
		try {
			const query = countries.length ? `?country=${countries.join(',')}` : '';
			const res = await fetch(`/api/filters${query}`);
			if (!res.ok) throw new Error(String(res.status));
			const body = (await res.json()) as FilterOptions;
			if (id !== themeRequest) return; // a newer choice already asked
			themes = body.themes;
			if (draft.theme && !body.themes.some((t) => t.name === draft.theme)) draft.theme = '';
		} catch {
			if (id === themeRequest) themes = null;
		}
	}

	function addCountry(iso3: string) {
		if (!draft.countries.includes(iso3)) draft.countries = [...draft.countries, iso3];
		search = '';
		searchInput?.focus();
	}

	function removeCountry(iso3: string) {
		draft.countries = draft.countries.filter((c) => c !== iso3);
	}

	function onSearchKey(e: KeyboardEvent) {
		// Enter picks the first match instead of submitting the form.
		if (e.key === 'Enter' && matches.length) {
			e.preventDefault();
			addCountry(matches[0].iso3);
		}
	}

	function apply() {
		dialog?.close();
		onApply({ ...draft, countries: [...draft.countries] });
	}

	function clear() {
		draft = { ...EMPTY_FILTERS, countries: [] };
		search = '';
		themeSearch = '';
	}

	// Close when the backdrop (the dialog element itself) is clicked.
	function onBackdrop(e: MouseEvent) {
		if (e.target === dialog) dialog?.close();
	}
</script>

<dialog
	bind:this={dialog}
	class="sheet"
	aria-labelledby="filters-title"
	onclick={onBackdrop}
	onclose={() => (open = false)}
>
	<form
		method="dialog"
		class="content"
		onsubmit={(e) => {
			e.preventDefault();
			apply();
		}}
	>
		<div class="top">
			<h2 id="filters-title">Filters</h2>
			<button type="button" class="close" onclick={() => dialog?.close()}>Close</button>
		</div>

		<div class="body">
			{#if loadError}
				<p class="status" role="alert">
					Filters could not be loaded.
					<button type="button" class="link" onclick={loadOptions}>Try again</button>
				</p>
			{:else}
				<section class="group" aria-labelledby="country-label">
					<label id="country-label" class="legend" for="country-search">Country</label>
					<div class="search-box">
						<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
							<circle
								cx="11"
								cy="11"
								r="6.5"
								fill="none"
								stroke="currentColor"
								stroke-width="1.8"
							/>
							<path
								d="m16 16 4.5 4.5"
								stroke="currentColor"
								stroke-width="1.8"
								stroke-linecap="round"
							/>
						</svg>
						<input
							id="country-search"
							bind:this={searchInput}
							type="search"
							placeholder="Type a country, e.g. Sudan"
							autocomplete="off"
							enterkeyhint="done"
							aria-controls="country-matches"
							bind:value={search}
							onkeydown={onSearchKey}
						/>
					</div>

					{#if search.trim()}
						<ul id="country-matches" class="matches" aria-label="Matching countries">
							{#each matches as c (c.iso3)}
								<li>
									<button
										type="button"
										class="match"
										disabled={draft.countries.includes(c.iso3)}
										onclick={() => addCountry(c.iso3)}
									>
										<span>{c.name}</span>
										<span class="count">
											{draft.countries.includes(c.iso3) ? 'Added' : `${c.count} reports`}
										</span>
									</button>
								</li>
							{:else}
								<li class="status">
									{options ? `No country matches “${search}”.` : 'Loading countries…'}
								</li>
							{/each}
						</ul>
					{/if}

					{#if draft.countries.length}
						<ul class="chips" aria-label="Selected countries">
							{#each draft.countries as iso3 (iso3)}
								<li>
									<button type="button" class="chip" onclick={() => removeCountry(iso3)}>
										{countryNames.get(iso3) ?? iso3}
										<span aria-hidden="true">×</span>
										<span class="visually-hidden">remove</span>
									</button>
								</li>
							{/each}
						</ul>
					{/if}
				</section>

				<section class="group" aria-labelledby="date-label">
					<p id="date-label" class="legend">Date</p>
					<div class="row" role="radiogroup" aria-labelledby="date-label">
						{#each DATE_OPTIONS as d (d.value)}
							<label class="pill">
								<input type="radio" name="date" value={d.value} bind:group={draft.date} />
								<span>{d.label}</span>
							</label>
						{/each}
					</div>
				</section>

				<details class="group fold">
					<summary>
						<span class="legend">Theme</span>
						<span class="current">{draft.theme || 'All themes'}</span>
					</summary>
					{#if themes === null}
						<p class="status">Loading themes…</p>
					{:else if themes.length === 0}
						<p class="status">No themes for the chosen countries.</p>
					{:else}
						{#if themes.length > 8}
							<label class="search-box small">
								<span class="visually-hidden">Search themes</span>
								<input type="search" placeholder="Search themes" bind:value={themeSearch} />
							</label>
						{/if}
						<div class="row" role="radiogroup" aria-label="Theme">
							<label class="pill">
								<input type="radio" name="theme" value="" bind:group={draft.theme} />
								<span>All</span>
							</label>
							{#each themeMatches as t (t.name)}
								<label class="pill">
									<input type="radio" name="theme" value={t.name} bind:group={draft.theme} />
									<span>{t.name} <span class="count">{t.count}</span></span>
								</label>
							{/each}
						</div>
					{/if}
				</details>
			{/if}
		</div>

		<div class="bottom">
			<button type="button" class="secondary" onclick={clear}>Clear filters</button>
			<button type="submit" class="primary">Show results</button>
		</div>
	</form>
</dialog>

<style>
	.group {
		margin: 0 0 var(--space-5);
	}
	.legend {
		display: block;
		margin: 0 0 var(--space-2);
		font-weight: 700;
	}
	.search-box {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		padding: 0 var(--space-3);
		border: 1.5px solid var(--color-border);
		border-radius: 12px;
		background: var(--color-bg);
		color: var(--color-secondary);
	}
	.search-box:focus-within {
		border-color: var(--color-accent);
	}
	.search-box input {
		flex: 1;
		min-height: 52px;
		border: none;
		outline: none;
		background: none;
		color: var(--color-text);
		font: inherit;
		font-size: 1.0625rem;
	}
	.search-box.small {
		margin-bottom: var(--space-3);
	}
	.search-box.small input {
		min-height: var(--tap);
		font-size: 1rem;
	}
	.matches {
		margin: var(--space-2) 0 0;
		padding: 0;
		list-style: none;
		border: 1px solid var(--color-border);
		border-radius: 12px;
		overflow: hidden;
	}
	.match {
		display: flex;
		width: 100%;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		padding: 0 var(--space-4);
		border: none;
		background: var(--color-surface);
		text-align: left;
		cursor: pointer;
	}
	li + li .match {
		border-top: 1px solid var(--color-border);
	}
	.match:disabled {
		cursor: default;
		opacity: 0.6;
	}
	.matches .status {
		margin: 0;
		padding: var(--space-3) var(--space-4);
	}
	.chips {
		margin-top: var(--space-3);
	}
	.fold summary {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		min-height: 52px;
		list-style: none;
		cursor: pointer;
		border-top: 1px solid var(--color-border);
		border-bottom: 1px solid var(--color-border);
	}
	.fold summary::-webkit-details-marker {
		display: none;
	}
	.fold summary .legend {
		margin: 0;
	}
	.fold summary::after {
		content: '▾';
		color: var(--color-secondary);
	}
	.fold[open] summary {
		margin-bottom: var(--space-3);
	}
	.fold[open] summary::after {
		content: '▴';
	}
	.current {
		margin-left: auto;
		color: var(--color-secondary);
		font-size: 0.9375rem;
	}
	.pill .count {
		margin-left: var(--space-1);
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	.sheet {
		width: 100%;
		max-width: 100%;
		max-height: 88dvh;
		margin: auto 0 0;
		padding: 0;
		border: none;
		border-radius: 20px 20px 0 0;
		background: var(--color-surface);
		color: var(--color-text);
	}
	.sheet::backdrop {
		background: rgb(0 0 0 / 0.4);
	}
	.content {
		display: flex;
		flex-direction: column;
		max-height: 88dvh;
	}
	.top,
	.bottom {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		padding: var(--space-3) var(--space-5);
	}
	.top {
		border-bottom: 1px solid var(--color-border);
	}
	.bottom {
		border-top: 1px solid var(--color-border);
		padding-bottom: max(var(--space-3), env(safe-area-inset-bottom));
	}
	h2 {
		margin: 0;
		font-family: var(--font-display);
		font-size: 1.35rem;
		font-weight: 600;
		letter-spacing: -0.015em;
	}
	.body {
		overflow-y: auto;
		overscroll-behavior: contain;
		padding: var(--space-4) var(--space-5);
	}
	button,
	.pill > span {
		min-height: var(--tap);
	}
	.close,
	.secondary,
	.link {
		padding: 0 var(--space-3);
		border: none;
		background: none;
		color: var(--color-accent);
		font-weight: 600;
		cursor: pointer;
	}
	.link {
		min-height: auto;
		padding: 0;
		text-decoration: underline;
	}
	.primary {
		flex: 1;
		max-width: 14rem;
		border: none;
		border-radius: 999px;
		background: var(--color-text);
		color: var(--color-bg);
		font-weight: 600;
		cursor: pointer;
	}
	.count {
		margin-left: auto;
		font-size: 0.8125rem;
		color: var(--color-secondary);
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin: 0 0 var(--space-2);
		padding: 0;
		list-style: none;
	}
	.chip {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		padding: 0 var(--space-3);
		border: 1px solid var(--color-accent);
		border-radius: 999px;
		background: var(--color-accent-soft);
		cursor: pointer;
	}
	.row {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.pill input {
		position: absolute;
		opacity: 0;
	}
	.pill > span {
		display: inline-flex;
		align-items: center;
		padding: 0 var(--space-3);
		border: 1px solid var(--color-border);
		border-radius: 999px;
		cursor: pointer;
	}
	.pill input:checked + span {
		border-color: var(--color-accent);
		background: var(--color-accent-soft);
		font-weight: 700;
	}
	.pill input:checked + span::before {
		content: '✓ ';
		white-space: pre;
	}
	.pill input:focus-visible + span {
		outline: 2px solid var(--color-accent);
		outline-offset: 2px;
	}
	.status {
		color: var(--color-secondary);
	}
	@media (min-width: 48rem) {
		.sheet {
			width: 28rem;
			max-height: 80dvh;
			margin: auto;
			border-radius: var(--radius);
		}
		.content {
			max-height: 80dvh;
		}
	}
</style>
