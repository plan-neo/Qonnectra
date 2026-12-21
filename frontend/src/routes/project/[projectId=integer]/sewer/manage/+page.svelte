<script lang="ts">
	import type { SewerKind, SewerRecord } from '$lib/remote/sewer/sewer-data';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { IconMapPin } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import SearchInput from '$lib/components/SearchInput.svelte';
	import SewerFeatureForm from '$lib/components/sewer/SewerFeatureForm.svelte';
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
		conditionLabel,
		damageLabel,
		pipeTypeLabel,
		SEWER_KINDS,
		sewerLabel,
		systemLabel
	} from '$lib/remote/sewer/sewer-data';
	import { getSewerList } from '$lib/remote/sewer/sewer.remote';

	const PAGE_SIZE = 50;

	const projectId = $derived(routeProjectId());
	const kindParam = $derived(queryString(page.url, 'kind'));
	const kind = $derived<SewerKind>(
		(SEWER_KINDS as readonly string[]).includes(kindParam) ? (kindParam as SewerKind) : 'pipe'
	);
	const searchTerm = $derived(queryString(page.url, 'search'));
	const currentPage = $derived(queryInt(page.url, 'page', 1, { min: 1 }));
	const feature = $derived(queryFeature(page.url, SEWER_KINDS));
	let drawerTitle = $state('');
	let searchInput = $derived(searchTerm);

	const tabs: { id: SewerKind; label: () => string }[] = [
		{ id: 'pipe', label: () => m.sewer_layer_pipes() },
		{ id: 'manhole', label: () => m.sewer_layer_manholes() },
		{ id: 'connection', label: () => m.sewer_layer_connections() },
		{ id: 'structure', label: () => m.sewer_layer_structures() },
		{ id: 'damage', label: () => m.sewer_layer_damages() }
	];

	const dn = (r: SewerRecord) => (r.diameter_dn ? `DN ${r.diameter_dn}` : '');
	const level = (value: number | null | undefined) =>
		value === null || value === undefined ? '' : `${value.toFixed(2)} m`;

	/** Table columns per kind: header and cell text. */
	const columns: Record<SewerKind, { label: () => string; value: (r: SewerRecord) => string }[]> = {
		pipe: [
			{ label: () => m.sewer_field_system(), value: (r) => systemLabel(r.system) },
			{ label: () => m.sewer_field_pipe_type(), value: (r) => pipeTypeLabel(r.pipe_type) },
			{ label: () => m.sewer_field_material(), value: (r) => r.material_name ?? '' },
			{ label: () => m.sewer_field_diameter(), value: dn },
			{
				label: () => m.sewer_field_slope(),
				value: (r) => (r.slope != null ? `${r.slope.toFixed(1)} ‰` : '')
			},
			{ label: () => m.sewer_field_length(), value: (r) => `${(r.length ?? 0).toFixed(1)} m` },
			{ label: () => m.sewer_field_condition(), value: (r) => conditionLabel(r.condition_class) }
		],
		manhole: [
			{ label: () => m.sewer_field_system(), value: (r) => systemLabel(r.system) },
			{ label: () => m.sewer_field_cover_level(), value: (r) => level(r.cover_level) },
			{ label: () => m.sewer_field_invert_level(), value: (r) => level(r.invert_level) },
			{ label: () => m.sewer_field_depth(), value: (r) => level(r.depth) }
		],
		connection: [
			{ label: () => m.nav_address(), value: (r) => r.address_label ?? '' },
			{ label: () => m.sewer_field_system(), value: (r) => systemLabel(r.system) },
			{ label: () => m.sewer_field_diameter(), value: dn },
			{ label: () => m.sewer_field_length(), value: (r) => `${(r.length ?? 0).toFixed(1)} m` }
		],
		structure: [
			{ label: () => m.sewer_field_structure_type(), value: (r) => r.structure_type_name ?? '' },
			{
				label: () => m.sewer_field_volume(),
				value: (r) => (r.volume_m3 != null ? `${r.volume_m3} m³` : '')
			}
		],
		damage: [
			{ label: () => m.sewer_field_damage_code(), value: (r) => damageLabel(r.code) },
			{ label: () => m.sewer_field_condition(), value: (r) => conditionLabel(r.condition_class) },
			{ label: () => m.sewer_kind_pipe(), value: (r) => r.pipe_name ?? '' },
			{ label: () => m.sewer_field_inspection(), value: (r) => r.inspection_date ?? '' }
		]
	};

	/** Opens the sewer map on a feature. */
	function showOnMap(rowKind: SewerKind, uuid: string) {
		const target = resolve('/project/[projectId=integer]/sewer/map', { projectId });
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- target comes from resolve(); only a hash or query is appended
		void goto(`${target}?feature=${rowKind}:${uuid}`);
	}
</script>

<svelte:head>
	<title>{m.nav_sewer_manage()}</title>
</svelte:head>

<div class="relative flex gap-4 h-full overflow-hidden">
	<div
		class="flex-1 flex flex-col overflow-hidden h-full border-2 rounded-lg border-surface-200-800 p-4 gap-3"
	>
		<div class="flex flex-wrap items-center justify-between gap-2">
			<nav class="btn-group preset-outlined-surface-200-800" aria-label={m.nav_sewer_manage()}>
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
		<p class="text-xs opacity-70">{m.sewer_manage_hint()}</p>

		<div class="flex-1 min-h-0 overflow-auto">
			<QueryBoundary>
				{@const list = await getSewerList({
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
									<td>{sewerLabel(kind, row)}</td>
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
					<SewerFeatureForm
						kind={feature.kind}
						uuid={feature.id}
						ontitle={(title) => (drawerTitle = title)}
						onsaved={() =>
							getSewerList({
								kind,
								projectId,
								search: searchTerm,
								page: currentPage,
								pageSize: PAGE_SIZE
							}).refresh()}
						ondeleted={() => {
							void getSewerList({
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
