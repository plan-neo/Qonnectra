<script lang="ts">
	import type { FlowResult } from '$lib/remote/sewer/sewer-data';
	import { IconX } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	let {
		result,
		onclose,
		onfocus
	}: {
		result: FlowResult;
		onclose: () => void;
		/** Zooms the map to a structure. */
		onfocus: (coordinates: number[]) => void;
	} = $props();

	const down = $derived(result.direction === 'down');
</script>

<div
	class="flow-panel flex flex-col card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg"
>
	<div class="flex items-center justify-between gap-2 px-3 pt-3">
		<h3 class="text-base font-semibold">
			{down ? m.sewer_flow_result_down() : m.sewer_flow_result_up()}
		</h3>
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
		<dt class="opacity-70">{m.sewer_layer_pipes()}</dt>
		<dd class="font-semibold">{result.totals.pipes}</dd>
		<dt class="opacity-70">{m.sewer_flow_length()}</dt>
		<dd class="font-semibold">{result.totals.length.toLocaleString('de-DE')} m</dd>
		<dt class="opacity-70">{m.sewer_layer_manholes()}</dt>
		<dd class="font-semibold">{result.totals.manholes}</dd>
		<dt class="opacity-70">{m.sewer_layer_connections()}</dt>
		<dd class="font-semibold">{result.totals.connections}</dd>
		<dt class="opacity-70">{m.sewer_flow_units()}</dt>
		<dd class="font-semibold">{result.totals.residential_units}</dd>
	</dl>

	<div class="min-h-0 flex-1 overflow-y-auto px-3 pb-3 text-sm">
		<h4 class="mt-1 mb-1 font-semibold">
			{down ? m.sewer_flow_ends_at() : m.sewer_flow_structures()}
		</h4>
		{#if result.structures.length === 0}
			<p class="opacity-70">{down ? m.sewer_flow_open_end() : '–'}</p>
		{:else}
			<ul class="flex flex-col gap-0.5">
				{#each result.structures as structure (structure.uuid)}
					<li>
						<button
							type="button"
							class="anchor text-left"
							onclick={() => onfocus(structure.geometry.coordinates as number[])}
						>
							{structure.name ?? structure.structure_type}
						</button>
						<span class="opacity-70">({structure.structure_type})</span>
					</li>
				{/each}
			</ul>
		{/if}

		{#if result.connections.length > 0}
			<h4 class="mt-3 mb-1 font-semibold">{m.sewer_flow_connections()}</h4>
			<ul class="columns-2 gap-4">
				{#each result.connections as conn (conn.uuid)}
					<li class="truncate">{conn.address ?? conn.name}</li>
				{/each}
			</ul>
		{/if}
	</div>
</div>

<style>
	.flow-panel {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		width: 23rem;
		max-height: calc(100% - 13rem);
	}
</style>
