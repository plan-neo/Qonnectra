<script lang="ts">
	import type { SewerMapContext } from '$lib/components/sewer/SewerMap.svelte';
	import type { FlowResult } from '$lib/remote/sewer/sewer-data';
	import type Feature from 'ol/Feature.js';
	import type { Geometry } from 'ol/geom.js';
	import { IconArrowDown, IconArrowUp, IconRoute } from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';

	import { m } from '$lib/paraglide/messages';

	import SewerMap from '$lib/components/sewer/SewerMap.svelte';
	import { flowStyle } from '$lib/map/sewer';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { runFlowTrace } from '$lib/remote/sewer/sewer.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';

	import FlowPanel from './components/FlowPanel.svelte';

	const projectId = $derived(routeProjectId());
	const format = new GeoJSON();
	const flowSource = new OlVectorSource();
	const flowLayer = new OlVectorLayer({
		source: flowSource,
		style: flowStyle,
		zIndex: 35,
		properties: { layerId: 'sewer-flow-layer' }
	});

	let direction = $state<'down' | 'up'>('down');
	let start = $state<{ kind: 'pipe' | 'manhole'; id: string } | null>(null);
	let result = $state<FlowResult | null>(null);
	let context = $state<SewerMapContext | null>(null);
	let busy = $state(false);

	/** Traces the flow from the start feature and draws the result. */
	async function trace() {
		if (!start) return;
		busy = true;
		try {
			const outcome = await runFlowTrace({ kind: start.kind, uuid: start.id, direction });
			flowSource.clear();
			const add = (geometry: unknown, role: string) => {
				const f = format.readFeature({
					type: 'Feature',
					geometry,
					properties: { role, direction: outcome.direction }
				});
				flowSource.addFeature(f as Feature<Geometry>);
			};
			outcome.pipes.forEach((p) => add(p.geometry, 'pipe'));
			outcome.connections.forEach((c) => add(c.geometry, 'connection'));
			outcome.structures.forEach((s) => add(s.geometry, 'structure'));
			const origin = context?.findFeature(start.kind, start.id);
			if (origin) add(format.writeGeometryObject(origin.getGeometry()!), 'start');
			result = outcome;
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_sewer_flow_failed()
			});
		} finally {
			busy = false;
		}
	}

	function handleClick(event: { pixel: number[] }, ctx: SewerMapContext) {
		const hit = ctx.featureAt(event.pixel, 'manhole') ?? ctx.featureAt(event.pixel, 'pipe');
		if (!hit) return;
		start = { kind: hit.kind as 'pipe' | 'manhole', id: hit.id };
		void trace();
	}

	function setDirection(value: 'down' | 'up') {
		direction = value;
		if (start) void trace();
	}

	function reset() {
		result = null;
		start = null;
		flowSource.clear();
	}
</script>

<svelte:head>
	<title>{m.nav_sewer_flow()}</title>
</svelte:head>

<div class="relative h-full">
	<SewerMap
		{projectId}
		extraLayers={[flowLayer]}
		onready={(ctx) => (context = ctx)}
		onclick={handleClick}
	>
		<div
			class="flow-hint card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-3 text-sm flex gap-3 items-start"
		>
			<IconRoute class="size-6 text-primary-500 shrink-0" />
			<div class="flex flex-col gap-2">
				<p class="font-semibold">{m.sewer_flow_title()}</p>
				<div class="btn-group preset-outlined-surface-200-800 w-fit" role="radiogroup">
					<button
						type="button"
						role="radio"
						aria-checked={direction === 'down'}
						class="btn btn-sm gap-1 {direction === 'down'
							? 'preset-filled-primary-500'
							: 'hover:preset-tonal'}"
						onclick={() => setDirection('down')}
					>
						<IconArrowDown class="size-4" />{m.sewer_flow_down()}
					</button>
					<button
						type="button"
						role="radio"
						aria-checked={direction === 'up'}
						class="btn btn-sm gap-1 {direction === 'up'
							? 'preset-filled-primary-500'
							: 'hover:preset-tonal'}"
						onclick={() => setDirection('up')}
					>
						<IconArrowUp class="size-4" />{m.sewer_flow_up()}
					</button>
				</div>
				<p class="opacity-80">
					{busy
						? m.common_loading()
						: direction === 'down'
							? m.sewer_hint_flow_down()
							: m.sewer_hint_flow_up()}
				</p>
			</div>
		</div>
		{#if result}
			<FlowPanel
				{result}
				onclose={reset}
				onfocus={(coordinates) =>
					context?.map.getView().animate({ center: coordinates, zoom: 18, duration: 400 })}
			/>
		{/if}
	</SewerMap>
</div>

<style>
	.flow-hint {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: 30rem;
	}
</style>
