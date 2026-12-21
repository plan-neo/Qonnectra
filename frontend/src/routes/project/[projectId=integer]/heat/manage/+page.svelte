<script lang="ts">
	import type { HeatKind, HeatRecord } from '$lib/remote/heat/heat-data';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { IconMapPin } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import HeatFeatureForm from '$lib/components/heat/HeatFeatureForm.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import SearchInput from '$lib/components/SearchInput.svelte';
	import {
		closeFeature,
		openFeature,
		queryFeature,
		queryInt,
		queryString,
		setQuery
	} from '$lib/utils/urlState';
	import { routeProjectId } from '$lib/context/project';
	import {
		formatPower,
		HEAT_KINDS,
		heatLabel,
		levelLabel,
		mediumLabel,
		stationTypeLabel
	} from '$lib/remote/heat/heat-data';
	import { getHeatList } from '$lib/remote/heat/heat.remote';

	const PAGE_SIZE = 50;

	const projectId = $derived(routeProjectId());
	const kindParam = $derived(queryString(page.url, 'kind'));
	const kind = $derived<HeatKind>(
		(HEAT_KINDS as readonly string[]).includes(kindParam) ? (kindParam as HeatKind) : 'pipe'
	);
	const searchTerm = $derived(queryString(page.url, 'search'));
	const currentPage = $derived(queryInt(page.url, 'page', 1, { min: 1 }));
	const feature = $derived(queryFeature(page.url, HEAT_KINDS));
	let drawerTitle = $state('');
	let searchInput = $derived(searchTerm);

	const tabs: { id: HeatKind; label: () => string }[] = [
		{ id: 'pipe', label: () => m.heat_layer_pipes() },
		{ id: 'fitting', label: () => m.heat_layer_fittings() },
		{ id: 'structure', label: () => m.heat_layer_structures() },
		{ id: 'substation', label: () => m.heat_layer_substations() }
	];

	const dn = (r: HeatRecord) => (r.diameter_dn ? `DN ${r.diameter_dn}` : '');

	/** Table columns per kind: header and cell text. */
	const columns: Record<HeatKind, { label: () => string; value: (r: HeatRecord) => string }[]> = {
		pipe: [
			{ label: () => m.heat_field_level(), value: (r) => levelLabel(r.level) },
			{ label: () => m.heat_field_medium(), value: (r) => mediumLabel(r.medium) },
			{ label: () => m.heat_field_pipe_system(), value: (r) => r.pipe_system_name ?? '' },
			{ label: () => m.water_field_diameter(), value: dn },
			{ label: () => m.water_field_length(), value: (r) => `${(r.length ?? 0).toFixed(1)} m` }
		],
		fitting: [
			{ label: () => m.water_field_fitting_type(), value: (r) => r.fitting_type_name ?? '' },
			{ label: () => m.water_field_diameter(), value: dn },
			{
				label: () => m.water_field_normally_open(),
				value: (r) => (r.is_valve ? (r.normally_open ? m.common_yes() : m.common_no()) : '–')
			}
		],
		structure: [
			{ label: () => m.water_field_structure_type(), value: (r) => r.structure_type_name ?? '' },
			{ label: () => m.heat_field_capacity(), value: (r) => formatPower(r.capacity_kw) }
		],
		substation: [
			{ label: () => m.nav_address(), value: (r) => r.address_label ?? '' },
			{ label: () => m.heat_field_load(), value: (r) => formatPower(r.connected_load_kw) },
			{ label: () => m.heat_field_station_type(), value: (r) => stationTypeLabel(r.station_type) },
			{ label: () => m.heat_field_meter(), value: (r) => r.meter_number ?? '' }
		]
	};

	/** Opens the heating map on a feature. */
	function showOnMap(rowKind: HeatKind, uuid: string) {
		const target = resolve('/project/[projectId=integer]/heat/map', { projectId });
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- target comes from resolve(); only a hash or query is appended
		void goto(`${target}?feature=${rowKind}:${uuid}`);
	}
</script>

<svelte:head>
	<title>{m.nav_heat_manage()}</title>
</svelte:head>

