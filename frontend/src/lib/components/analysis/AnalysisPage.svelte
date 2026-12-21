<script lang="ts">
	/**
	 * Map page for the network analyses of one utility: choose an analysis,
	 * set its inputs, run it and read the result on the map (colours from the
	 * backend), in key figures, a legend and tables (CSV export, zoom).
	 */
	import type { AnalysisDef, AnalysisUtility } from '$lib/analysis/analysis-config';
	import type { AnalysisResult } from '$lib/analysis/analysis-data';
	import type { FeatureLike } from 'ol/Feature';
	import type OlMap from 'ol/Map.js';
	import type MapBrowserEvent from 'ol/MapBrowserEvent.js';
	import { onDestroy } from 'svelte';
	import { page } from '$app/state';
	import {
		IconChartDots3,
		IconDownload,
		IconFileImport,
		IconPlayerPlay,
		IconPointer
	} from '@tabler/icons-svelte';
	import Feature from 'ol/Feature.js';
	import GeoJSON from 'ol/format/GeoJSON.js';
	import Point from 'ol/geom/Point.js';
	import OlVectorLayer from 'ol/layer/Vector.js';
	import OlVectorSource from 'ol/source/Vector.js';
	import { Circle as CircleStyle, Fill, Stroke, Style } from 'ol/style.js';

	import { m } from '$lib/paraglide/messages';

	import ProfileChart from '$lib/components/analysis/ProfileChart.svelte';
	import Map from '$lib/components/Map.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { setQuery } from '$lib/utils/urlState';
	import { t, tableCsv } from '$lib/analysis/analysis-config';
	import { routeProjectId } from '$lib/context/project';
	import { createNetworkLayers } from '$lib/coordination/networkLayers';
	import {
		getEpanetExport,
		importInspection,
		markValveOperated,
		runAnalysis
	} from '$lib/remote/analysis/analysis.remote';

	import 'ol/ol.css';

	let {
		utility,
		analyses,
		title
	}: { utility: AnalysisUtility; analyses: AnalysisDef[]; title: string } = $props();

	const projectId = $derived(routeProjectId());
	// svelte-ignore state_referenced_locally
	const networkLayer = createNetworkLayers(projectId)[utility];

	const current = $derived(
		analyses.find((a) => a.id === page.url.searchParams.get('analysis')) ?? analyses[0]
	);
	// svelte-ignore state_referenced_locally
	let values = $state<Record<string, Record<string, number | boolean>>>(
		Object.fromEntries(
			analyses.map((def) => [def.id, Object.fromEntries(def.params.map((p) => [p.key, p.default]))])
		)
	);
	let picked = $state<number[] | null>(null);
	let busy = $state(false);
	let data = $state<AnalysisResult | null>(null);
	let tooltip = $state<{ x: number; y: number; text: string } | null>(null);
	let map: OlMap | null = null;

	function params(def: AnalysisDef): Record<string, number | boolean> {
		return values[def.id] ?? {};
	}

	const format = new GeoJSON();
	const source = new OlVectorSource();
	const pickSource = new OlVectorSource();
	const styleCache: Record<string, Style> = {};
	function styleFor(feature: FeatureLike): Style {
		const color = String(feature.get('color') ?? '#2563eb');
		const width = Number(feature.get('width') ?? 3);
		const radius = Number(feature.get('radius') ?? 5);
		const fill = feature.get('fill') as string | undefined;
		const z = Number(feature.get('z') ?? 0);
		const type = feature.getGeometry()?.getType();
		const key = `${type}|${color}|${width}|${radius}|${fill}|${z}`;
		if (!styleCache[key]) {
			styleCache[key] =
				type === 'Point'
					? new Style({
							image: new CircleStyle({
								radius,
								fill: new Fill({ color }),
								stroke: new Stroke({ color: '#fff', width: 1.5 })
							}),
							zIndex: z
						})
					: new Style({
							stroke: new Stroke({ color, width, lineCap: 'round' }),
							fill: fill ? new Fill({ color: fill }) : undefined,
							zIndex: z
						});
		}
		return styleCache[key];
	}
	const resultLayer = new OlVectorLayer({
		source,
		zIndex: 60,
		style: styleFor,
		properties: { layerId: 'analysis-layer' }
	});
	const pickLayer = new OlVectorLayer({
		source: pickSource,
		zIndex: 70,
		style: new Style({
			image: new CircleStyle({
				radius: 9,
				fill: new Fill({ color: 'rgba(220,38,38,0.35)' }),
				stroke: new Stroke({ color: '#dc2626', width: 3 })
			})
		})
	});
	const layers = [networkLayer, resultLayer, pickLayer];

	function show(result: AnalysisResult) {
		data = result;
		source.clear();
		const features = result.features.flatMap((f, index) => {
			if (!f.geometry) return [];
			const feature = format.readFeature(
				{ ...f, properties: { ...f.properties, _index: index } },
				{ dataProjection: 'EPSG:3857', featureProjection: 'EPSG:3857' }
			);
			return Array.isArray(feature) ? feature : [feature];
		});
		source.addFeatures(features);
	}

	async function run() {
		busy = true;
		tooltip = null;
		try {
			const p: Record<string, number | boolean> = { ...params(current) };
			if (picked && current.pick) {
				p.x = picked[0];
				p.y = picked[1];
			}
			show(await runAnalysis({ utility, name: current.id, projectId, params: p }));
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			busy = false;
		}
	}

	function choose(id: string) {
		data = null;
		source.clear();
		picked = null;
		pickSource.clear();
		void setQuery({ analysis: id });
	}

	function handleClick(event: MapBrowserEvent) {
		if (!current.pick) return;
		picked = event.coordinate;
		pickSource.clear();
		pickSource.addFeature(new Feature(new Point(event.coordinate)));
		void run();
	}

	function handleMove(event: MapBrowserEvent) {
		if (!map || event.dragging) return;
		const hit = map.forEachFeatureAtPixel(event.pixel, (f) => f, {
			layerFilter: (l) => l === resultLayer,
			hitTolerance: 4
		});
		const label = hit?.get('label');
		tooltip = label ? { x: event.pixel[0], y: event.pixel[1], text: String(label) } : null;
	}

	function handleReady({ map: ready }: { map: OlMap }) {
		map = ready;
		map.on('click', handleClick);
		map.on('pointermove', handleMove);
	}

	function zoomTo(index: unknown) {
		if (typeof index !== 'number' || !map) return;
		const feature = source.getFeatures().find((f) => f.get('_index') === index);
		const extent = feature?.getGeometry()?.getExtent();
		if (extent) {
			map.getView().fit(extent, { maxZoom: 19, padding: [100, 100, 100, 460], duration: 400 });
		}
	}

	function download(name: string, text: string, type: string) {
		const url = URL.createObjectURL(new Blob(['\ufeff' + text], { type }));
		const a = document.createElement('a');
		a.href = url;
		a.download = name;
		a.click();
		setTimeout(() => URL.revokeObjectURL(url), 1000);
	}

	async function exportEpanet() {
		try {
			const text = await getEpanetExport({ projectId, params: params(current) });
			download(`wassernetz_${projectId}.inp`, text.replace(/^\ufeff/, ''), 'text/plain');
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		}
	}

	async function upload(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (!file) return;
		busy = true;
		try {
			const report = await importInspection({ projectId, content: await file.text() });
			globalToaster.success({
				title: t({ de: 'Import abgeschlossen', en: 'Import finished' }),
				description: t({
					de: `${report.created} Befunde an ${report.pipes} Haltungen${report.errors.length ? `, ${report.errors.length} Fehler: ${report.errors.slice(0, 3).join('; ')}` : ''}`,
					en: `${report.created} findings on ${report.pipes} sewers${report.errors.length ? `, ${report.errors.length} errors: ${report.errors.slice(0, 3).join('; ')}` : ''}`
				})
			});
			busy = false;
			await run();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		} finally {
			busy = false;
		}
	}

	async function action(uuid: unknown) {
		if (typeof uuid !== 'string') return;
		try {
			await markValveOperated({ projectId, uuid });
			await run();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: err instanceof Error ? err.message : m.coord_failed()
			});
		}
	}

	function display(value: unknown): string {
		if (value === null || value === undefined || value === '') return '–';
		if (typeof value === 'number') return value.toLocaleString('de-DE');
		return String(value);
	}

	onDestroy(() => {
		map?.un('click', handleClick);
		map?.un('pointermove', handleMove);
	});
