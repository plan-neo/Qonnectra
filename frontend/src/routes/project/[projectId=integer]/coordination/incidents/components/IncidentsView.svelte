<script lang="ts">
	import type { Utility } from '$lib/config/utility';
	import type {
		Incident,
		IncidentPriority,
		IncidentStatus
	} from '$lib/coordination/coordination-data';
	import type OlMap from 'ol/Map.js';
	import type MapBrowserEvent from 'ol/MapBrowserEvent.js';
	import { onDestroy } from 'svelte';
	import { IconAlertCircle, IconArrowLeft, IconPlus, IconSend } from '@tabler/icons-svelte';
	import Feature from 'ol/Feature.js';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Point from 'ol/geom/Point.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { Circle as CircleStyle, Fill, Stroke, Style, Text } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import NetworkToggles from '$lib/components/coordination/NetworkToggles.svelte';
	import Map from '$lib/components/Map.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import {
		COORD_UTILITIES,
		INCIDENT_PRIORITIES,
		INCIDENT_STATUSES,
		incidentStatusLabel,
		PRIORITY_COLORS,
		priorityLabel,
		UTILITY_COLORS,
		utilityLabel
	} from '$lib/coordination/coordination-data';
	import { createNetworkLayers } from '$lib/coordination/networkLayers';
	import {
		addIncidentEvent,
		getIncidentCategories,
		getIncidents,
		saveIncident
	} from '$lib/remote/coordination/coordination.remote';

	import 'ol/ol.css';

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const networkLayers = createNetworkLayers(projectId);

	const incidents = $derived(await getIncidents(projectId));
	const categories = $derived(await getIncidentCategories());

	interface Draft {
		utility: Utility;
		category: string;
		priority: IncidentPriority;
		title: string;
		description: string;
		address: string;
		geometry: Record<string, unknown> | null;
	}

	let visible = $state<Utility[]>([...COORD_UTILITIES]);
	let onlyOpen = $state(true);
	let utilityFilter = $state<Utility | ''>('');
	let selectedId = $state<string | null>(null);
	let draft = $state<Draft | null>(null);
	let picking = $state(false);
	let saving = $state(false);
	let comment = $state('');
	let nextStatus = $state<IncidentStatus | ''>('');
	let map: OlMap | null = null;

	const isOpen = (incident: Incident) =>
		incident.status === 'new' || incident.status === 'in_progress';
	const shown = $derived(
		incidents.filter(
			(incident) =>
				(!onlyOpen || isOpen(incident)) && (!utilityFilter || incident.utility === utilityFilter)
		)
	);
	const selected = $derived(incidents.find((incident) => incident.uuid === selectedId) ?? null);

	const format = new GeoJSON();
	const source = new OlVectorSource();
	const draftSource = new OlVectorSource();
	const layer = new OlVectorLayer({
		source,
		zIndex: 70,
		style: (feature) => {
			const priority = feature.get('priority') as IncidentPriority;
			const open = feature.get('open') as boolean;
			const isSelected = feature.getId() === selectedId;
			return new Style({
				image: new CircleStyle({
					radius: isSelected ? 11 : 8,
					fill: new Fill({ color: open ? PRIORITY_COLORS[priority] : '#9ca3af' }),
					stroke: new Stroke({
						color: UTILITY_COLORS[feature.get('utility') as Utility],
						width: isSelected ? 4 : 3
					})
				}),
				text: new Text({
					text: '!',
					font: 'bold 12px sans-serif',
					fill: new Fill({ color: '#fff' })
				})
			});
		},
		properties: { layerId: 'incidents-layer' }
	});
	const draftLayer = new OlVectorLayer({
		source: draftSource,
		zIndex: 71,
		style: new Style({
			image: new CircleStyle({
				radius: 9,
				fill: new Fill({ color: 'rgba(220,38,38,0.4)' }),
				stroke: new Stroke({ color: '#dc2626', width: 3 })
			})
		})
	});
	const layers = [...Object.values(networkLayers), layer, draftLayer];

	$effect(() => {
		for (const utility of COORD_UTILITIES)
			networkLayers[utility].setVisible(visible.includes(utility));
	});

	$effect(() => {
		source.clear();
		for (const incident of shown) {
			const feature = format.readFeature(
				{
					type: 'Feature',
					geometry: incident.geometry,
					properties: {
						priority: incident.priority,
						utility: incident.utility,
						open: isOpen(incident)
					}
				},
				{ dataProjection: 'EPSG:3857', featureProjection: 'EPSG:3857' }
			);
			if (Array.isArray(feature)) continue;
			feature.setId(incident.uuid);
			source.addFeature(feature);
		}
	});
	$effect(() => {
		void selectedId;
		layer.changed();
	});

	function handleClick(event: MapBrowserEvent) {
		if (!map) return;
		if (picking && draft) {
			const point = new Point(event.coordinate);
			draftSource.clear();
			draftSource.addFeature(new Feature(point));
			draft.geometry = format.writeGeometryObject(point) as unknown as Record<string, unknown>;
			picking = false;
			return;
		}
		const hit = map.forEachFeatureAtPixel(event.pixel, (feature) => feature, {
			layerFilter: (candidate) => candidate === layer,
			hitTolerance: 4
		});
		if (hit) select(String(hit.getId()), false);
	}

	function handleReady({ map: ready }: { map: OlMap }) {
		map = ready;
		map.on('click', handleClick);
	}

	function select(uuid: string, zoom = true) {
		selectedId = uuid;
		comment = '';
		nextStatus = '';
		const extent = source.getFeatureById(uuid)?.getGeometry()?.getExtent();
		if (zoom && map && extent) {
			map.getView().fit(extent, { maxZoom: 19, padding: [80, 80, 80, 440], duration: 400 });
		}
	}

	function newIncident() {
		selectedId = null;
		draft = {
			utility: 'water',
			category: categories.water?.[0] ?? '',
			priority: 'medium',
			title: '',
			description: '',
			address: '',
			geometry: null
		};
		draftSource.clear();
		picking = true;
	}

	function cancel() {
		draft = null;
		picking = false;
		draftSource.clear();
	}

	async function save() {
		if (!draft?.geometry) return;
		saving = true;
		try {
			const saved = await saveIncident({
				...draft,
				geometry: draft.geometry,
				project: Number(projectId)
			});
			globalToaster.success({ title: m.coord_saved(), description: saved.title });
			cancel();
			await getIncidents(projectId).refresh();
			select(saved.uuid, false);
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			saving = false;
		}
	}

	async function addEntry() {
		if (!selected) return;
		saving = true;
		try {
			await addIncidentEvent({
				uuid: selected.uuid,
				text: comment,
				status: nextStatus || undefined
			});
			comment = '';
			nextStatus = '';
			await getIncidents(projectId).refresh();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			saving = false;
		}
	}

	function formatDate(iso: string): string {
		return new Date(iso).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' });
	}

	onDestroy(() => map?.un('click', handleClick));