<div class="relative flex gap-4 h-full overflow-hidden">
	<div
		class="flex-1 flex flex-col overflow-hidden h-full border-2 rounded-lg border-surface-200-800 p-4 gap-3"
	>
		<div class="flex flex-wrap items-center justify-between gap-2">
			<nav class="btn-group preset-outlined-surface-200-800" aria-label={m.nav_heat_manage()}>
				{#each tabs as tab (tab.id)}
					<button
						type="button"
						class="btn btn-sm {kind === tab.id
							? 'preset-filled-primary-500'
							: 'hover:preset-tonal'}"
						aria-pressed={kind === tab.id}
						onclick={() => setQuery({ kind: tab.id, page: 1, search: null, feature: null })}
					>
						{tab.label()}
					</button>
				{/each}
			</nav>
			<SearchInput
				bind:value={searchInput}
				onSearch={() => setQuery({ search: searchInput, page: 1 })}
			/>
		</div>
		<p class="text-xs opacity-70">{m.heat_manage_hint()}</p>

		<div class="flex-1 min-h-0 overflow-auto">
			<QueryBoundary>
				{@const list = await getHeatList({
					kind,
					projectId,
					search: searchTerm,
					page: currentPage,
					pageSize: PAGE_SIZE
				})}
				{@const pages = Math.max(1, Math.ceil(list.count / PAGE_SIZE))}
				<div class={['transition-opacity', $effect.pending() > 0 && 'opacity-60']}>
					<table class="table table-card w-full text-sm">
						<thead>
							<tr>
								<th>{m.common_name()}</th>
								{#each columns[kind] as column (column.label())}
									<th>{column.label()}</th>
								{/each}
								<th>{m.form_status()}</th>
								<th class="w-10"></th>
							</tr>
						</thead>
						<tbody>
							{#each list.results as row (row.uuid)}
								<tr
									class="cursor-pointer hover:preset-tonal {feature?.id === row.uuid
										? 'preset-tonal-primary'
										: ''}"
									onclick={() => openFeature(kind, row.uuid)}
								>
									<td>{heatLabel(kind, row)}</td>
									{#each columns[kind] as column (column.label())}
										<td>{column.value(row)}</td>
									{/each}
									<td>{row.status_name ?? ''}</td>
									<td>
										<button
											type="button"
											class="btn-icon btn-icon-sm hover:preset-tonal"
											aria-label={m.water_action_show_on_map()}
											title={m.water_action_show_on_map()}
											onclick={(e) => {
												e.stopPropagation();
												showOnMap(kind, row.uuid);
											}}
										>
											<IconMapPin size={16} />
										</button>
									</td>
								</tr>
							{:else}
								<tr><td colspan="9" class="opacity-70">{m.water_manage_empty()}</td></tr>
							{/each}
						</tbody>
					</table>
					<div class="flex items-center justify-between mt-3 text-sm">
						<span class="opacity-70">{m.water_manage_count({ count: list.count })}</span>
						<div class="flex items-center gap-2">
							<button
								type="button"
								class="btn btn-sm preset-tonal"
								disabled={currentPage <= 1}
								onclick={() => setQuery({ page: currentPage - 1 })}>‹</button
							>
							<span>{currentPage} / {pages}</span>
							<button
								type="button"
								class="btn btn-sm preset-tonal"
								disabled={currentPage >= pages}
								onclick={() => setQuery({ page: currentPage + 1 })}>›</button
							>
						</div>
					</div>
				</div>
			</QueryBoundary>
		</div>
	</div>

	<Drawer open={feature !== null} title={feature ? drawerTitle : ''} onclose={closeFeature}>
		{#if feature}
			{#key `${feature.kind}:${feature.id}`}
				<QueryBoundary>
					<HeatFeatureForm
						kind={feature.kind}
						uuid={feature.id}
						ontitle={(title) => (drawerTitle = title)}
						onsaved={() =>
							getHeatList({
								kind,
								projectId,
								search: searchTerm,
								page: currentPage,
								pageSize: PAGE_SIZE
							}).refresh()}
						ondeleted={() => {
							void getHeatList({
								kind,
								projectId,
								search: searchTerm,
								page: currentPage,
								pageSize: PAGE_SIZE
							}).refresh();
							void closeFeature();
						}}
					/>
				</QueryBoundary>
			{/key}
		{/if}
	</Drawer>
</div>
