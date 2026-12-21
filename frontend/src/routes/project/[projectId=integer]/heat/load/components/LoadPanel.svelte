<script lang="ts">
	import type { HeatLoadResult } from '$lib/remote/heat/heat-data';
	import { IconRefresh } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { loadColor } from '$lib/map/heatStyles';
	import { formatPower } from '$lib/remote/heat/heat-data';

	let {
		result,
		selected,
		onrefresh,
		onfocus
	}: {
		result: HeatLoadResult;
		/** The clicked pipe with the load it carries. */
		selected: { id: string; load: number; substations: number } | null;
		onrefresh: () => void;
		/** Zooms the map to a source. */
		onfocus: (coordinates: number[]) => void;
	} = $props();

	const usage = $derived(
		result.totals.capacity_kw > 0
			? Math.round((result.totals.connected_load_kw / result.totals.capacity_kw) * 100)
			: null
	);
	const gradient = `linear-gradient(to right, ${[0, 0.33, 0.66, 1].map((t) => loadColor(t)).join(', ')})`;
</script>

<div class="load-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg">
	<div class="flex items-center justify-between gap-2 px-3 pt-3">
		<h3 class="text-base font-semibold">{m.heat_load_title()}</h3>
		<button
			type="button"
			class="btn-icon btn-icon-sm hover:preset-tonal"
			aria-label={m.heat_action_recalculate()}
			title={m.heat_action_recalculate()}
			onclick={onrefresh}
		>
			<IconRefresh size={16} />
		</button>
	</div>

	<dl class="grid grid-cols-2 gap-x-3 gap-y-1 px-3 py-2 text-sm">
		<dt class="opacity-70">{m.heat_load_connected()}</dt>
		<dd class="font-semibold">{formatPower(result.totals.connected_load_kw)}</dd>
		<dt class="opacity-70">{m.heat_load_capacity()}</dt>
		<dd class="font-semibold">{formatPower(result.totals.capacity_kw)}</dd>
		<dt class="opacity-70">{m.heat_load_usage()}</dt>
		<dd class="font-semibold" class:text-error-500={usage !== null && usage > 100}>
			{usage !== null ? `${usage} %` : '–'}
		</dd>
		<dt class="opacity-70">{m.heat_layer_substations()}</dt>
		<dd class="font-semibold">{result.totals.attached} / {result.totals.substations}</dd>
	</dl>

	<div class="px-3 pb-2 text-sm">
		<h4 class="mb-1 font-semibold">{m.heat_load_sources()}</h4>
		<ul class="flex flex-col gap-2">
			{#each result.sources as source (source.uuid)}
				{@const share = source.capacity_kw ? source.load_kw / source.capacity_kw : 0}
				<li>
					<button
						type="button"
						class="anchor text-left"
						onclick={() => onfocus(source.geometry.coordinates as number[])}
					>
						{source.name}
					</button>
					<div class="flex items-center gap-2 text-xs">
						<div class="h-2 flex-1 overflow-hidden rounded bg-surface-200-800">
							<div
								class="h-full rounded {share > 1 ? 'bg-error-500' : 'bg-warning-500'}"
								style:width="{Math.min(100, share * 100)}%"
							></div>
						</div>
						<span class="whitespace-nowrap">
							{formatPower(source.load_kw)} / {formatPower(source.capacity_kw)}
						</span>
					</div>
				</li>
			{:else}
				<li class="opacity-70">{m.heat_load_no_sources()}</li>
			{/each}
		</ul>
	</div>

	<div class="px-3 pb-2 text-xs">
		<div class="h-2 rounded" style:background={gradient}></div>
		<div class="flex justify-between opacity-70">
			<span>{m.heat_load_low()}</span><span>{m.heat_load_high()}</span>
		</div>
	</div>

	<div class="border-t border-surface-200-800 px-3 py-2 text-sm">
		{#if selected}
			<p class="font-semibold">{m.heat_load_selected()}</p>
			<p>
				{formatPower(selected.load)} · {m.heat_load_selected_substations({
					count: selected.substations
				})}
			</p>
		{:else}
			<p class="opacity-70">{m.heat_hint_load_click()}</p>
		{/if}
	</div>
</div>

<style>
	.load-panel {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		width: 22rem;
	}
</style>
