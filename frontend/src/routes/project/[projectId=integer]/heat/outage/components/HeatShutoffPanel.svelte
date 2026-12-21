<script lang="ts">
	import type { HeatShutoffResult } from '$lib/remote/heat/heat-data';
	import { IconX } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { formatPower } from '$lib/remote/heat/heat-data';

	let {
		result,
		onclose,
		onfocus
	}: {
		result: HeatShutoffResult;
		onclose: () => void;
		/** Zooms the map to a valve. */
		onfocus: (coordinates: number[]) => void;
	} = $props();
</script>

<div
	class="heat-shutoff-panel flex flex-col card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg"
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
		<dt class="opacity-70">{m.heat_shutoff_valves()}</dt>
		<dd class="font-semibold">{result.totals.valves}</dd>
		<dt class="opacity-70">{m.heat_shutoff_substations()}</dt>
		<dd class="font-semibold">{result.totals.connections}</dd>
		<dt class="opacity-70">{m.water_shutoff_units()}</dt>
		<dd class="font-semibold">{result.totals.residential_units}</dd>
		<dt class="opacity-70">{m.heat_shutoff_load()}</dt>
		<dd class="font-semibold">{formatPower(result.totals.connected_load_kw)}</dd>
		<dt class="opacity-70">{m.water_shutoff_length()}</dt>
		<dd class="font-semibold">{result.totals.length.toLocaleString('de-DE')} m</dd>
	</dl>

	<div class="min-h-0 flex-1 overflow-y-auto px-3 pb-3 text-sm">
		<h4 class="mt-1 mb-1 font-semibold">{m.heat_shutoff_close_list()}</h4>
		{#if result.valves.length === 0}
			<p class="opacity-70">{m.heat_shutoff_no_valves()}</p>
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
			<h4 class="mt-3 mb-1 font-semibold">{m.heat_shutoff_affected()}</h4>
			<ul class="flex flex-col">
				{#each result.connections as conn (conn.uuid)}
					<li class="truncate">
						{conn.address ?? conn.name}{conn.connected_load_kw
							? ` · ${formatPower(conn.connected_load_kw)}`
							: ''}
					</li>
				{/each}
			</ul>
		{/if}
	</div>
</div>

<style>
	.heat-shutoff-panel {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		width: 22rem;
		max-height: calc(100% - 13rem);
	}
</style>
