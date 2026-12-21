<script lang="ts">
	import type { Utility } from '$lib/config/utility';
	import type {
		ConstructionSite,
		SiteOverview,
		SiteStatus
	} from '$lib/coordination/coordination-data';
	import type OlMap from 'ol/Map.js';
	import { onDestroy } from 'svelte';
	import {
		IconAlertTriangle,
		IconBarrierBlock,
		IconPencil,
		IconPlus,
		IconPolygon,
		IconTrash
	} from '@tabler/icons-svelte';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Draw from 'ol/interaction/Draw.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { Fill, Stroke, Style, Text } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import NetworkToggles from '$lib/components/coordination/NetworkToggles.svelte';
	import Map from '$lib/components/Map.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { routeProjectId } from '$lib/context/project';
	import {
		COORD_UTILITIES,
		formatMeters,
		SITE_STATUSES,
		siteStatusLabel,
		UTILITY_COLORS,
		utilityLabel
	} from '$lib/coordination/coordination-data';
	import { createNetworkLayers } from '$lib/coordination/networkLayers';
	import {
		deleteSite,
		getSiteOverview,
		getSites,
		saveSite
	} from '$lib/remote/coordination/coordination.remote';

	import 'ol/ol.css';

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const networkLayers = createNetworkLayers(projectId);

	const sites = $derived(await getSites(projectId));
	const overview = $derived(await getSiteOverview(projectId));
	const overviewById = $derived(
		Object.fromEntries(overview.map((o) => [o.uuid, o])) as Record<string, SiteOverview>
	);

	interface Draft {
		uuid?: string;
		name: string;
		company: string;
		description: string;
		utilities: Utility[];
		status: SiteStatus;
		start_date: string;
		end_date: string;
		geometry: Record<string, unknown> | null;
	}

	let visible = $state<Utility[]>([...COORD_UTILITIES]);
	let selected = $state<string | null>(null);
	let draft = $state<Draft | null>(null);
	let drawing = $state(false);
	let saving = $state(false);
	let map: OlMap | null = null;
	let draw: Draw | null = null;

	const format = new GeoJSON();
	const siteSource = new OlVectorSource();
	const draftSource = new OlVectorSource();
	const statusFill: Record<SiteStatus, string> = {
		planned: 'rgba(37, 99, 235, 0.15)',
		active: 'rgba(234, 88, 12, 0.25)',
		done: 'rgba(107, 114, 128, 0.15)'
	};
	const siteLayer = new OlVectorLayer({
		source: siteSource,
		zIndex: 55,
		style: (feature) => {
			const conflict = (overviewById[String(feature.getId())]?.conflicts.length ?? 0) > 0;
			const isSelected = feature.getId() === selected;
			return new Style({
				fill: new Fill({ color: statusFill[feature.get('status') as SiteStatus] }),
				stroke: new Stroke({
					color: conflict ? '#dc2626' : '#1e3a8a',
					width: isSelected ? 4 : 2,
					lineDash: feature.get('status') === 'planned' ? [8, 6] : undefined
				}),
				text: new Text({
					text: String(feature.get('name') ?? ''),
					font: 'bold 12px sans-serif',
					fill: new Fill({ color: '#111' }),
					stroke: new Stroke({ color: '#fff', width: 3 }),
					overflow: true
				})
			});
		},
		properties: { layerId: 'sites-layer' }
	});
	const draftLayer = new OlVectorLayer({
		source: draftSource,
		zIndex: 56,
		style: new Style({
			stroke: new Stroke({ color: '#dc2626', width: 3, lineDash: [10, 6] }),
			fill: new Fill({ color: 'rgba(220, 38, 38, 0.1)' })
		})
	});
	const layers = [...Object.values(networkLayers), siteLayer, draftLayer];

	$effect(() => {
		for (const utility of COORD_UTILITIES)
			networkLayers[utility].setVisible(visible.includes(utility));
	});

	// Sites on the map.
	$effect(() => {
		siteSource.clear();
		for (const site of sites) {
			const feature = format.readFeature(
				{
					type: 'Feature',
					geometry: site.geometry,
					properties: { name: site.name, status: site.status }
				},
				{ dataProjection: 'EPSG:3857', featureProjection: 'EPSG:3857' }
			);
			if (Array.isArray(feature)) continue;
			feature.setId(site.uuid);
			siteSource.addFeature(feature);
		}
	});
	$effect(() => {
		void selected;
		void overviewById;
		siteLayer.changed();
	});

	// Timeline range: from the earliest start to the latest end, whole months.
	const range = $derived.by(() => {
		if (sites.length === 0) return null;
		const start = new Date(
			sites.reduce((a, s) => (s.start_date < a ? s.start_date : a), sites[0].start_date)
		);
		const end = new Date(
			sites.reduce((a, s) => (s.end_date > a ? s.end_date : a), sites[0].end_date)
		);
		const from = new Date(start.getFullYear(), start.getMonth(), 1);
		const to = new Date(end.getFullYear(), end.getMonth() + 1, 1);
		const months: Date[] = [];
		for (let d = new Date(from); d < to; d = new Date(d.getFullYear(), d.getMonth() + 1, 1)) {
			months.push(d);
		}
		return { from: from.getTime(), to: to.getTime(), months };
	});

	function position(date: string): number {
		if (!range) return 0;
		return ((new Date(date).getTime() - range.from) / (range.to - range.from)) * 100;
	}

	function today(): number {
		return range ? ((Date.now() - range.from) / (range.to - range.from)) * 100 : -1;
	}

	function select(site: ConstructionSite) {
		selected = site.uuid;
		const extent = siteSource.getFeatureById(site.uuid)?.getGeometry()?.getExtent();
		if (map && extent)
			map.getView().fit(extent, { maxZoom: 19, padding: [80, 80, 260, 440], duration: 400 });
	}

	function startDraw() {
		if (!map) return;
		if (draw) map.removeInteraction(draw);
		draftSource.clear();
		drawing = true;
		draw = new Draw({ source: draftSource, type: 'Polygon' });
		draw.on('drawend', (event) => {
			if (draft) {
				draft.geometry = format.writeGeometryObject(
					event.feature.getGeometry()!
				) as unknown as Record<string, unknown>;
			}
			drawing = false;
			if (map && draw) map.removeInteraction(draw);
			draw = null;
		});
		map.addInteraction(draw);
	}

	function newSite() {
		const now = new Date();
		const iso = (d: Date) => d.toISOString().slice(0, 10);
		draft = {
			name: '',
			company: '',
			description: '',
			utilities: ['fiber'],
			status: 'planned',
			start_date: iso(now),
			end_date: iso(new Date(now.getFullYear(), now.getMonth() + 2, now.getDate())),
			geometry: null
		};
		startDraw();
	}

	function editSite(site: ConstructionSite) {
		draft = { ...site, utilities: [...site.utilities] };
		draftSource.clear();
		select(site);
	}

	function cancel() {
		draft = null;
		drawing = false;
		draftSource.clear();
		if (map && draw) map.removeInteraction(draw);
		draw = null;
	}

	async function refresh() {
		await Promise.all([getSites(projectId).refresh(), getSiteOverview(projectId).refresh()]);
	}

	async function save() {
		if (!draft?.geometry) return;
		saving = true;
		try {
			const saved = await saveSite({
				...draft,
				geometry: draft.geometry,
				project: Number(projectId)
			});
			globalToaster.success({ title: m.coord_saved(), description: saved.name });
			cancel();
			await refresh();
			selected = saved.uuid;
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			saving = false;
		}
	}

	async function remove(site: ConstructionSite) {
		if (!confirm(m.coord_confirm_delete())) return;
		try {
			await deleteSite(site.uuid);
			globalToaster.success({ title: m.coord_deleted(), description: site.name });
			if (selected === site.uuid) selected = null;
			await refresh();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		}
	}

	function toggleUtility(utility: Utility, checked: boolean) {
		if (!draft) return;
		draft.utilities = checked
			? [...draft.utilities, utility]
			: draft.utilities.filter((u) => u !== utility);
	}

	onDestroy(() => {
		if (map && draw) map.removeInteraction(draw);
	});
