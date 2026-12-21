<script lang="ts">
	import type {
		MapInteractionManager,
		SearchPanelRef
	} from '$lib/classes/MapInteractionManager.svelte';
	import type { MapPopupManager } from '$lib/classes/MapPopupManager.svelte';
	import type { MapSelectionManager } from '$lib/classes/MapSelectionManager.svelte';
	import type { MapState } from '$lib/classes/MapState.svelte';
	import type OlMap from 'ol/Map.js';
	import type MapBrowserEvent from 'ol/MapBrowserEvent.js';
	import { getContext, onMount } from 'svelte';
	import { get } from 'svelte/store';
	import { page } from '$app/state';
	import { IconAdjustmentsHorizontal, IconBaselineDensityMedium } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import Map from '$lib/components/Map.svelte';
	import MapHint from '$lib/components/MapHint.svelte';
	import MultiLineSettingsPanel from '$lib/components/MultiLineSettingsPanel.svelte';
	import { MAP_FEATURE_KINDS } from '$lib/map/featureDetails';
	import { syncLayerStyles } from '$lib/map/layerStyleSync';
	import {
		completeMultiLineSettings,
		conduitLineAtPixel,
		createMultiLineLayer,
		MULTI_LINE_MIN_ZOOM,
		setMultiLineEnabled,
		setMultiLineSettings,
		setSelectedConduit
	} from '$lib/map/multiLine';
	import { syncGlobalView, syncMapProject } from '$lib/map/projectScopeSync';
	import { selectUrlFeature } from '$lib/map/urlFeatureSelection';
	import {
		globalMapView,
		multiLineSettings,
		nodeTypeStyles,
		trenchColorSelected
	} from '$lib/stores/store';
	import { featureParam, onFeatureChange, queryFeature, setQuery } from '$lib/utils/urlState';
	import { onProjectChange, routeProjectId } from '$lib/context/project';
	import { getLayerStyleAttributes } from '$lib/remote/map/layers.remote';

	import 'ol/ol.css';

	let { alias }: { alias: Record<string, string> } = $props();

	const { mapState, selectionManager, popupManager, interactionManager } = getContext<{
		mapState: MapState;
		selectionManager: MapSelectionManager;
		popupManager: MapPopupManager;
		interactionManager: MapInteractionManager;
	}>('mapManagers');

	let mapRef: ReturnType<typeof Map> | null = null;

	// The search panel mounts after the map is ready, so its highlight layer is
	// looked up at the moment a highlight has to be cleared.
	const searchPanel: SearchPanelRef = {
		getHighlightLayer: () =>
			(mapRef?.getSearchPanelRef() as SearchPanelRef | undefined)?.getHighlightLayer?.()
	};

	// Multi-line display: one line per conduit instead of one per trench.
	let multiLineEnabled = $state(false);
	let multiLineMap = $state<OlMap | null>(null);
	const multiLineLayer = createMultiLineLayer(() =>
		mapState.isGlobalView ? null : mapState.selectedProject || null
	);

	let multiLineSettingsOpen = $state(false);

	// Line width and spacing come from the settings (also adjustable here).
	$effect(() => {
		setMultiLineSettings(multiLineLayer, completeMultiLineSettings($multiLineSettings));
	});

	/** Switches the multi-line display on or off and zooms in far enough to see it. */
	function toggleMultiLine() {
		multiLineEnabled = !multiLineEnabled;
		if (!multiLineEnabled) multiLineSettingsOpen = false;
		if (!multiLineMap) return;
		setMultiLineEnabled(multiLineMap, multiLineLayer, multiLineEnabled);
		const view = multiLineMap.getView();
		if (multiLineEnabled && (view.getZoom() ?? 0) < MULTI_LINE_MIN_ZOOM) {
			view.animate({ zoom: MULTI_LINE_MIN_ZOOM, duration: 400 });
		}
	}

	// Reload the conduit lines when the project or the global view changes.
	$effect(() => {
		void mapState.selectedProject;
		void mapState.isGlobalView;
		multiLineLayer.getSource()?.refresh();
	});

	const drawerOpen = $derived(queryFeature(page.url, MAP_FEATURE_KINDS) !== null);

	// The conduit clicked in the multi-line display stays highlighted while
	// its trench is open in the drawer.
	$effect(() => {
		const conduit = drawerOpen ? page.url.searchParams.get('conduit') : null;
		setSelectedConduit(multiLineLayer, conduit);
	});

	/**
	 * A click on a conduit line of the multi-line display opens its trench on
	 * the conduit tab with that conduit unfolded, like a click on the trench in
	 * the single-line display. Other clicks go on to the map interactions.
	 * @param event - Map click event.
	 */
	function handleMultiLineClick(event: MapBrowserEvent) {
		if (!multiLineEnabled || !multiLineMap) return;
		const hit = conduitLineAtPixel(multiLineMap, multiLineLayer, event.pixel);
		if (!hit) return;
		event.stopPropagation();
		// Selected before the URL changes, so the URL sync treats it as a
		// map click and leaves the view where it is (no zoom to the trench).
		selectionManager.selectMultipleFeatures([hit.trenchUuid]);
		const isOpen = page.url.searchParams.has('feature');
		void setQuery(
			{
				feature: featureParam('trench', hit.trenchUuid),
				tab: 'conduits',
				conduit: hit.conduitUuid
			},
			{ push: !isOpen }
		);
	}

	/**
	 * Mirrors the feature named in the URL onto the map selection. The URL
	 * is the source: a click already selected its feature, a shared link or
	 * the back button selects (and zooms to) the feature now.
	 */
	function followUrlFeature() {
		const { srid, proj4Def } = page.data;
		void selectUrlFeature({
			map: mapState.olMap,
			selectionManager,
			feature: queryFeature(page.url, MAP_FEATURE_KINDS),
			hash: page.url.hash,
			lookupProjectId: get(globalMapView) ? '' : routeProjectId(),
			storage: srid && proj4Def ? { srid, proj4Def } : null
		});
	}

	onFeatureChange(followUrlFeature);

	/**
	 * Initializes selection layers, popup overlay, and interaction handlers
	 * when the map is ready, then applies the feature the URL already names.
	 * @param detail - Map ready event with the OpenLayers map instance
	 */
	function handleMapReady({ map }: { map: OlMap }) {
		mapState.initializeSelectionLayers(
			map,
			() => selectionManager.getSelectionStore(),
			() => get(nodeTypeStyles)
		);

		mapState
			.getSelectionLayers()
			.forEach((layer) => selectionManager.registerSelectionLayer(layer));

		multiLineMap = map;
		setMultiLineEnabled(map, multiLineLayer, multiLineEnabled);
		// Registered before the map interactions, so a conduit hit can stop them.
		map.on('click', handleMultiLineClick);
		popupManager.initialize(map);
		interactionManager.initialize(map, mapState.getLayerReferences(), searchPanel);
		followUrlFeature();
	}

	onProjectChange((projectId) =>
		syncMapProject(mapState, projectId, () => selectionManager.clearSelection())
	);

	onMount(() => {
		const stopStyleSync = syncLayerStyles(mapState);
		const stopGlobalViewSync = syncGlobalView(mapState);
		mapState.refreshTileSources();

		return () => {
			stopStyleSync();
			stopGlobalViewSync();
		};
	});

	const attributes = $derived(await getLayerStyleAttributes());
