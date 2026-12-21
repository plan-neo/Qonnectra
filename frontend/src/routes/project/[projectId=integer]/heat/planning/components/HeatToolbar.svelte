<script lang="ts">
	import type { HeatLookups, HeatMode } from '$lib/remote/heat/heat-data';
	import {
		IconBuildingFactory2,
		IconCircleDot,
		IconHandClick,
		IconHome2,
		IconLineDashed,
		IconSquareRotated
	} from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { tooltip } from '$lib/utils/tooltip';
	import { levelLabel } from '$lib/remote/heat/heat-data';

	let {
		mode = $bindable('select'),
		pipeLevel = $bindable('distribution'),
		fittingType = $bindable(''),
		structureType = $bindable(''),
		lookups,
		canEdit
	}: {
		mode: HeatMode;
		pipeLevel: string;
		fittingType: string;
		structureType: string;
		lookups: HeatLookups;
		canEdit: boolean;
	} = $props();

	const tools = $derived(
		[
			{ id: 'select', label: m.water_tool_select(), icon: IconHandClick, edit: false },
			{ id: 'pipe', label: m.heat_tool_pipe(), icon: IconLineDashed, edit: true },
			{ id: 'fitting', label: m.water_tool_fitting(), icon: IconSquareRotated, edit: true },
			{ id: 'structure', label: m.water_tool_structure(), icon: IconBuildingFactory2, edit: true },
			{ id: 'substation', label: m.heat_tool_substation(), icon: IconHome2, edit: true }
		].filter((tool) => canEdit || !tool.edit) as {
			id: HeatMode;
			label: string;
			icon: typeof IconCircleDot;
		}[]
	);

	const hint = $derived(
		{
			select: m.water_hint_select(),
			pipe: m.heat_hint_pipe(),
			fitting: m.water_hint_fitting(),
			structure: m.water_hint_point(),
			substation: m.heat_hint_substation()
		}[mode]
	);
</script>

<div
	class="heat-toolbar card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-2"
>
	<div class="flex flex-wrap items-center gap-1" role="toolbar" aria-label={m.heat_toolbar_label()}>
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

	{#if mode === 'pipe'}
		<select class="select select-sm mt-2" bind:value={pipeLevel} aria-label={m.heat_field_level()}>
			{#each lookups.levels as option (option.id)}
				<option value={option.id}>{levelLabel(String(option.id))}</option>
			{/each}
		</select>
	{:else if mode === 'fitting'}
		<select
			class="select select-sm mt-2"
			bind:value={fittingType}
			aria-label={m.water_field_fitting_type()}
		>
			{#each lookups.fitting_types as option (option.id)}
				<option value={String(option.id)}>{option.label}</option>
			{/each}
		</select>
	{:else if mode === 'structure'}
		<select
			class="select select-sm mt-2"
			bind:value={structureType}
			aria-label={m.water_field_structure_type()}
		>
			{#each lookups.structure_types as option (option.id)}
				<option value={String(option.id)}>{option.label}</option>
			{/each}
		</select>
	{/if}

	<p class="text-xs opacity-75 mt-2 max-w-md">{hint}</p>
</div>

<style>
	.heat-toolbar {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: calc(100% - 20rem);
	}
</style>
