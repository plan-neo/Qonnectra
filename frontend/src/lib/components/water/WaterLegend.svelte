<script lang="ts">
	import { IconChevronDown, IconChevronUp } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { completeWaterStyles } from '$lib/map/waterStyles';
	import { waterStyles } from '$lib/stores/store';
	import { ASBESTOS_COLOR } from '$lib/water/asbestos';

	let collapsed = $state(false);
	const styles = $derived(completeWaterStyles($waterStyles));

	const lines = $derived([
		{ label: m.water_function_transport(), look: styles.lines.transport },
		{ label: m.water_function_distribution(), look: styles.lines.distribution },
		{ label: m.water_function_service(), look: styles.lines.service }
	]);
</script>

<div
	class="water-legend card preset-filled-surface-50-950 border border-surface-200-800 shadow-md text-xs"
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
			<li class="flex items-center gap-2">
				<span
					class="inline-block w-8 border-t-4 border-dashed"
					style:border-color={styles.lines.distribution.color}
				></span>
				{m.water_legend_planned()}
			</li>
			<li class="flex items-center gap-2">
				<span
					class="inline-block h-2.5 w-8 rounded-sm border-2 border-dashed"
					style:border-color={ASBESTOS_COLOR}
					style:background={styles.lines.distribution.color}
				></span>
				{m.water_legend_asbestos()}
			</li>
			{#if styles.points.valve.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rotate-45 border-2 bg-white"
							style:border-color={styles.points.valve.color}
						></span>
					</span>
					{m.water_legend_valve_open()}
				</li>
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rotate-45"
							style:background-color={styles.points.valve.color}
						></span>
					</span>
					{m.water_legend_valve_closed()}
				</li>
			{/if}
			{#if styles.points.hydrant.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rounded-full"
							style:background-color={styles.points.hydrant.color}
						></span>
					</span>
					{m.water_legend_hydrant()}
				</li>
			{/if}
			{#if styles.points.otherFitting.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-0 border-x-[6px] border-x-transparent border-b-[10px]"
							style:border-bottom-color={styles.points.otherFitting.color}
						></span>
					</span>
					{m.water_legend_other_fitting()}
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
					{m.water_layer_structures()}
				</li>
			{/if}
			{#if styles.points.connection.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-2.5 rounded-full"
							style:background-color={styles.points.connection.color}
						></span>
					</span>
					{m.water_layer_connections()}
				</li>
			{/if}
		</ul>
	{/if}
</div>

<style>
	.water-legend {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		min-width: 13rem;
	}
</style>
