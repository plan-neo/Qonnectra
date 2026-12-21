<script lang="ts">
	import type { ShutoffResult } from '$lib/remote/water/water-data';
	import { IconX } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	let {
		result,
		onclose,
		onfocus
	}: {
		result: ShutoffResult;
		onclose: () => void;
		/** Zooms the map to a valve. */
		onfocus: (coordinates: number[]) => void;
	} = $props();
</script>

<div
	class="shutoff-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg"
>
	<div class="flex items-center justify-between gap-2 px-3 pt-3">
		<h3 class="text-base font-semibold">{m.water_shutoff_title()}</h3>
		<button
			type="button"
			class="btn-icon btn-icon-sm hover:preset-tonal"
			aria-label={m.common_close()}
			onclick={onclose}
		>
			<IconX size={16} />
		</button>
	</div>

	<dl class="grid grid-cols-2 gap-x-3 gap-y-1 px-3 py-2 text-sm">
		<dt class="opacity-70">{m.water_shutoff_valves()}</dt>
		<dd class="font-semibold">{result.totals.valves}</dd>
		<dt class="opacity-70">{m.water_shutoff_connections()}</dt>
		<dd class="font-semibold">{result.totals.connections}</dd>
		<dt class="opacity-70">{m.water_shutoff_units()}</dt>
		<dd class="font-semibold">{result.totals.residential_units}</dd>
		<dt class="opacity-70">{m.water_shutoff_length()}</dt>
		<dd class="font-semibold">{result.totals.length.toLocaleString('de-DE')} m</dd>
	</dl>

	<div class="max-h-[45vh] overflow-y-auto px-3 pb-3 text-sm">
		<h4 class="mt-1 mb-1 font-semibold">{m.water_shutoff_close_list()}</h4>
		{#if result.valves.length === 0}
			<p class="opacity-70">{m.water_shutoff_no_valves()}</p>
		{:else}
			<ol class="list-decimal pl-5">
				{#each result.valves as valve (valve.uuid)}
					<li>
						<button
							type="button"
							class="anchor text-left"
							onclick={() => onfocus(valve.geometry.coordinates as number[])}
						>
							{valve.name ?? valve.fitting_type}
						</button>
						<span class="opacity-70">
							{[
								valve.name ? valve.fitting_type : '',
								valve.diameter_dn ? `DN ${valve.diameter_dn}` : ''
							]
								.filter(Boolean)
								.join(', ')}
						</span>
					</li>
				{/each}
			</ol>
		{/if}

		{#if result.connections.length > 0}
			<h4 class="mt-3 mb-1 font-semibold">{m.water_shutoff_affected()}</h4>
			<ul class="columns-2 gap-4">
				{#each result.connections as conn (conn.uuid)}
					<li class="truncate">{conn.address ?? conn.name}</li>
				{/each}
			</ul>
		{/if}
	</div>
</div>

<style>
	.shutoff-panel {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		width: 22rem;
	}
</style>
