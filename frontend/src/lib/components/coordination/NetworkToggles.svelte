<script lang="ts">
	/** Checkboxes that show or hide the utility networks on a coordination map. */
	import type { Utility } from '$lib/config/utility';

	import { m } from '$lib/paraglide/messages';

	import {
		COORD_UTILITIES,
		UTILITY_COLORS,
		utilityLabel
	} from '$lib/coordination/coordination-data';

	let { visible = $bindable([...COORD_UTILITIES]) }: { visible?: Utility[] } = $props();
</script>

<fieldset class="flex flex-wrap gap-x-3 gap-y-1 text-xs">
	<legend class="mb-1 font-semibold">{m.coord_networks()}</legend>
	{#each COORD_UTILITIES as utility (utility)}
		<label class="flex items-center gap-1.5">
			<input
				type="checkbox"
				class="checkbox"
				checked={visible.includes(utility)}
				onchange={(e) =>
					(visible = e.currentTarget.checked
						? [...visible, utility]
						: visible.filter((u) => u !== utility))}
			/>
			<span class="inline-block size-2.5 rounded-full" style:background={UTILITY_COLORS[utility]}
			></span>
			{utilityLabel(utility)}
		</label>
	{/each}
</fieldset>
