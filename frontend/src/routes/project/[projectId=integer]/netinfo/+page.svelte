<script lang="ts">
	import type { ExportNetwork } from '$lib/netinfo/networkExport';
	import type BaseLayer from 'ol/layer/Base.js';
	import type OlMap from 'ol/Map.js';
	import { onDestroy } from 'svelte';
	import { get } from 'svelte/store';
	import { page } from '$app/state';
	import { IconMapDown, IconPolygon, IconRefresh, IconWorldDownload } from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Draw from 'ol/interaction/Draw.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { getArea } from 'ol/sphere.js';
	import { Fill, Stroke, Style } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import Map from '$lib/components/Map.svelte';
	import { createHeatLayer } from '$lib/map/heat';
	import { completeHeatStyles } from '$lib/map/heatStyles';
	import { createTrenchLayer } from '$lib/map/layers';
	import { createSewerLayer } from '$lib/map/sewer';
	import { completeSewerStyles } from '$lib/map/sewerStyles';
	import { createTrenchTileSource } from '$lib/map/tileSources';
	import { createWaterLayer } from '$lib/map/water';
	import { completeWaterStyles } from '$lib/map/waterStyles';
	import { heatStyles, sewerStyles, waterStyles } from '$lib/stores/store';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import { createAddressLayer, createAddressTileSource } from '$lib/map';
	import {
		downloadNetworkExport,
		EXPORT_NETWORKS,
		networkLabel,
		parseNetworks
	} from '$lib/netinfo/networkExport';

	import 'ol/ol.css';

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const initialProject = projectId;

	let selected = $state<ExportNetwork[]>(parseNetworks(page.url.searchParams.get('networks')));
	let polygon = $state<Record<string, unknown> | null>(null);
	let areaHa = $state(0);
	let drawing = $state(true);
	let busy = $state(false);
	let map: OlMap | null = null;
	let draw: Draw | null = null;

	const format = new GeoJSON();
	const areaSource = new OlVectorSource();
	const areaLayer = new OlVectorLayer({
		source: areaSource,
		zIndex: 50,
		style: new Style({
			stroke: new Stroke({ color: '#dc2626', width: 3, lineDash: [10, 6] }),
			fill: new Fill({ color: 'rgba(220, 38, 38, 0.08)' })
		}),
		properties: { layerId: 'netinfo-area-layer' }
	});

	const noError = () => {};
	// One layer per network so the user sees what will be exported.
	const networkLayers: Record<ExportNetwork, BaseLayer> = {
		fiber: createTrenchLayer(createTrenchTileSource(initialProject, undefined), m.utility_fiber()),
		water: createWaterLayer(
			'pipe',
			m.utility_water(),
			() => initialProject,
			() => completeWaterStyles(get(waterStyles)),
			noError
		),
		sewer: createSewerLayer(
			'pipe',
			m.utility_sewer(),
			() => initialProject,
			() => completeSewerStyles(get(sewerStyles)),
			noError
		),
		heat: createHeatLayer(
			'pipe',
			m.utility_heat(),
			() => initialProject,
			() => completeHeatStyles(get(heatStyles)),
			noError
		)
	};
	const addressLayer = createAddressLayer(
		createAddressTileSource(initialProject, undefined, false),
		m.nav_address()
	);
	const layers = [addressLayer, ...Object.values(networkLayers), areaLayer];

	// Show only the chosen networks.
	$effect(() => {
		for (const network of EXPORT_NETWORKS) {
			networkLayers[network].setVisible(selected.includes(network));
		}
	});

	function startDrawing() {
		if (!map) return;
		if (draw) map.removeInteraction(draw);
		areaSource.clear();
		polygon = null;
		drawing = true;
		draw = new Draw({ source: areaSource, type: 'Polygon' });
		draw.on('drawend', (event) => {
			const geometry = event.feature.getGeometry()!;
			polygon = format.writeGeometryObject(geometry) as unknown as Record<string, unknown>;
			areaHa = getArea(geometry) / 10_000;
			drawing = false;
			if (map && draw) map.removeInteraction(draw);
			draw = null;
		});
		map.addInteraction(draw);
	}

	function handleReady({ map: ready }: { map: OlMap }) {
		map = ready;
		startDrawing();
	}

	function toggle(network: ExportNetwork, checked: boolean) {
		selected = EXPORT_NETWORKS.filter((n) => (n === network ? checked : selected.includes(n)));
	}

	async function exportNow(withPolygon: boolean) {
		busy = true;
		try {
			const filename = await downloadNetworkExport({
				projectId,
				networks: selected,
				polygon: withPolygon ? polygon : null
			});
			globalToaster.success({ title: m.netinfo_done(), description: filename });
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.netinfo_failed()
			});
		} finally {
			busy = false;
		}
	}

	function handleKey(event: KeyboardEvent) {
		if (event.key === 'Escape' && draw) draw.abortDrawing();
	}

	onDestroy(() => {
		if (map && draw) map.removeInteraction(draw);
	});