</script>

<svelte:head>
	<title>{m.nav_incidents()}</title>
</svelte:head>

<div class="relative h-full">
	<div
		class="relative h-full w-full border-2 rounded-lg border-surface-200-800 overflow-hidden {picking
			? 'cursor-crosshair'
			: ''}"
	>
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
			class="coord-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-4 space-y-3 text-sm"
		>
			<h2 class="flex items-center gap-2 text-base font-semibold">
				<IconAlertCircle class="size-5" />{m.nav_incidents()}
			</h2>

			{#if draft}
				<form
					class="space-y-2"
					onsubmit={(e) => {
						e.preventDefault();
						void save();
					}}
				>
					<p class="rounded-md bg-surface-200-800/60 p-2 text-xs">
						{#if picking || !draft.geometry}
							{m.coord_click_location()}
						{:else}
							<button
								type="button"
								class="btn btn-sm preset-tonal w-full"
								onclick={() => (picking = true)}
							>
								{m.coord_click_location()}
							</button>
						{/if}
					</p>
					<div class="grid grid-cols-2 gap-2">
						<label class="label">
							<span class="text-xs">{m.coord_utilities()}</span>
							<select
								class="select"
								bind:value={draft.utility}
								onchange={() => draft && (draft.category = categories[draft.utility]?.[0] ?? '')}
							>
								{#each COORD_UTILITIES as utility (utility)}
									<option value={utility}>{utilityLabel(utility)}</option>
								{/each}
							</select>
						</label>
						<label class="label">
							<span class="text-xs">{m.coord_priority()}</span>
							<select class="select" bind:value={draft.priority}>
								{#each INCIDENT_PRIORITIES as priority (priority)}
									<option value={priority}>{priorityLabel(priority)}</option>
								{/each}
							</select>
						</label>
					</div>
					<label class="label">
						<span class="text-xs">{m.coord_category()}</span>
						<select class="select" bind:value={draft.category}>
							{#each categories[draft.utility] ?? [] as category (category)}
								<option value={category}>{category}</option>
							{/each}
						</select>
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_title()}</span>
						<input class="input" required bind:value={draft.title} />
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_address()}</span>
						<input class="input" bind:value={draft.address} />
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_description()}</span>
						<textarea class="textarea" rows="3" bind:value={draft.description}></textarea>
					</label>
					<div class="flex gap-2">
						<button type="button" class="btn preset-tonal flex-1" onclick={cancel}
							>{m.coord_cancel()}</button
						>
						<button
							type="submit"
							class="btn preset-filled-primary-500 flex-1"
							disabled={saving || !draft.geometry}
						>
							{m.coord_save()}
						</button>
					</div>
				</form>
			{:else if selected}
				<button type="button" class="btn btn-sm preset-tonal" onclick={() => (selectedId = null)}>
					<IconArrowLeft class="size-4" />{m.nav_incidents()}
				</button>
				<div class="space-y-1">
					<p class="text-base font-semibold">{selected.title}</p>
					<p class="flex flex-wrap gap-1 text-xs">
						<span class="badge text-white" style:background={UTILITY_COLORS[selected.utility]}
							>{utilityLabel(selected.utility)}</span
						>
						<span class="badge preset-tonal">{selected.category}</span>
						<span class="badge text-white" style:background={PRIORITY_COLORS[selected.priority]}
							>{priorityLabel(selected.priority)}</span
						>
						<span class="badge preset-outlined">{incidentStatusLabel(selected.status)}</span>
					</p>
					<p class="text-xs opacity-80">
						{m.coord_reported({
							date: formatDate(selected.reported_at),
							user: selected.reported_by ?? '–'
						})}
					</p>
					{#if selected.address}<p class="text-xs">{selected.address}</p>{/if}
					{#if selected.description}<p class="whitespace-pre-line">{selected.description}</p>{/if}
				</div>

				<div>
					<p class="mb-1 text-xs font-semibold">{m.coord_history()}</p>
					<ol class="space-y-2 border-l-2 border-surface-300-700 pl-3 text-xs">
						{#each selected.events as event (event.uuid)}
							<li>
								<p class="opacity-70">{formatDate(event.created_at)} · {event.user ?? '–'}</p>
								{#if event.status}<p class="font-semibold">
										→ {incidentStatusLabel(event.status)}
									</p>{/if}
								{#if event.text}<p class="whitespace-pre-line">{event.text}</p>{/if}
							</li>
						{/each}
					</ol>
				</div>

				<form
					class="space-y-2"
					onsubmit={(e) => {
						e.preventDefault();
						void addEntry();
					}}
				>
					<label class="label">
						<span class="text-xs">{m.coord_comment()}</span>
						<textarea class="textarea" rows="2" bind:value={comment}></textarea>
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_change_status()}</span>
						<select class="select" bind:value={nextStatus}>
							<option value="">{m.coord_keep_status()}</option>
							{#each INCIDENT_STATUSES.filter((s) => s !== selected.status) as status (status)}
								<option value={status}>{incidentStatusLabel(status)}</option>
							{/each}
						</select>
					</label>
					<button
						type="submit"
						class="btn preset-filled-primary-500 w-full"
						disabled={saving || (!comment.trim() && !nextStatus)}
					>
						<IconSend class="size-4" />{m.coord_add_entry()}
					</button>
				</form>
			{:else}
				<p class="text-xs opacity-80">{m.coord_incidents_hint()}</p>
				<button type="button" class="btn preset-filled-primary-500 w-full" onclick={newIncident}>
					<IconPlus class="size-4" />{m.coord_new_incident()}
				</button>
				<div class="flex items-center gap-2">
					<select class="select flex-1" bind:value={utilityFilter}>
						<option value="">{m.coord_all_utilities()}</option>
						{#each COORD_UTILITIES as utility (utility)}
							<option value={utility}>{utilityLabel(utility)}</option>
						{/each}
					</select>
					<label class="flex items-center gap-1.5 text-xs whitespace-nowrap">
						<input
							type="checkbox"
							class="checkbox"
							bind:checked={onlyOpen}
						/>{m.coord_filter_open()}
					</label>
				</div>
				{#if shown.length === 0}
					<p class="text-xs">{m.coord_no_incidents()}</p>
				{/if}
				<ul class="space-y-1">
					{#each shown as incident (incident.uuid)}
						<li>
							<button
								type="button"
								class="flex w-full items-start gap-2 rounded-md p-2 text-left hover:bg-surface-200-800"
								onclick={() => select(incident.uuid)}
							>
								<span
									class="mt-1 inline-block size-3 shrink-0 rounded-full border-2"
									style:background={isOpen(incident)
										? PRIORITY_COLORS[incident.priority]
										: '#9ca3af'}
									style:border-color={UTILITY_COLORS[incident.utility]}
								></span>
								<span class="min-w-0">
									<span class="block truncate font-medium">{incident.title}</span>
									<span class="block text-xs opacity-80">
										{utilityLabel(incident.utility)} · {incident.category} · {incidentStatusLabel(
											incident.status
										)} · {formatDate(incident.reported_at)}
									</span>
								</span>
							</button>
						</li>
					{/each}
				</ul>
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
