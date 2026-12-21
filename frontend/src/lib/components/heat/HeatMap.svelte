<script module lang="ts">
	import type { HeatKind } from '$lib/remote/heat/heat-data';
	import type Feature from 'ol/Feature.js';
	import type { Geometry } from 'ol/geom.js';
	import type VectorLayer from 'ol/layer/Vector.js';
	import type OlMap from 'ol/Map.js';
	import type VectorSource from 'ol/source/Vector.js';

	/** What a heating page can do with the shared map. */
	export interface HeatMapContext {
		map: OlMap;
		layers: Record<HeatKind, VectorLayer<VectorSource>>;
		/** Reloads the given kinds (all when omitted). */
		refresh: (kinds?: readonly HeatKind[]) => void;
		/** The loaded feature of a kind and uuid, if in view. */
		findFeature: (kind: HeatKind, uuid: string) => Feature<Geometry> | null;
		/** The topmost heating feature under a pixel, optionally of one kind. */
		featureAt: (pixel: number[], onlyKind?: HeatKind) => { kind: HeatKind; id: string } | null;
	}
</script>

<script lang="ts">
	import type BaseLayer from 'ol/layer/Base.js';
	import type { Snippet } from 'svelte';
	import { onDestroy } from 'svelte';
	import { get } from 'svelte/store';
	import { PUBLIC_API_URL } from '$env/static/public';
	import { intersects } from 'ol/extent.js';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';

	import { m } from '$lib/paraglide/messages';

	import Map from '$lib/components/Map.svelte';
	import { createHeatLayer, heatSelectedStyle as selectedStyle } from '$lib/map/heat';
	import { completeHeatStyles } from '$lib/map/heatStyles';
	import { resolveInitialView } from '$lib/map/storedView';
	import { parseViewHash } from '$lib/map/viewHash';
	import { heatStyles } from '$lib/stores/store';
	import { globalToaster } from '$lib/stores/toaster';
	import { onProjectChange } from '$lib/context/project';
	import { createAddressLayer, createAddressTileSource } from '$lib/map';
	import { HEAT_KINDS } from '$lib/remote/heat/heat-data';
	import { getHeatFeature } from '$lib/remote/heat/heat.remote';

	import 'ol/ol.css';

	let {
		projectId,
		selected = null,
		extraLayers = [],
		onready = () => {},
		onclick = () => {},
		children
	}: {
		projectId: string;
		/** Feature to highlight (and to zoom to when out of view). */
		selected?: { kind: HeatKind; id: string } | null;
		/** Page-specific overlays, e.g. the shut-off result. */
		extraLayers?: BaseLayer[];
		onready?: (context: HeatMapContext) => void;
		onclick?: (event: { pixel: number[]; coordinate: number[] }, context: HeatMapContext) => void;
		/** Panels drawn over the map. */
		children?: Snippet;
	} = $props();

	const format = new GeoJSON();
	let lastError = 0;

	/** Shows a loading error once instead of once per layer request. */
	function loadError(message: string) {
		if (Date.now() - lastError < 5000) return;
		lastError = Date.now();
		globalToaster.error({ title: m.message_heat_load_failed(), description: message });
	}

	let styles = completeHeatStyles(get(heatStyles));
	// svelte-ignore state_referenced_locally
	let currentProject = projectId;

	const kindNames: Record<HeatKind, () => string> = {
		pipe: () => m.heat_layer_pipes(),
		fitting: () => m.heat_layer_fittings(),
		structure: () => m.heat_layer_structures(),
		substation: () => m.heat_layer_substations()
	};

	const heatLayers = Object.fromEntries(
		HEAT_KINDS.map((kind) => [
			kind,
			createHeatLayer(
				kind,
				kindNames[kind](),
				() => currentProject,
				() => styles,
				loadError
			)
		])
	) as Record<HeatKind, VectorLayer<VectorSource>>;

	// Restyle at once when the settings change (another tab or the settings page).
	const stopStyles = heatStyles.subscribe((value) => {
		styles = completeHeatStyles(value);
		for (const layer of Object.values(heatLayers)) layer.changed();
	});

	// svelte-ignore state_referenced_locally
	const addressLayer = createAddressLayer(
		createAddressTileSource(projectId, undefined, false),
		m.nav_address()
	);

	const selectionSource = new OlVectorSource();
	const selectionLayer = new OlVectorLayer({
		source: selectionSource,
		style: selectedStyle,
		zIndex: 40,
		properties: { layerId: 'heat-selection-layer' }
	});

	// svelte-ignore state_referenced_locally
	const layers = [addressLayer, ...Object.values(heatLayers), ...extraLayers, selectionLayer];

	let context = $state<HeatMapContext | null>(null);

	function refresh(kinds: readonly HeatKind[] = HEAT_KINDS) {
		for (const kind of kinds) heatLayers[kind].getSource()?.refresh();
	}

	function findFeature(kind: HeatKind, uuid: string): Feature<Geometry> | null {
		return (heatLayers[kind].getSource()?.getFeatureById(uuid) as Feature<Geometry>) ?? null;
	}

	/** Shows the highlight of the selected feature; loads it when not in view. */
	async function showSelection(map: OlMap, target: { kind: HeatKind; id: string } | null) {
		selectionSource.clear();
		if (!target) return;
		const loaded = findFeature(target.kind, target.id);
		if (loaded) {
			selectionSource.addFeature(loaded.clone());
			return;
		}
		try {
			const record = await getHeatFeature({ kind: target.kind, uuid: target.id });
			const feature = format.readFeature({
				type: 'Feature',
				geometry: record.geometry,
				properties: {}
			}) as Feature<Geometry>;
			selectionSource.addFeature(feature);
			const extent = feature.getGeometry()!.getExtent();
			// Only move the map when the feature is out of view (e.g. opened from the table).
			const view = map.getView();
			if (!intersects(view.calculateExtent(map.getSize()), extent)) {
				view.fit(extent, { maxZoom: 19, padding: [80, 80, 80, 80], duration: 400 });
			}
		} catch {
			/* deleted or not visible: nothing to highlight */
		}
	}

	$effect(() => {
		const target = selected;
		if (context) void showSelection(context.map, target);
	});

	/**
	 * Zooms to the project's heating network on a first visit only: a view in
	 * the URL or the project's remembered view (also set on the fibre map)
	 * always wins, so switching utilities keeps the map section.
	 */
	async function fitProject(map: OlMap) {
		if (resolveInitialView({ hashView: parseViewHash(location.hash), projectId: currentProject }))
			return;
		try {
			const response = await fetch(
				`${PUBLIC_API_URL}heat/extent/?project=${encodeURIComponent(currentProject)}`,
				{ credentials: 'include' }
			);
			const { extent } = (await response.json()) as { extent: number[] | null };
			if (extent) map.getView().fit(extent, { padding: [60, 60, 60, 60], maxZoom: 18 });
		} catch {
			/* keep the default view */
		}
	}

	function handleClick(event: { pixel: number[]; coordinate: number[] }) {
		if (context) onclick(event, context);
	}

	function handleReady({ map }: { map: OlMap }) {
		context = {
			map,
			layers: heatLayers,
			refresh,
			findFeature,
			featureAt: (pixel, onlyKind) => {
				let hit: { kind: HeatKind; id: string } | null = null;
				map.forEachFeatureAtPixel(
					pixel,
					(feature, layer) => {
						const kind = layer?.get('heatKind') as HeatKind | undefined;
						if (!kind || (onlyKind && kind !== onlyKind)) return false;
						hit = { kind, id: String(feature.getId()) };
						return true;
					},
					{ hitTolerance: 6 }
				);
				return hit;
			}
		};
		map.on('singleclick', handleClick);
		void fitProject(map);
		onready(context);
	}

	onProjectChange((next) => {
		currentProject = next;
		refresh();
		addressLayer.setSource(createAddressTileSource(next, undefined, false));
	});

	onDestroy(() => {
		stopStyles();
		context?.map.un('singleclick', handleClick);
	});
</script>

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
	{@render children?.()}
</div>
