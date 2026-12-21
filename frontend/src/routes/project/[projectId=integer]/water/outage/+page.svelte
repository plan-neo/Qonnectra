<script lang="ts">
	import type { WaterMapContext } from '$lib/components/water/WaterMap.svelte';
	import type { ShutoffResult } from '$lib/remote/water/water-data';
	import type Feature from 'ol/Feature.js';
	import type { Geometry } from 'ol/geom.js';
	import { IconDropletExclamation } from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';

	import { m } from '$lib/paraglide/messages';

	import WaterMap from '$lib/components/water/WaterMap.svelte';
	import { shutoffStyle } from '$lib/map/water';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';
	import { runShutoff } from '$lib/remote/water/water.remote';

	import ShutoffPanel from './components/ShutoffPanel.svelte';

	const projectId = $derived(routeProjectId());
	const format = new GeoJSON();
	const shutoffSource = new OlVectorSource();
	const shutoffLayer = new OlVectorLayer({
		source: shutoffSource,
		style: shutoffStyle,
		zIndex: 35,
		properties: { layerId: 'water-shutoff-layer' }
	});

	let result = $state<ShutoffResult | null>(null);
	let context = $state<WaterMapContext | null>(null);
	let busy = $state(false);

	/** Runs the shut-off simulation for a pipe and draws the result. */
	async function simulate(pipeId: string) {
		busy = true;
		try {
			const outcome = await runShutoff(pipeId);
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
				description: remoteErrorMessage(err) ?? m.message_water_shutoff_failed()
			});
		} finally {
			busy = false;
		}
	}

	function handleClick(event: { pixel: number[] }, ctx: WaterMapContext) {
		const hit = ctx.featureAt(event.pixel, 'pipe');
		if (hit) void simulate(hit.id);
	}

	function reset() {
		result = null;
		shutoffSource.clear();
	}
</script>

<svelte:head>
	<title>{m.nav_water_outage()}</title>
</svelte:head>

<div class="relative h-full">
	<WaterMap
		{projectId}
		extraLayers={[shutoffLayer]}
		onready={(ctx) => (context = ctx)}
		onclick={handleClick}
	>
		<div
			class="outage-hint card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-3 text-sm flex gap-3 items-start"
		>
			<IconDropletExclamation class="size-6 text-error-500 shrink-0" />
			<div>
				<p class="font-semibold">{m.water_shutoff_title()}</p>
				<p class="opacity-80">{busy ? m.common_loading() : m.water_hint_shutoff()}</p>
			</div>
		</div>
		{#if result}
			<ShutoffPanel
				{result}
				onclose={reset}
				onfocus={(coordinates) =>
					context?.map.getView().animate({ center: coordinates, zoom: 19, duration: 400 })}
			/>
		{/if}
	</WaterMap>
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