</script>

<svelte:head>
	<title>{m.nav_sites()}</title>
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
				<IconBarrierBlock class="size-5" />{m.nav_sites()}
			</h2>

			{#if draft}
				<form
					class="space-y-2"
					onsubmit={(e) => {
						e.preventDefault();
						void save();
					}}
				>
					<div class="rounded-md bg-surface-200-800/60 p-2 text-xs">
						{#if drawing}
							<p class="flex items-start gap-2">
								<IconPolygon class="size-4 shrink-0 text-error-500" />{m.coord_draw_site()}
							</p>
						{:else}
							<button type="button" class="btn btn-sm preset-tonal w-full" onclick={startDraw}>
								<IconPolygon class="size-4" />{m.coord_redraw()}
							</button>
						{/if}
					</div>
					<label class="label">
						<span class="text-xs">{m.coord_site_name()}</span>
						<input class="input" required bind:value={draft.name} />
					</label>
					<fieldset class="flex flex-wrap gap-x-3 gap-y-1 text-xs">
						<legend class="mb-1">{m.coord_utilities()}</legend>
						{#each COORD_UTILITIES as utility (utility)}
							<label class="flex items-center gap-1.5">
								<input
									type="checkbox"
									class="checkbox"
									checked={draft.utilities.includes(utility)}
									onchange={(e) => toggleUtility(utility, e.currentTarget.checked)}
								/>
								{utilityLabel(utility)}
							</label>
						{/each}
					</fieldset>
					<div class="grid grid-cols-2 gap-2">
						<label class="label">
							<span class="text-xs">{m.coord_start()}</span>
							<input class="input" type="date" required bind:value={draft.start_date} />
						</label>
						<label class="label">
							<span class="text-xs">{m.coord_end()}</span>
							<input class="input" type="date" required bind:value={draft.end_date} />
						</label>
					</div>
					<label class="label">
						<span class="text-xs">{m.coord_status()}</span>
						<select class="select" bind:value={draft.status}>
							{#each SITE_STATUSES as status (status)}
								<option value={status}>{siteStatusLabel(status)}</option>
							{/each}
						</select>
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_site_company()}</span>
						<input class="input" bind:value={draft.company} />
					</label>
					<label class="label">
						<span class="text-xs">{m.coord_description()}</span>
						<textarea class="textarea" rows="2" bind:value={draft.description}></textarea>
					</label>
					<div class="flex gap-2">
						<button type="button" class="btn preset-tonal flex-1" onclick={cancel}
							>{m.coord_cancel()}</button
						>
						<button
							type="submit"
							class="btn preset-filled-primary-500 flex-1"
							disabled={saving || !draft.geometry || draft.utilities.length === 0}
						>
							{m.coord_save()}
						</button>
					</div>
				</form>
			{:else}
				<p class="text-xs opacity-80">{m.coord_sites_hint()}</p>
				<button type="button" class="btn preset-filled-primary-500 w-full" onclick={newSite}>
					<IconPlus class="size-4" />{m.coord_new_site()}
				</button>
				{#if sites.length === 0}
					<p class="text-xs">{m.coord_no_sites()}</p>
				{/if}
				<ul class="space-y-2">
					{#each sites as site (site.uuid)}
						{@const info = overviewById[site.uuid]}
						<li
							class="rounded-md border p-2 {selected === site.uuid
								? 'border-primary-500'
								: 'border-surface-200-800'}"
						>
							<button type="button" class="w-full text-left" onclick={() => select(site)}>
								<span class="flex items-center justify-between gap-2">
									<span class="font-semibold">{site.name}</span>
									<span class="text-xs opacity-70">{siteStatusLabel(site.status)}</span>
								</span>
								<span class="block text-xs opacity-80">
									{new Date(site.start_date).toLocaleDateString('de-DE')} – {new Date(
										site.end_date
									).toLocaleDateString('de-DE')}
									· {site.utilities.map(utilityLabel).join(', ')}
								</span>
							</button>
							{#if selected === site.uuid && info}
								<div class="mt-2 space-y-1 text-xs">
									<p class="font-semibold">{m.coord_affected()}</p>
									<ul class="grid grid-cols-2 gap-x-2">
										{#each COORD_UTILITIES as utility (utility)}
											<li class="flex justify-between">
												<span>{utilityLabel(utility)}</span>
												<span class="font-mono">{formatMeters(info.lengths[utility] ?? 0)}</span>
											</li>
										{/each}
									</ul>
									{#if info.open_incidents > 0}
										<p class="text-warning-600-400">
											{m.coord_open_incidents({ count: info.open_incidents })}
										</p>
									{/if}
									{#if site.company}<p>{m.coord_site_company()}: {site.company}</p>{/if}
									{#if site.description}<p class="whitespace-pre-line">{site.description}</p>{/if}
								</div>
							{/if}
							{#if info?.asbestos_length}
								<p class="mt-1 flex items-start gap-1 text-xs font-semibold text-warning-700-300">
									<IconAlertTriangle class="size-4 shrink-0" />
									{m.coord_asbestos_in_area({ length: formatMeters(info.asbestos_length) })}
								</p>
							{/if}
							{#if info?.conflicts.length}
								<p class="mt-1 flex items-start gap-1 text-xs text-error-600-400">
									<IconAlertTriangle class="size-4 shrink-0" />
									{m.coord_coordinate_with({ names: info.conflicts.map((c) => c.name).join(', ') })}
								</p>
							{/if}
							{#if selected === site.uuid}
								<div class="mt-2 flex gap-2">
									<button
										type="button"
										class="btn btn-sm preset-tonal flex-1"
										onclick={() => editSite(site)}
									>
										<IconPencil class="size-4" />{m.coord_edit()}
									</button>
									<button
										type="button"
										class="btn btn-sm preset-tonal-error flex-1"
										onclick={() => remove(site)}
									>
										<IconTrash class="size-4" />{m.coord_delete()}
									</button>
								</div>
							{/if}
						</li>
					{/each}
				</ul>
			{/if}

			<NetworkToggles bind:visible />
		</div>

		{#if range}
			<div
				class="coord-timeline card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-3 text-xs"
			>
				<p class="mb-1 font-semibold">{m.coord_timeline()}</p>
				<div class="relative">
					<div class="relative flex h-5 border-b border-surface-300-700">
						{#each range.months as month (month.getTime())}
							<div
								class="border-l border-surface-300-700 pl-1 truncate"
								style:width="{100 / range.months.length}%"
							>
								{month.toLocaleDateString('de-DE', { month: 'short', year: '2-digit' })}
							</div>
						{/each}
					</div>
					<div class="relative max-h-36 overflow-y-auto">
						{#each sites as site (site.uuid)}
							{@const left = position(site.start_date)}
							{@const right = position(site.end_date)}
							{@const conflict = (overviewById[site.uuid]?.conflicts.length ?? 0) > 0}
							<button
								type="button"
								class="relative block h-6 w-full hover:bg-surface-200-800/60"
								title="{site.name}: {site.start_date} – {site.end_date}"
								onclick={() => select(site)}
							>
								<span
									class="absolute top-1 h-4 rounded flex overflow-hidden {conflict
										? 'ring-2 ring-error-500'
										: ''} {selected === site.uuid ? 'outline outline-2 outline-primary-500' : ''}"
									style:left="{left}%"
									style:width="{Math.max(right - left, 0.8)}%"
								>
									{#each site.utilities as utility (utility)}
										<span class="h-full flex-1" style:background={UTILITY_COLORS[utility]}></span>
									{/each}
								</span>
								<span
									class="absolute top-1 whitespace-nowrap px-1 font-medium text-white mix-blend-normal"
									style:left="{left}%"
									style="text-shadow: 0 0 3px #000"
								>
									{site.name}
								</span>
							</button>
						{/each}
						{#if today() >= 0 && today() <= 100}
							<div
								class="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-error-500"
								style:left="{today()}%"
							></div>
						{/if}
					</div>
				</div>
			</div>
		{/if}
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

	.coord-timeline {
		position: absolute;
		left: 25.5rem;
		right: 1rem;
		bottom: 2.5rem;
		z-index: 10;
	}
</style>