</script>

<div class="map-wrapper border-2 rounded-lg border-surface-200-800 h-full w-full">
	<Map
		className="rounded-lg overflow-hidden"
		layers={mapState.getLayers()}
		nodeTypes={attributes.nodeTypes}
		surfaces={attributes.surfaces}
		constructionTypes={attributes.constructionTypes}
		areaTypes={attributes.areaTypes}
		projectId={mapState.selectedProject}
		viewInUrl={true}
		onready={handleMapReady}
		searchPanelProps={{ trenchColorSelected: $trenchColorSelected, alias }}
		bind:this={mapRef}
	/>
	{#if multiLineEnabled && multiLineSettingsOpen}
		<div
			class="multi-line-settings card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-4 w-80"
		>
			<MultiLineSettingsPanel />
		</div>
	{/if}
	{#if multiLineEnabled}
		<button
			type="button"
			class="multi-line-settings-toggle btn btn-sm btn-icon shadow-md {multiLineSettingsOpen
				? 'preset-filled-primary-500'
				: 'preset-filled-surface-50-950 border border-surface-200-800'}"
			aria-pressed={multiLineSettingsOpen}
			aria-label={m.tooltip_multi_line_settings()}
			title={m.tooltip_multi_line_settings()}
			onclick={() => (multiLineSettingsOpen = !multiLineSettingsOpen)}
		>
			<IconAdjustmentsHorizontal size={18} />
		</button>
	{/if}
	<button
		type="button"
		class="multi-line-toggle btn btn-sm shadow-md {multiLineEnabled
			? 'preset-filled-primary-500'
			: 'preset-filled-surface-50-950 border border-surface-200-800'}"
		aria-pressed={multiLineEnabled}
		title={multiLineEnabled ? m.tooltip_multi_line_off() : m.tooltip_multi_line_on()}
		onclick={toggleMultiLine}
	>
		<IconBaselineDensityMedium size={18} />
		<span>{m.label_multi_line()}</span>
	</button>
	<div id="popup" class="ol-popup bg-primary-500 rounded-lg border-2 border-primary-600">
		<!-- svelte-ignore a11y_invalid_attribute -->
		<a href="#" id="popup-closer" class="ol-popup-closer" aria-label="Close popup"></a>
		<div id="popup-content"></div>
	</div>
</div>
<MapHint message={m.message_map_hint_map_infos()} visible={!drawerOpen} />

<style>
	.map-wrapper {
		position: relative;
	}

	.multi-line-toggle {
		position: absolute;
		right: 1rem;
		bottom: 2.5rem;
		z-index: 10;
	}

	.multi-line-settings-toggle {
		position: absolute;
		right: 9rem;
		bottom: 2.5rem;
		z-index: 10;
	}

	.multi-line-settings {
		position: absolute;
		right: 1rem;
		bottom: 5rem;
		z-index: 10;
	}

	.ol-popup {
		position: absolute;
		padding: 8px;
		transform: translate(-50%, -100%);
		pointer-events: auto;
		min-width: 180px;
		z-index: 10;
	}
	.ol-popup-closer {
		position: absolute;
		top: 4px;
		right: 8px;
		text-decoration: none;
		font-weight: bold;
		cursor: pointer;
		color: #fff;
	}

	#popup-content {
		padding: 5px;
		color: #fff;
		max-height: 200px;
		overflow-y: auto;
	}
</style>
