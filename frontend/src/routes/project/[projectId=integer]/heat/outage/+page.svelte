<script lang="ts">
	import type { HeatMapContext } from '$lib/components/heat/HeatMap.svelte';
	import type { HeatShutoffResult } from '$lib/remote/heat/heat-data';
	import type Feature from 'ol/Feature.js';
	import type { Geometry } from 'ol/geom.js';
	import { IconFlame } from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';

	import { m } from '$lib/paraglide/messages';

	import HeatMap from '$lib/components/heat/HeatMap.svelte';
	import { heatShutoffStyle } from '$lib/map/heat';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { runHeatShutoff } from '$lib/remote/heat/heat.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';

	import HeatShutoffPanel from './components/HeatShutoffPanel.svelte';

	const projectId = $derived(routeProjectId());
	const format = new GeoJSON();
	const shutoffSource = new OlVectorSource();
	const shutoffLayer = new OlVectorLayer({
		source: shutoffSource,
		style: heatShutoffStyle,
		zIndex: 35,
		properties: { layerId: 'heat-shutoff-layer' }
	});

	let result = $state<HeatShutoffResult | null>(null);
	let context = $state<HeatMapContext | null>(null);
	let busy = $state(false);

	/** Runs the shut-off simulation for a pipe and draws the result. */
	async function simulate(pipeId: string) {
		busy = true;
		try {
			const outcome = await runHeatShutoff(pipeId);
			shutoffSource.clear();
			const add = (geometry: unknown, role: string) => {
				const f = format.readFeature({ type: 'Feature', geometry, properties: { role } });
				shutoffSource.addFeature(f as Feature<Geometry>);
			};
			outcome.pipes.forEach((p) => add(p.geometry, 'pipe'));
			const damaged = context?.findFeature('pipe', pipeId);
			if (damaged) add(format.writeGeometryObject(damaged.getGeometry()!), 'damage');
			outcome.connections.forEach((c) => add(c.geometry, 'connection'));
			outcome.valves.forEach((v) => add(v.geometry, 'valve'));
			result = outcome;
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_heat_shutoff_failed()
			});
		} finally {
			busy = false;
		}
	}

	function handleClick(event: { pixel: number[] }, ctx: HeatMapContext) {
		const hit = ctx.featureAt(event.pixel, 'pipe');
		if (hit) void simulate(hit.id);
	}

	function reset() {
		result = null;
		shutoffSource.clear();
	}
</script>

<svelte:head>
	<title>{m.nav_heat_outage()}</title>
</svelte:head>

<div class="relative h-full">
	<HeatMap
		{projectId}
		extraLayers={[shutoffLayer]}
		onready={(ctx) => (context = ctx)}
		onclick={handleClick}
	>
		<div
			class="outage-hint card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-3 text-sm flex gap-3 items-start"
		>
			<IconFlame class="size-6 text-error-500 shrink-0" />
			<div>
				<p class="font-semibold">{m.water_shutoff_title()}</p>
				<p class="opacity-80">{busy ? m.common_loading() : m.heat_hint_shutoff()}</p>
			</div>
		</div>
		{#if result}
			<HeatShutoffPanel
				{result}
				onclose={reset}
				onfocus={(coordinates) =>
					context?.map.getView().animate({ center: coordinates, zoom: 19, duration: 400 })}
			/>
		{/if}
	</HeatMap>
</div>

<style>
	.outage-hint {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: 28rem;
	}
</style>