</script>

<svelte:head>
	<title>{title}</title>
</svelte:head>

<div class="relative h-full">
	<div
		class="relative h-full w-full border-2 rounded-lg border-surface-200-800 overflow-hidden {current.pick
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

		{#if tooltip}
			<div
				class="pointer-events-none absolute z-20 max-w-xs rounded bg-surface-950/85 px-2 py-1 text-xs text-white"
				style:left="{tooltip.x + 14}px"
				style:top="{tooltip.y + 14}px"
			>
				{tooltip.text}
			</div>
		{/if}

		<div
			class="analysis-panel card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-4 space-y-3 text-sm"
		>
			<h2 class="flex items-center gap-2 text-base font-semibold">
				<IconChartDots3 class="size-5" />{title}
			</h2>

			<select
				class="select"
				value={current.id}
				onchange={(e) => choose(e.currentTarget.value)}
				aria-label={title}
			>
				{#each analyses as def (def.id)}
					<option value={def.id}>{t(def.label)}</option>
				{/each}
			</select>
			<p class="text-xs opacity-80">{t(current.hint)}</p>

			{#each current.params as param (param.key)}
				{#if param.type === 'boolean'}
					<label class="flex items-center gap-2 text-xs">
						<input
							type="checkbox"
							class="checkbox"
							checked={Boolean(params(current)[param.key])}
							onchange={(e) => (params(current)[param.key] = e.currentTarget.checked)}
						/>
						{t(param.label)}
					</label>
				{:else}
					<label class="label">
						<span class="text-xs">{t(param.label)}</span>
						<input
							class="input"
							type="number"
							step={param.step ?? 1}
							min={param.min}
							value={params(current)[param.key]}
							onchange={(e) => (params(current)[param.key] = Number(e.currentTarget.value))}
						/>
					</label>
				{/if}
			{/each}

			{#if current.pick}
				<p class="flex items-start gap-2 rounded-md bg-surface-200-800/60 p-2 text-xs">
					<IconPointer class="size-4 shrink-0" />{t(current.pick)}
				</p>
			{/if}

			<button
				type="button"
				class="btn preset-filled-primary-500 w-full"
				disabled={busy}
				onclick={run}
			>
				<IconPlayerPlay class="size-4" />{busy ? m.coord_working() : m.coord_analyse()}
			</button>

			{#if current.upload}
				<div class="flex gap-2">
					<label class="btn preset-tonal flex-1 cursor-pointer">
						<IconFileImport class="size-4" />{t(current.upload.label)}
						<input type="file" accept=".csv,text/csv" class="hidden" onchange={upload} />
					</label>
					<button
						type="button"
						class="btn preset-tonal"
						title={t({ de: 'CSV-Vorlage', en: 'CSV template' })}
						onclick={() => download('befunde_vorlage.csv', current.upload!.template, 'text/csv')}
					>
						<IconDownload class="size-4" />
					</button>
				</div>
			{/if}

			{#if data}
				{#if data.download}
					<button type="button" class="btn preset-tonal w-full" onclick={exportEpanet}>
						<IconDownload class="size-4" />{data.download.label}
					</button>
				{/if}

				{#if data.stats.length}
					<dl class="rounded-md bg-surface-200-800/60 p-3 space-y-1">
						{#each data.stats as stat, i (i)}
							<div class="flex justify-between gap-3">
								<dt class="opacity-80">{stat.label}</dt>
								<dd class="text-right font-semibold">{stat.value}</dd>
							</div>
						{/each}
					</dl>
				{/if}

				{#if data.legend.length}
					<ul class="space-y-1 text-xs">
						{#each data.legend as entry, i (i)}
							<li class="flex items-center gap-2">
								<span
									class="inline-block h-3 w-5 shrink-0 rounded-sm"
									style:background={entry.color}
								></span>
								{entry.label}
							</li>
						{/each}
					</ul>
				{/if}

				{#each data.tables as table, ti (ti)}
					<div>
						<div class="mb-1 flex items-center justify-between gap-2">
							<p class="text-xs font-semibold">{table.title} ({table.rows.length})</p>
							{#if table.rows.length}
								<button
									type="button"
									class="btn btn-sm preset-tonal"
									onclick={() =>
										download(
											`${current.id}_${ti + 1}.csv`,
											tableCsv(table.columns, table.rows),
											'text/csv'
										)}
								>
									<IconDownload class="size-3.5" />CSV
								</button>
							{/if}
						</div>
						<div class="max-h-64 overflow-auto rounded border border-surface-200-800">
							<table class="w-full text-xs">
								<thead class="sticky top-0 bg-surface-100-900">
									<tr>
										{#each table.columns as column (column)}
											<th class="px-1.5 py-1 text-left font-semibold whitespace-nowrap">{column}</th
											>
										{/each}
										{#if table.action}<th></th>{/if}
									</tr>
								</thead>
								<tbody>
									{#each table.rows.slice(0, 300) as row, ri (ri)}
										<tr
											class="border-t border-surface-200-800 hover:bg-surface-200-800 {row._feature !==
											undefined
												? 'cursor-pointer'
												: ''}"
											onclick={() => zoomTo(row._feature)}
										>
											{#each table.columns as column (column)}
												<td class="px-1.5 py-0.5 whitespace-nowrap">{display(row[column])}</td>
											{/each}
											{#if table.action}
												<td class="px-1">
													<button
														type="button"
														class="btn btn-sm preset-filled-primary-500 h-6 px-2"
														onclick={(e) => {
															e.stopPropagation();
															void action(row._action);
														}}
													>
														{table.action_label}
													</button>
												</td>
											{/if}
										</tr>
									{/each}
								</tbody>
							</table>
						</div>
					</div>
				{/each}
			{/if}
		</div>

		{#if data?.profile && data.profile.stations.length > 1}
			<div
				class="analysis-profile card preset-filled-surface-50-950 border border-surface-200-800 shadow-lg p-3"
			>
				<ProfileChart stations={data.profile.stations} segments={data.profile.segments} />
			</div>
		{/if}
	</div>
</div>

<style>
	.analysis-panel {
		position: absolute;
		top: 1rem;
		left: 1rem;
		max-height: calc(100% - 2rem);
		overflow-y: auto;
		z-index: 10;
		width: 26rem;
		max-width: calc(100% - 2rem);
	}

	.analysis-profile {
		position: absolute;
		left: 28.5rem;
		right: 1rem;
		bottom: 2.5rem;
		z-index: 10;
	}
</style>
