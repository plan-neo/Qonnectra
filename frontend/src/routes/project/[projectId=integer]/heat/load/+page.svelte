<script lang="ts">
	import type { HeatMapContext } from '$lib/components/heat/HeatMap.svelte';
	import type { HeatLoadResult } from '$lib/remote/heat/heat-data';
	import type { FeatureLike } from 'ol/Feature';
	import { onDestroy } from 'svelte';
	import { IconBolt } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import HeatMap from '$lib/components/heat/HeatMap.svelte';
	import { loadStyle } from '$lib/map/heat';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { getHeatLoad } from '$lib/remote/heat/heat.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';

	import LoadPanel from './components/LoadPanel.svelte';

	const projectId = $derived(routeProjectId());
	let context = $state<HeatMapContext | null>(null);
	let result = $state<HeatLoadResult | null>(null);
	let selected = $state<{ id: string; load: number; substations: number } | null>(null);
	let busy = $state(false);
	let originalStyle: ReturnType<HeatMapContext['layers']['pipe']['getStyle']> | null = null;

	/** Loads the balance and restyles the pipes by the load they carry. */
	async function calculate(ctx: HeatMapContext) {
		busy = true;
		try {
			const balance = await getHeatLoad(projectId);
			const maxLoad = Math.max(0, ...Object.values(balance.pipes).map((p) => p.load_kw));
			const getLoad = (feature: FeatureLike) =>
				balance.pipes[String(feature.getId())]?.load_kw ?? 0;
			originalStyle ??= ctx.layers.pipe.getStyle();
			ctx.layers.pipe.setStyle(loadStyle(maxLoad, getLoad));
			result = balance;
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_heat_load_balance_failed()
			});
		} finally {
			busy = false;
		}
	}

	function handleReady(ctx: HeatMapContext) {
		context = ctx;
		void calculate(ctx);
	}

	function handleClick(event: { pixel: number[] }, ctx: HeatMapContext) {
		const hit = ctx.featureAt(event.pixel, 'pipe');
		if (!hit || !result) {
			selected = null;
			return;
		}
		const entry = result.pipes[hit.id];
		selected = { id: hit.id, load: entry?.load_kw ?? 0, substations: entry?.substations ?? 0 };
	}

	onDestroy(() => {
		if (context && originalStyle) context.layers.pipe.setStyle(originalStyle);
	});
</script>

<svelte:head>
	<title>{m.nav_heat_load()}</title>
</svelte:head>

<div class="relative h-full">
	<HeatMap {projectId} onready={handleReady} onclick={handleClick}>
		<div
			class="load-hint card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-3 text-sm flex gap-3 items-start"
		>
			<IconBolt class="size-6 text-warning-500 shrink-0" />
			<div>
				<p class="font-semibold">{m.heat_load_title()}</p>
				<p class="opacity-80">{busy ? m.common_loading() : m.heat_hint_load()}</p>
			</div>
		</div>
		{#if result}
			<LoadPanel
				{result}
				{selected}
				onrefresh={() => context && calculate(context)}
				onfocus={(coordinates) =>
					context?.map.getView().animate({ center: coordinates, zoom: 17, duration: 400 })}
			/>
		{/if}
	</HeatMap>
</div>

<style>
	.load-hint {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: 28rem;
	}
</style>
