<script lang="ts">
	import { IconChevronDown, IconChevronUp } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { completeHeatStyles } from '$lib/map/heatStyles';
	import { heatStyles } from '$lib/stores/store';

	let collapsed = $state(false);
	const styles = $derived(completeHeatStyles($heatStyles));

	const levels = $derived([
		{ label: m.heat_level_main(), look: styles.lines.main },
		{ label: m.heat_level_distribution(), look: styles.lines.distribution },
		{ label: m.heat_level_service(), look: styles.lines.service }
	]);
</script>

<div
	class="heat-legend card preset-filled-surface-50-950 border border-surface-200-800 shadow-md text-xs"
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
			{#each levels as line (line.label)}
				{#if line.look.visible}
					<li class="flex items-center gap-2">
						<span
							class="relative inline-flex w-8 items-center rounded"
							style:height="{Math.max(3, line.look.width)}px"
							style:background-color={styles.returnColor}
						>
							<span
								class="block w-full rounded"
								style:height="{Math.max(1, line.look.width * 0.45)}px"
								style:background-color={styles.supplyColor}
							></span>
						</span>
						{line.label}
					</li>
				{/if}
			{/each}
			<li class="flex items-center gap-2">
				<span class="inline-block h-1 w-8 rounded" style:background-color={styles.supplyColor}
				></span>
				{m.heat_medium_supply()}
			</li>
			<li class="flex items-center gap-2">
				<span class="inline-block h-1 w-8 rounded" style:background-color={styles.returnColor}
				></span>
				{m.heat_medium_return()}
			</li>
			{#if styles.points.valve.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rotate-45 border-2 bg-white"
							style:border-color={styles.points.valve.color}
						></span>
					</span>
					{m.heat_legend_valve()}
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
			{#if styles.points.source.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3.5 rounded-full"
							style:background-color={styles.points.source.color}
						></span>
					</span>
					{m.heat_legend_source()}
				</li>
			{/if}
			{#if styles.points.structure.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-3 rotate-45"
							style:background-color={styles.points.structure.color}
						></span>
					</span>
					{m.heat_layer_structures()}
				</li>
			{/if}
			{#if styles.points.substation.visible}
				<li class="flex items-center gap-2">
					<span class="w-8 flex justify-center">
						<span
							class="inline-block size-2.5 rotate-45"
							style:background-color={styles.points.substation.color}
						></span>
					</span>
					{m.heat_layer_substations()}
				</li>
			{/if}
		</ul>
	{/if}
</div>

<style>
	.heat-legend {
		position: absolute;
		left: 1rem;
		bottom: 2.5rem;
		z-index: 10;
		min-width: 13rem;
	}
</style>
