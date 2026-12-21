<script lang="ts">
	import { IconChevronDown, IconChevronUp } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { completeSewerStyles, CONDITION_COLORS } from '$lib/map/sewerStyles';
	import { sewerStyles } from '$lib/stores/store';

	let collapsed = $state(false);
	const styles = $derived(completeSewerStyles($sewerStyles));

	const lines = $derived(
		styles.byCondition
			? []
			: [
					{ label: m.sewer_system_combined(), look: styles.lines.combined },
					{ label: m.sewer_system_foul(), look: styles.lines.foul },
					{ label: m.sewer_system_storm(), look: styles.lines.storm }
				]
	);
	const conditions = [0, 1, 2, 3, 4, 5].map((value) => ({
		label: `ZK ${value}`,
		color: CONDITION_COLORS[value]
	}));
</script>

<div
	class="sewer-legend card preset-filled-surface-50-950 border border-surface-200-800 shadow-md text-xs"
>
	<button
		type="button"
		class="flex w-full items-center justify-between gap-2 px-3 py-2 font-semibold"
		aria-expanded={!collapsed}
		onclick={() => (collapsed = !collapsed)}
	>
		<span>{m.water_legend()}</span>
		{#if collapsed}<IconChevronUp size={14} />{:else}<IconChevronDown size={14} />{/if}
	</button>
	{#if !collapsed}
		<ul class="flex flex-col gap-1.5 px-3 pb-3">
			{#each lines as line (line.label)}
				{#if line.look.visible}
					<li class="flex items-center gap-2">
						<span
							class="inline-block w-8 rounded"
							style:height="{Math.max(2, line.look.width)}px"
							style:background-color={line.look.color}
						></span>
						{line.label}
					</li>
				{/if}
			{/each}
			{#if styles.byCondition}
				<li class="font-medium">{m.sewer_field_condition()}</li>
				<li class="flex flex-wrap gap-1">
					{#each conditions as condition (condition.label)}
						<span class="rounded px-1.5 py-0.5 text-white" style:background-color={condition.color}
							>{condition.label}</span
						>
					{/each}
				</li>
			{/if}
			{#if styles.lines.pressure.visible}
				<li class="flex items-center gap-2">
					<span
						class="inline-block w-8 border-t-4 border-dashed"
						style:border-color={styles.lines.pressure.color}
					></span>
					{m.sewer_pipe_type_pressure()}
				</li>
			{/if}
			{#if styles.lines.connection.visible}
				<li class="flex items-center gap-2">
					<span
						class="inline-block w-8 rounded"
						style:height="{Math.max(2, styles.lines.connection.width)}px"
						style:background-color={styles.lines.connection.color}
					></span>
					{m.sewer_layer_connections()}
				</li>
			{/if}
			{#if styles.arrows}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">▲</span>
					{m.sewer_legend_flow_direction()}
				</li>
			{/if}
			{#if styles.points.manhole.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rounded-full border-2 bg-white"
							style:border-color={styles.points.manhole.color}
						></span>
					</span>
					{m.sewer_layer_manholes()}
				</li>
			{/if}
			{#if styles.points.structure.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3.5 rotate-45"
							style:background-color={styles.points.structure.color}
						></span>
					</span>
					{m.sewer_layer_structures()}
				</li>
			{/if}
			{#if styles.points.damage.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span class="inline-block size-3 rotate-45" style:background-color={CONDITION_COLORS[1]}
						></span>
					</span>
					{m.sewer_layer_damages()}
				</li>
			{/if}
		</ul>
	{/if}
</div>

<style>
	.sewer-legend {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		min-width: 13rem;
	}
</style>