</script>

<svelte:head>
	<title>{m.netinfo_title()}</title>
</svelte:head>

<svelte:window onkeydown={handleKey} />

<div class="relative h-full">
	<div class="relative h-full w-full border-2 rounded-lg border-surface-200-800 overflow-hidden">
		<Map
			className="rounded-lg overflow-hidden"
			{layers}
			{projectId}
			viewInUrl={true}
			showSearchPanel={false}
			showOpacitySlider={false}
			onready={handleReady}
		/>

		<div
			class="netinfo-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-4 space-y-4 text-sm"
		>
			<h2 class="flex items-center gap-2 text-base font-semibold">
				<IconMapDown class="size-5" />{m.netinfo_title()}
			</h2>

			<fieldset class="flex flex-wrap gap-x-4 gap-y-1">
				<legend class="mb-1 font-semibold">{m.netinfo_networks()}</legend>
				{#each EXPORT_NETWORKS as network (network)}
					<label class="flex items-center gap-1.5">
						<input
							type="checkbox"
							class="checkbox"
							checked={selected.includes(network)}
							onchange={(e) => toggle(network, e.currentTarget.checked)}
						/>
						{networkLabel(network)}
					</label>
				{/each}
			</fieldset>

			<div class="rounded-md bg-surface-200-800/60 p-3">
				{#if drawing}
					<p class="flex items-start gap-2">
						<IconPolygon class="size-5 shrink-0 text-error-500" />
						<span>{m.netinfo_draw_hint()}</span>
					</p>
				{:else}
					<p class="font-medium">
						{m.netinfo_area_chosen({
							area: areaHa.toLocaleString('de-DE', { maximumFractionDigits: 1 })
						})}
					</p>
				{/if}
			</div>

			<div class="flex flex-col gap-2">
				<button
					type="button"
					class="btn preset-filled-primary-500"
					disabled={!polygon || busy || selected.length === 0}
					onclick={() => exportNow(true)}
				>
					<IconMapDown class="size-4" />
					{busy ? m.netinfo_working() : m.netinfo_export_area()}
				</button>
				<div class="flex gap-2">
					<button
						type="button"
						class="btn preset-tonal flex-1"
						disabled={busy}
						onclick={startDrawing}
					>
						<IconRefresh class="size-4" />{m.netinfo_redraw()}
					</button>
					<button
						type="button"
						class="btn preset-tonal flex-1"
						disabled={busy || selected.length === 0}
						onclick={() => exportNow(false)}
					>
						<IconWorldDownload class="size-4" />{m.netinfo_mode_full()}
					</button>
				</div>
			</div>
			<p class="text-xs opacity-70">{m.netinfo_format_hint()}</p>
		</div>
	</div>
</div>

<style>
	.netinfo-panel {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		width: 22rem;
		max-width: calc(100% - 2rem);
	}
</style>
