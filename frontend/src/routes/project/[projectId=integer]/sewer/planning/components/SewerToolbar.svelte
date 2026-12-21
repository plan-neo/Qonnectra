<script lang="ts">
	import type { SewerLookups, SewerMode } from '$lib/remote/sewer/sewer-data';
	import {
		IconAlertTriangle,
		IconBuildingFactory2,
		IconCircle,
		IconCircleDot,
		IconHandClick,
		IconHome2,
		IconLineDashed
	} from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { tooltip } from '$lib/utils/tooltip';
	import { damageLabel, systemLabel } from '$lib/remote/sewer/sewer-data';

	let {
		mode = $bindable('select'),
		system = $bindable('combined'),
		structureType = $bindable(''),
		damageCode = $bindable('BAB'),
		lookups,
		canEdit
	}: {
		mode: SewerMode;
		system: string;
		structureType: string;
		damageCode: string;
		lookups: SewerLookups;
		canEdit: boolean;
	} = $props();

	const tools = $derived(
		[
			{ id: 'select', label: m.water_tool_select(), icon: IconHandClick, edit: false },
			{ id: 'pipe', label: m.sewer_tool_pipe(), icon: IconLineDashed, edit: true },
			{ id: 'manhole', label: m.sewer_tool_manhole(), icon: IconCircle, edit: true },
			{ id: 'connection', label: m.sewer_tool_connection(), icon: IconHome2, edit: true },
			{ id: 'structure', label: m.sewer_tool_structure(), icon: IconBuildingFactory2, edit: true },
			{ id: 'damage', label: m.sewer_tool_damage(), icon: IconAlertTriangle, edit: true }
		].filter((tool) => canEdit || !tool.edit) as {
			id: SewerMode;
			label: string;
			icon: typeof IconCircleDot;
		}[]
	);

	const hint = $derived(
		{
			select: m.water_hint_select(),
			pipe: m.sewer_hint_pipe(),
			manhole: m.sewer_hint_manhole(),
			connection: m.sewer_hint_connection(),
			structure: m.water_hint_point(),
			damage: m.sewer_hint_damage()
		}[mode]
	);
</script>

<div
	class="sewer-toolbar card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-2"
>
	<div
		class="flex flex-wrap items-center gap-1"
		role="toolbar"
		aria-label={m.sewer_toolbar_label()}
	>
		{#each tools as tool (tool.id)}
			{@const Icon = tool.icon}
			<button
				type="button"
				class="btn btn-sm gap-1 {mode === tool.id
					? 'preset-filled-primary-500'
					: 'hover:preset-tonal'}"
				aria-pressed={mode === tool.id}
				onclick={() => (mode = tool.id)}
				{@attach tooltip(tool.label, { position: 'bottom' })}
			>
				<Icon class="size-4" />
				<span class="hidden xl:inline">{tool.label}</span>
			</button>
		{/each}
	</div>

	{#if mode === 'pipe' || mode === 'manhole' || mode === 'connection'}
		<select class="select select-sm mt-2" bind:value={system} aria-label={m.sewer_field_system()}>
			{#each lookups.systems as option (option.id)}
				<option value={String(option.id)}>{systemLabel(String(option.id))}</option>
			{/each}
		</select>
	{:else if mode === 'structure'}
		<select
			class="select select-sm mt-2"
			bind:value={structureType}
			aria-label={m.sewer_field_structure_type()}
		>
			{#each lookups.structure_types as option (option.id)}
				<option value={String(option.id)}>{option.label}</option>
			{/each}
		</select>
	{:else if mode === 'damage'}
		<select
			class="select select-sm mt-2"
			bind:value={damageCode}
			aria-label={m.sewer_field_damage_code()}
		>
			{#each lookups.damage_codes as option (option.id)}
				<option value={String(option.id)}>{damageLabel(String(option.id))}</option>
			{/each}
		</select>
	{/if}

	<p class="text-xs opacity-75 mt-2 max-w-md">{hint}</p>
</div>

<style>
	.sewer-toolbar {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: calc(100% - 20rem);
	}
</style>
