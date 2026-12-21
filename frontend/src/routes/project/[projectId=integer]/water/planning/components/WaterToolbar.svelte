<script lang="ts">
	import type { WaterLookups, WaterMode } from '$lib/remote/water/water-data';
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
	import { pipeFunctionLabel } from '$lib/remote/water/water-data';

	let {
		mode = $bindable('select'),
		pipeFunction = $bindable('distribution'),
		fittingType = $bindable(''),
		structureType = $bindable(''),
		lookups,
		canEdit
	}: {
		mode: WaterMode;
		pipeFunction: string;
		fittingType: string;
		structureType: string;
		lookups: WaterLookups;
		canEdit: boolean;
	} = $props();

	const tools = $derived(
		[
			{ id: 'select', label: m.water_tool_select(), icon: IconHandClick, edit: false },
			{ id: 'pipe', label: m.water_tool_pipe(), icon: IconLineDashed, edit: true },
			{ id: 'fitting', label: m.water_tool_fitting(), icon: IconSquareRotated, edit: true },
			{ id: 'structure', label: m.water_tool_structure(), icon: IconBuildingFactory2, edit: true },
			{ id: 'connection', label: m.water_tool_connection(), icon: IconHome2, edit: true }
		].filter((tool) => canEdit || !tool.edit) as {
			id: WaterMode;
			label: string;
			icon: typeof IconCircleDot;
		}[]
	);

	const hint = $derived(
		{
			select: m.water_hint_select(),
			pipe: m.water_hint_pipe(),
			fitting: m.water_hint_fitting(),
			structure: m.water_hint_point(),
			connection: m.water_hint_connection()
		}[mode]
	);
</script>

<div
	class="water-toolbar card preset-filled-surface-50-950 border border-surface-200-800 shadow-md p-2"
>
	<div
		class="flex flex-wrap items-center gap-1"
		role="toolbar"
		aria-label={m.water_toolbar_label()}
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

	{#if mode === 'pipe'}
		<select
			class="select select-sm mt-2"
			bind:value={pipeFunction}
			aria-label={m.water_field_function()}
		>
			{#each lookups.functions as option (option.id)}
				<option value={option.id}>{pipeFunctionLabel(String(option.id))}</option>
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
	.water-toolbar {
		position: absolute;
		top: 1rem;
		left: 1rem;
		z-index: 10;
		max-width: calc(100% - 20rem);
	}
</style>
