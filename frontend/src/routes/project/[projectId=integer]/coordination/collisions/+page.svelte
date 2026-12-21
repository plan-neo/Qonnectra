<script lang="ts">
	import type { Utility } from '$lib/config/utility';
	import type { CollisionResult, DistanceRule } from '$lib/coordination/coordination-data';
	import type OlMap from 'ol/Map.js';
	import { onMount } from 'svelte';
	import { IconAlertOctagon, IconPlayerPlay } from '@tabler/icons-svelte';
	import { getCenter } from 'ol/extent.js';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Point from 'ol/geom/Point.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { Circle as CircleStyle, Fill, Stroke, Style } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import NetworkToggles from '$lib/components/coordination/NetworkToggles.svelte';
	import Map from '$lib/components/Map.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { COORD_UTILITIES, formatMeters, utilityLabel } from '$lib/coordination/coordination-data';
	import { createNetworkLayers } from '$lib/coordination/networkLayers';
	import { getCollisions, updateDistanceRule } from '$lib/remote/coordination/coordination.remote';

	import 'ol/ol.css';

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const networkLayers = createNetworkLayers(projectId);

	let minParallel = $state(2);
	let includeService = $state(false);
	let visible = $state<Utility[]>([...COORD_UTILITIES]);
	let showCrossings = $state(true);
	let busy = $state(false);
	let result = $state<CollisionResult | null>(null);
	let rules = $state<DistanceRule[]>([]);
	let map: OlMap | null = null;

	const format = new GeoJSON();
	const source = new OlVectorSource();
	const parallelStyle = [
		new Style({ stroke: new Stroke({ color: 'rgba(255,255,255,0.9)', width: 10 }) }),
		new Style({ stroke: new Stroke({ color: '#dc2626', width: 6 }) })
	];
	const crossingStyle = (feature: import('ol/Feature').FeatureLike) => {
		const extent = feature.getGeometry()?.getExtent();
		if (!extent) return [];
		return new Style({
			geometry: new Point(getCenter(extent)),
			image: new CircleStyle({
				radius: 6,
				fill: new Fill({ color: '#eab308' }),
				stroke: new Stroke({ color: '#111', width: 1.5 })
			})
		});
	};
	const layer = new OlVectorLayer({
		source,
		zIndex: 60,
		style: (feature) =>
			feature.get('kind') === 'parallel'
				? parallelStyle
				: showCrossings
					? crossingStyle(feature)
					: [],
		properties: { layerId: 'collision-layer' }
	});
	const layers = [...Object.values(networkLayers), layer];

	$effect(() => {
		for (const utility of COORD_UTILITIES)
			networkLayers[utility].setVisible(visible.includes(utility));
	});
	$effect(() => {
		void showCrossings;
		layer.changed();
	});

	const parallelList = $derived(
		(result?.features ?? [])
			.map((feature, index) => ({ feature, index }))
			.filter(({ feature }) => feature.properties.kind === 'parallel')
			.sort((a, b) => b.feature.properties.length - a.feature.properties.length)
			.slice(0, 100)
	);

	async function analyse() {
		busy = true;
		try {
			result = await getCollisions({ projectId, minParallel, includeService });
			rules = result.rules.map((rule) => ({ ...rule }));
			source.clear();
			source.addFeatures(
				format.readFeatures(
					{
						type: 'FeatureCollection',
						features: result.features.filter((f) => f.geometry)
					},
					{ dataProjection: 'EPSG:3857', featureProjection: 'EPSG:3857' }
				)
			);
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			busy = false;
		}
	}

	async function saveRule(rule: DistanceRule) {
		try {
			await updateDistanceRule({ id: rule.id, minDistance: Number(rule.min_distance) });
			globalToaster.success({ title: m.coord_rule_saved() });
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		}
	}

	function zoomTo(index: number) {
		const wanted = result?.features[index];
		const feature = source
			.getFeatures()
			.find(
				(f) =>
					f.get('uuid_a') === wanted?.properties.uuid_a &&
					f.get('uuid_b') === wanted?.properties.uuid_b
			);
		const extent = feature?.getGeometry()?.getExtent();
		if (map && extent)
			map.getView().fit(extent, { maxZoom: 20, padding: [120, 120, 120, 440], duration: 400 });
	}

	onMount(() => {
		void analyse();
	});
</script>

<svelte:head>
	<title>{m.nav_collisions()}</title>
</svelte:head>

