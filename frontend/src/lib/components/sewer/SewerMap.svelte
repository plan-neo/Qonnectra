<script module lang="ts">
	import type { SewerKind } from '$lib/remote/sewer/sewer-data';
	import type Feature from 'ol/Feature.js';
	import type { Geometry } from 'ol/geom.js';
	import type VectorLayer from 'ol/layer/Vector.js';
	import type OlMap from 'ol/Map.js';
	import type VectorSource from 'ol/source/Vector.js';

	/** What a sewer page can do with the shared map. */
	export interface SewerMapContext {
		map: OlMap;
		layers: Record<SewerKind, VectorLayer<VectorSource>>;
		/** Reloads the given kinds (all when omitted). */
		refresh: (kinds?: readonly SewerKind[]) => void;
		/** The loaded feature of a kind and uuid, if in view. */
		findFeature: (kind: SewerKind, uuid: string) => Feature<Geometry> | null;
		/** The topmost sewer feature under a pixel, optionally of one kind. */
		featureAt: (pixel: number[], onlyKind?: SewerKind) => { kind: SewerKind; id: string } | null;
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
	import { createSewerLayer, sewerSelectedStyle as selectedStyle } from '$lib/map/sewer';
	import { completeSewerStyles } from '$lib/map/sewerStyles';
	import { resolveInitialView } from '$lib/map/storedView';
	import { parseViewHash } from '$lib/map/viewHash';
	import { sewerStyles } from '$lib/stores/store';
	import { globalToaster } from '$lib/stores/toaster';
	import { onProjectChange } from '$lib/context/project';
	import { createAddressLayer, createAddressTileSource } from '$lib/map';
	import { SEWER_KINDS } from '$lib/remote/sewer/sewer-data';
	import { getSewerFeature } from '$lib/remote/sewer/sewer.remote';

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
		selected?: { kind: SewerKind; id: string } | null;
		/** Page-specific overlays, e.g. the shut-off result. */
		extraLayers?: BaseLayer[];
		onready?: (context: SewerMapContext) => void;
		onclick?: (event: { pixel: number[]; coordinate: number[] }, context: SewerMapContext) => void;
		/** Panels drawn over the map. */
		children?: Snippet;
	} = $props();

	const format = new GeoJSON();
	let lastError = 0;

	/** Shows a loading error once instead of once per layer request. */
	function loadError(message: string) {
		if (Date.now() - lastError < 5000) return;
		lastError = Date.now();
		globalToaster.error({ title: m.message_sewer_load_failed(), description: message });
	}

	let styles = completeSewerStyles(get(sewerStyles));
	// svelte-ignore state_referenced_locally
	let currentProject = projectId;

	const kindNames: Record<SewerKind, () => string> = {
		pipe: () => m.sewer_layer_pipes(),
		manhole: () => m.sewer_layer_manholes(),
		connection: () => m.sewer_layer_connections(),
		structure: () => m.sewer_layer_structures(),
		damage: () => m.sewer_layer_damages()
	};

	const sewerLayers = Object.fromEntries(
		SEWER_KINDS.map((kind) => [
			kind,
			createSewerLayer(
				kind,
				kindNames[kind](),
				() => currentProject,
				() => styles,
				loadError
			)
		])
	) as Record<SewerKind, VectorLayer<VectorSource>>;

	// Restyle at once when the settings change (another tab or the settings page).
	const stopStyles = sewerStyles.subscribe((value) => {
		styles = completeSewerStyles(value);
		for (const layer of Object.values(sewerLayers)) layer.changed();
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
		properties: { layerId: 'sewer-selection-layer' }
	});

	// svelte-ignore state_referenced_locally
	const layers = [addressLayer, ...Object.values(sewerLayers), ...extraLayers, selectionLayer];

	let context = $state<SewerMapContext | null>(null);

	function refresh(kinds: readonly SewerKind[] = SEWER_KINDS) {
		for (const kind of kinds) sewerLayers[kind].getSource()?.refresh();
	}

	function findFeature(kind: SewerKind, uuid: string): Feature<Geometry> | null {
		return (sewerLayers[kind].getSource()?.getFeatureById(uuid) as Feature<Geometry>) ?? null;
	}

	/** Shows the highlight of the selected feature; loads it when not in view. */
	async function showSelection(map: OlMap, target: { kind: SewerKind; id: string } | null) {
		selectionSource.clear();
		if (!target) return;
		const loaded = findFeature(target.kind, target.id);
		if (loaded) {
			selectionSource.addFeature(loaded.clone());
			return;
		}
		try {
			const record = await getSewerFeature({ kind: target.kind, uuid: target.id });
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
	 * Zooms to the project's sewer network on a first visit only: a view in
	 * the URL or the project's remembered view (also set on the fibre map)
	 * always wins, so switching utilities keeps the map section.
	 */
	async function fitProject(map: OlMap) {
		if (resolveInitialView({ hashView: parseViewHash(location.hash), projectId: currentProject }))
			return;
		try {
			const response = await fetch(
				`${PUBLIC_API_URL}sewer/extent/?project=${encodeURIComponent(currentProject)}`,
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
			layers: sewerLayers,
			refresh,
			findFeature,
			featureAt: (pixel, onlyKind) => {
				let hit: { kind: SewerKind; id: string } | null = null;
				map.forEachFeatureAtPixel(
					pixel,
					(feature, layer) => {
						const kind = layer?.get('sewerKind') as SewerKind | undefined;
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
