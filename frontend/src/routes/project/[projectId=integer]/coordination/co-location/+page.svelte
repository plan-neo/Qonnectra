<script lang="ts">
	import type { Utility } from '$lib/config/utility';
	import type { CoLocationResult } from '$lib/coordination/coordination-data';
	import type OlMap from 'ol/Map.js';
	import { IconArrowsJoin2, IconPlayerPlay } from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { Stroke, Style } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import NetworkToggles from '$lib/components/coordination/NetworkToggles.svelte';
	import Map from '$lib/components/Map.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import {
		COORD_UTILITIES,
		formatMeters,
		jointSaving,
		UTILITY_COLORS,
		utilityLabel
	} from '$lib/coordination/coordination-data';
	import { createNetworkLayers } from '$lib/coordination/networkLayers';
	import { getCoLocation } from '$lib/remote/coordination/coordination.remote';

	import 'ol/ol.css';

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const networkLayers = createNetworkLayers(projectId);

	let reference = $state<Utility>('fiber');
	let partners = $state<Utility[]>(['water', 'sewer', 'heat']);
	let distance = $state(2);
	let plannedOnly = $state(false);
	let includeService = $state(false);
	let costPerMeter = $state(180);
	let savingPercent = $state(40);
	let visible = $state<Utility[]>([...COORD_UTILITIES]);
	let busy = $state(false);
	let result = $state<CoLocationResult | null>(null);
	let map: OlMap | null = null;

	const format = new GeoJSON();
	const resultSource = new OlVectorSource();
	const styleCache: Record<string, Style[]> = {};
	const resultLayer = new OlVectorLayer({
		source: resultSource,
		zIndex: 60,
		style: (feature) => {
			const partner = String(feature.get('partner'));
			styleCache[partner] ??= [
				new Style({ stroke: new Stroke({ color: 'rgba(255,255,255,0.9)', width: 9 }) }),
				new Style({ stroke: new Stroke({ color: UTILITY_COLORS[partner as Utility], width: 5 }) })
			];
			return styleCache[partner];
		},
		properties: { layerId: 'co-location-layer' }
	});
	const layers = [...Object.values(networkLayers), resultLayer];

	$effect(() => {
		for (const utility of COORD_UTILITIES)
			networkLayers[utility].setVisible(visible.includes(utility));
	});

	const otherUtilities = $derived(COORD_UTILITIES.filter((u) => u !== reference));
	const percent = $derived(
		result && result.summary.reference_length > 0
			? Math.round((result.summary.any / result.summary.reference_length) * 100)
			: 0
	);

	async function analyse() {
		busy = true;
		try {
			const chosen = partners.filter((p) => p !== reference);
			result = await getCoLocation({
				projectId,
				reference,
				partners: chosen,
				distance,
				plannedOnly,
				includeService
			});
			resultSource.clear();
			resultSource.addFeatures(
				format.readFeatures(
					{ type: 'FeatureCollection', features: result.features },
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

	function zoomTo(index: number) {
		const feature = resultSource.getFeatures()[index];
		const extent = feature?.getGeometry()?.getExtent();
		if (map && extent)
			map.getView().fit(extent, { maxZoom: 19, padding: [80, 80, 80, 420], duration: 400 });
	}

	function togglePartner(utility: Utility, checked: boolean) {
		partners = checked ? [...partners, utility] : partners.filter((p) => p !== utility);
	}
</script>

<svelte:head>
	<title>{m.nav_co_location()}</title>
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
				<IconArrowsJoin2 class="size-5" />{m.nav_co_location()}
			</h2>
			<p class="text-xs opacity-80">{m.coord_co_location_hint()}</p>

			<label class="label">
				<span class="text-xs font-semibold">{m.coord_reference()}</span>
				<select class="select" bind:value={reference}>
					{#each COORD_UTILITIES as utility (utility)}
						<option value={utility}>{utilityLabel(utility)}</option>
					{/each}
				</select>
			</label>

			<fieldset class="flex flex-wrap gap-x-3 gap-y-1">
				<legend class="mb-1 text-xs font-semibold">{m.coord_partners()}</legend>
				{#each otherUtilities as utility (utility)}
					<label class="flex items-center gap-1.5">
						<input
							type="checkbox"
							class="checkbox"
							checked={partners.includes(utility)}
							onchange={(e) => togglePartner(utility, e.currentTarget.checked)}
						/>
						<span
							class="inline-block size-2.5 rounded-full"
							style:background={UTILITY_COLORS[utility]}
						></span>
						{utilityLabel(utility)}
					</label>
				{/each}
			</fieldset>

			<label class="label">
				<span class="text-xs font-semibold">{m.coord_distance()}</span>
				<input class="input" type="number" min="0.1" max="50" step="0.5" bind:value={distance} />
			</label>
			<label class="flex items-center gap-2 text-xs">
				<input
					type="checkbox"
					class="checkbox"
					bind:checked={plannedOnly}
				/>{m.coord_planned_only()}
			</label>
			<label class="flex items-center gap-2 text-xs">
				<input
					type="checkbox"
					class="checkbox"
					bind:checked={includeService}
				/>{m.coord_include_service()}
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
				<div class="rounded-md bg-surface-200-800/60 p-3 space-y-2">
					<p class="text-xs font-semibold uppercase opacity-70">{m.coord_shared_total()}</p>
					<p class="text-lg font-semibold">{formatMeters(result.summary.any)}</p>
					<p class="text-xs">
						{m.coord_of_reference({
							total: Math.round(result.summary.reference_length).toLocaleString('de-DE'),
							percent
						})}
					</p>
					<ul class="space-y-1">
						{#each Object.entries(result.summary.partners) as [utility, info] (utility)}
							<li class="flex items-center justify-between gap-2">
								<span class="flex items-center gap-1.5">
									<span
										class="inline-block h-1.5 w-4 rounded"
										style:background={UTILITY_COLORS[utility as Utility]}
									></span>
									{m.coord_with({ utility: utilityLabel(utility) })}
								</span>
								<span class="font-mono text-xs">{formatMeters(info?.length ?? 0)}</span>
							</li>
						{/each}
					</ul>
				</div>

				<div class="grid grid-cols-2 gap-2">
					<label class="label">
						<span class="text-xs">{m.coord_cost_per_m()}</span>
						<input class="input" type="number" min="0" step="10" bind:value={costPerMeter} />
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_saving_percent()}</span>
						<input
							class="input"
							type="number"
							min="0"
							max="100"
							step="5"
							bind:value={savingPercent}
						/>
					</label>
				</div>
				<p class="flex justify-between font-semibold">
					<span>{m.coord_saving()}</span>
					<span
						>{jointSaving(result.summary.any, costPerMeter, savingPercent).toLocaleString('de-DE', {
							style: 'currency',
							currency: 'EUR',
							maximumFractionDigits: 0
						})}</span
					>
				</p>

				{#if result.features.length}
					<div>
						<p class="mb-1 text-xs font-semibold">{m.coord_top_sections()}</p>
						<ul class="max-h-40 overflow-y-auto text-xs divide-y divide-surface-200-800">
							{#each result.features.slice(0, 50) as feature, index (index)}
								<li>
									<button
										type="button"
										class="flex w-full justify-between gap-2 py-1 text-left hover:bg-surface-200-800"
										onclick={() => zoomTo(index)}
									>
										<span class="truncate">
											{feature.properties.label ?? '–'} · {utilityLabel(feature.properties.partner)}
										</span>
										<span class="font-mono">{formatMeters(feature.properties.length)}</span>
									</button>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
				{#if result.truncated}<p class="text-xs text-warning-600-400">{m.coord_truncated()}</p>{/if}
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
		width: 23rem;
		max-width: calc(100% - 2rem);
	}
</style>