<div class="relative h-full">
	<div class="relative h-full w-full border-2 rounded-lg border-surface-200-800 overflow-hidden">
		<Map
			className="rounded-lg overflow-hidden"
			{layers}
			{projectId}
			viewInUrl={true}
			showSearchPanel={false}
			showOpacitySlider={false}
			onready={({ map: ready }) => (map = ready)}
		/>

		<div
			class="coord-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-4 space-y-3 text-sm"
		>
			<h2 class="flex items-center gap-2 text-base font-semibold">
				<IconAlertOctagon class="size-5" />{m.nav_collisions()}
			</h2>
			<p class="text-xs opacity-80">{m.coord_collision_hint()}</p>

			<div>
				<p class="mb-1 text-xs font-semibold">{m.coord_rules()}</p>
				<table class="w-full text-xs">
					<tbody>
						{#each rules as rule (rule.id)}
							{@const info = result?.summary.find(
								(s) => s.utility_a === rule.utility_a && s.utility_b === rule.utility_b
							)}
							<tr class="border-b border-surface-200-800">
								<td class="py-1">{utilityLabel(rule.utility_a)} ↔ {utilityLabel(rule.utility_b)}</td
								>
								<td class="py-1 w-20">
									<input
										class="input h-7 px-2 text-xs"
										type="number"
										min="0"
										step="0.1"
										bind:value={rule.min_distance}
										onchange={() => saveRule(rule)}
										aria-label={m.coord_distance()}
									/>
								</td>
								<td class="py-1 pl-2 text-right whitespace-nowrap">
									{#if info}
										<span class="text-error-600-400 font-semibold">{info.parallel}</span>
										/
										<span class="text-warning-600-400">{info.crossing}</span>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
				<p class="mt-1 flex gap-3 text-xs">
					<span class="flex items-center gap-1"
						><span class="inline-block h-1.5 w-4 rounded bg-error-500"
						></span>{m.coord_parallel()}</span
					>
					<span class="flex items-center gap-1"
						><span class="inline-block size-2.5 rounded-full bg-warning-500"
						></span>{m.coord_crossing()}</span
					>
				</p>
			</div>

			<label class="label">
				<span class="text-xs font-semibold">{m.coord_min_parallel()}</span>
				<input class="input" type="number" min="0" step="0.5" bind:value={minParallel} />
			</label>
			<label class="flex items-center gap-2 text-xs">
				<input
					type="checkbox"
					class="checkbox"
					bind:checked={includeService}
				/>{m.coord_include_service()}
			</label>
			<label class="flex items-center gap-2 text-xs">
				<input type="checkbox" class="checkbox" bind:checked={showCrossings} />{m.coord_crossing()}
			</label>
			<button
				type="button"
				class="btn preset-filled-primary-500 w-full"
				disabled={busy}
				onclick={analyse}
			>
				<IconPlayerPlay class="size-4" />{busy ? m.coord_working() : m.coord_analyse()}
			</button>

			{#if result}
				<div>
					<p class="mb-1 text-xs font-semibold">{m.coord_conflicts()} ({parallelList.length})</p>
					{#if parallelList.length === 0}
						<p class="text-xs">{m.coord_no_conflicts()}</p>
					{:else}
						<ul class="max-h-56 overflow-y-auto text-xs divide-y divide-surface-200-800">
							{#each parallelList as { feature, index } (index)}
								{@const p = feature.properties}
								<li>
									<button
										type="button"
										class="w-full py-1 text-left hover:bg-surface-200-800"
										onclick={() => zoomTo(index)}
									>
										<span class="block font-medium">
											{utilityLabel(p.utility_a)}
											{p.label_a ?? ''} ↔ {utilityLabel(p.utility_b)}
											{p.label_b ?? ''}
										</span>
										<span class="opacity-80">
											{m.coord_distance_actual({
												distance: p.distance.toLocaleString('de-DE'),
												min: p.min_distance.toLocaleString('de-DE'),
												length: formatMeters(p.length).replace(' m', '')
											})}
										</span>
									</button>
								</li>
							{/each}
						</ul>
					{/if}
				</div>
			{/if}

			<NetworkToggles bind:visible />
		</div>
	</div>
</div>

<style>
	.coord-panel {
		position: absolute;
		top: 1rem;
		left: 1rem;
		max-height: calc(100% - 2rem);
		overflow-y: auto;
		z-index: 10;
		width: 24rem;
		max-width: calc(100% - 2rem);
	}
</style>
