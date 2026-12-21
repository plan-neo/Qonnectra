<script lang="ts">
	import type { SewerMapContext } from '$lib/components/sewer/SewerMap.svelte';
	import type { SewerKind, SewerMode } from '$lib/remote/sewer/sewer-data';
	import type { Geometry } from 'ol/geom.js';
	import { onDestroy } from 'svelte';
	import { page } from '$app/state';
	import Collection from 'ol/Collection.js';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Draw from 'ol/interaction/Draw.js';
	import Modify from 'ol/interaction/Modify.js';
	import Snap from 'ol/interaction/Snap.js';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import SewerFeatureForm from '$lib/components/sewer/SewerFeatureForm.svelte';
	import SewerMap from '$lib/components/sewer/SewerMap.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { canEdit as canEditModel } from '$lib/utils/permissions';
	import { closeFeature, openFeature, queryFeature } from '$lib/utils/urlState';
	import { routeProjectId } from '$lib/context/project';
	import { SEWER_KINDS, SEWER_LINE_KINDS } from '$lib/remote/sewer/sewer-data';
	import {
		createSewerFeature,
		getSewerLookups,
		updateSewerFeature
	} from '$lib/remote/sewer/sewer.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';

	import SewerToolbar from './components/SewerToolbar.svelte';

	type Fields = Record<string, string | number | boolean | null | Record<string, unknown>>;

	const projectId = $derived(routeProjectId());
	const lookups = await getSewerLookups();
	const canEdit = $derived(canEditModel(page.data.user?.permissions, 'sewerpipe'));

	const feature = $derived(queryFeature(page.url, SEWER_KINDS));
	let drawerTitle = $state('');

	let mode = $state<SewerMode>('select');
	let system = $state('combined');
	let structureType = $state(String(lookups.structure_types[0]?.id ?? ''));
	let damageCode = $state('BAB');
	let editingGeometry = $state(false);
	let context = $state<SewerMapContext | null>(null);

	const format = new GeoJSON();
	let draw: Draw | null = null;
	let modify: Modify | null = null;
	const snaps: Snap[] = [];

	/** Kinds to reload after a change: sewers and manholes change the topology. */
	function touched(kind: SewerKind): SewerKind[] {
		return kind === 'pipe' || kind === 'manhole' ? ['pipe', kind] : [kind];
	}

	function geometryJson(geometry: Geometry): Record<string, unknown> {
		return format.writeGeometryObject(geometry) as unknown as Record<string, unknown>;
	}

	function clearInteractions() {
		const map = context?.map;
		if (!map) return;
		if (draw) map.removeInteraction(draw);
		if (modify) map.removeInteraction(modify);
		for (const snap of snaps) map.removeInteraction(snap);
		draw = null;
		modify = null;
		snaps.length = 0;
	}

	/** Snapping to every sewer layer, added last so it runs first. */
	function addSnapping() {
		if (!context) return;
		for (const layer of Object.values(context.layers)) {
			const snap = new Snap({ source: layer.getSource()!, pixelTolerance: 12 });
			context.map.addInteraction(snap);
			snaps.push(snap);
		}
	}

	/** Creates the drawn feature and opens it for its attributes. */
	async function createDrawn(kind: SewerKind, geometry: Geometry) {
		const fields: Fields = { project: Number(projectId), geometry: geometryJson(geometry) };
		if (kind === 'pipe' || kind === 'manhole' || kind === 'connection') fields.system = system;
		if (kind === 'structure') fields.structure_type = Number(structureType);
		if (kind === 'damage') fields.code = damageCode;
		try {
			const created = await createSewerFeature({ kind, fields });
			context?.refresh(touched(kind));
			await openFeature(kind, created.uuid);
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_sewer_save_failed()
			});
		}
	}

	/** Stores a moved or reshaped geometry. */
	async function saveGeometry(kind: SewerKind, uuid: string, geometry: Geometry) {
		try {
			await updateSewerFeature({ kind, uuid, fields: { geometry: geometryJson(geometry) } });
			context?.refresh(touched(kind));
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_sewer_save_failed()
			});
			context?.refresh([kind]);
		}
	}

	// Leaving geometry editing when another feature opens.
	$effect(() => {
		void feature;
		editingGeometry = false;
	});

	// Interactions of the current tool.
	$effect(() => {
		const currentMode = mode;
		const editing = editingGeometry;
		const target = feature;
		if (!context) return;
		clearInteractions();
		if (currentMode !== 'select') {
			draw = new Draw({
				type: SEWER_LINE_KINDS.includes(currentMode) ? 'LineString' : 'Point'
			});
			draw.on('drawend', (event) => {
				void createDrawn(currentMode, event.feature.getGeometry() as Geometry);
			});
			context.map.addInteraction(draw);
			addSnapping();
		} else if (editing && target) {
			const olFeature = context.findFeature(target.kind, target.id);
			if (olFeature) {
				modify = new Modify({ features: new Collection([olFeature]) });
				modify.on('modifyend', () => {
					void saveGeometry(target.kind, target.id, olFeature.getGeometry() as Geometry);
				});
				context.map.addInteraction(modify);
				addSnapping();
			}
		}
		return clearInteractions;
	});

	function handleClick(event: { pixel: number[] }, ctx: SewerMapContext) {
		if (mode !== 'select' || editingGeometry) return;
		const hit = ctx.featureAt(event.pixel);
		if (hit) void openFeature(hit.kind, hit.id);
		else void closeFeature();
	}

	function handleKey(event: KeyboardEvent) {
		if (event.key !== 'Escape') return;
		if (draw) draw.abortDrawing();
		if (mode !== 'select') mode = 'select';
		else editingGeometry = false;
	}

	onDestroy(clearInteractions);
</script>

<svelte:head>
	<title>{m.nav_sewer_planning()}</title>
</svelte:head>

<svelte:window onkeydown={handleKey} />

<div class="relative flex gap-4 h-full overflow-hidden">
	<div class="relative flex-1 h-full">
		<SewerMap
			{projectId}
			selected={feature}
			onready={(ctx) => (context = ctx)}
			onclick={handleClick}
		>
			<SewerToolbar bind:mode bind:system bind:structureType bind:damageCode {lookups} {canEdit} />
			{#if editingGeometry}
				<div class="edit-banner card preset-filled-warning-500 px-3 py-2 text-sm shadow-md">
					{m.sewer_hint_edit_geometry()}
					<button
						type="button"
						class="btn btn-sm preset-filled ml-2"
						onclick={() => (editingGeometry = false)}
					>
						{m.water_action_done()}
					</button>
				</div>
			{/if}
		</SewerMap>
	</div>

	<Drawer open={feature !== null} title={feature ? drawerTitle : ''} onclose={closeFeature}>
		{#if feature}
			{#key `${feature.kind}:${feature.id}`}
				<QueryBoundary>
					<SewerFeatureForm
						kind={feature.kind}
						uuid={feature.id}
						readonly={!canEdit}
						ontitle={(title) => (drawerTitle = title)}
						onsaved={() => context?.refresh([feature.kind])}
						ondeleted={() => {
							context?.refresh([feature.kind]);
							void closeFeature();
						}}
						oneditgeometry={canEdit
							? () => {
									mode = 'select';
									editingGeometry = true;
								}
							: undefined}
					/>
				</QueryBoundary>
			{/key}
		{/if}
	</Drawer>
</div>

<style>
	.edit-banner {
		position: absolute;
		bottom: 2.5rem;
		left: 50%;
		transform: translateX(-50%);
		z-index: 11;
	}
</style>
