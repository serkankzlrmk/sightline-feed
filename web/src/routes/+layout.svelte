<script lang="ts">
	import '@fontsource-variable/schibsted-grotesk';
	import '../app.css';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
</script>

<svelte:head>
	<link rel="icon" href="/brand/favicon-32.png" />
</svelte:head>

{@render children()}
