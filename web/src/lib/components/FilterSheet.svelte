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

	let dialog: HTMLDialogElement | undefined = $state();
	let options = $state<FilterOptions | null>(null);
	let loadError = $state(false);
	let draft: Filters = $state({ ...EMPTY_FILTERS });
	let search = $state('');

	const countryNames = $derived(
		new Map((options?.countries ?? []).map((c) => [c.iso3, c.name] as const))
	);
	const matches = $derived.by(() => {
		const q = search.trim().toLowerCase();
		const list = options?.countries ?? [];
		return q ? list.filter((c) => c.name.toLowerCase().includes(q)) : list;
	});

	// Parent sets `open`; the native dialog handles focus, Escape and returning focus.
	$effect(() => {
		if (open && dialog && !dialog.open) {
			draft = { countries: [...filters.countries], theme: filters.theme, date: filters.date };
			search = '';
			dialog.showModal();
			if (!options) void loadOptions();
		}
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

	function toggleCountry(iso3: string) {
		draft.countries = draft.countries.includes(iso3)
			? draft.countries.filter((c) => c !== iso3)
			: [...draft.countries, iso3];
	}

	function apply() {
		dialog?.close();
		onApply({ ...draft, countries: [...draft.countries] });
	}

	function clear() {
		draft = { ...EMPTY_FILTERS, countries: [] };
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
			{:else if !options}
				<p class="status" role="status">Loading filters…</p>
			{:else}
				<fieldset>
					<legend>Country</legend>
					{#if draft.countries.length}
						<ul class="chips" aria-label="Selected countries">
							{#each draft.countries as iso3 (iso3)}
								<li>
									<button type="button" class="chip" onclick={() => toggleCountry(iso3)}>
										{countryNames.get(iso3) ?? iso3}
										<span aria-hidden="true">×</span>
										<span class="visually-hidden">remove</span>
									</button>
								</li>
							{/each}
						</ul>
					{/if}
					<label class="search">
						<span class="visually-hidden">Search countries</span>
						<input type="search" placeholder="Search countries" bind:value={search} />
					</label>
					<div class="country-list">
						{#each matches as c (c.iso3)}
							<label class="option">
								<input
									type="checkbox"
									checked={draft.countries.includes(c.iso3)}
									onchange={() => toggleCountry(c.iso3)}
								/>
								<span>{c.name}</span>
								<span class="count">{c.count}</span>
							</label>
						{:else}
							<p class="status">No countries match “{search}”.</p>
						{/each}
					</div>
				</fieldset>

				<fieldset>
					<legend>Date</legend>
					<div class="row">
						{#each DATE_OPTIONS as d (d.value)}
							<label class="pill">
								<input type="radio" name="date" value={d.value} bind:group={draft.date} />
								<span>{d.label}</span>
							</label>
						{/each}
					</div>
				</fieldset>

				<fieldset>
					<legend>Theme</legend>
					<div class="row">
						<label class="pill">
							<input type="radio" name="theme" value="" bind:group={draft.theme} />
							<span>All</span>
						</label>
						{#each options.themes as t (t.name)}
							<label class="pill">
								<input type="radio" name="theme" value={t.name} bind:group={draft.theme} />
								<span>{t.name}</span>
							</label>
						{/each}
					</div>
				</fieldset>
			{/if}
		</div>

		<div class="bottom">
			<button type="button" class="secondary" onclick={clear}>Clear filters</button>
			<button type="submit" class="primary">Show results</button>
		</div>
	</form>
</dialog>

<style>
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
		font-size: 1.125rem;
	}
	.body {
		overflow-y: auto;
		overscroll-behavior: contain;
		padding: var(--space-4) var(--space-5);
	}
	fieldset {
		margin: 0 0 var(--space-5);
		padding: 0;
		border: none;
	}
	legend {
		margin-bottom: var(--space-2);
		font-weight: 700;
	}
	button,
	.option,
	.pill span {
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
		border-radius: 12px;
		background: var(--color-accent);
		color: var(--color-surface);
		font-weight: 700;
		cursor: pointer;
	}
	.search input {
		width: 100%;
		min-height: var(--tap);
		padding: 0 var(--space-3);
		border: 1px solid var(--color-border);
		border-radius: var(--radius-small);
		background: var(--color-bg);
		color: var(--color-text);
		font: inherit;
	}
	.country-list {
		max-height: 14rem;
		overflow-y: auto;
		margin-top: var(--space-2);
		border: 1px solid var(--color-border);
		border-radius: var(--radius-small);
	}
	.option {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		padding: 0 var(--space-3);
		cursor: pointer;
	}
	.option + .option {
		border-top: 1px solid var(--color-border);
	}
	.option input {
		width: 1.125rem;
		height: 1.125rem;
		accent-color: var(--color-accent);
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
	.pill span {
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
