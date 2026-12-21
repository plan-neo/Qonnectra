<script lang="ts">
	/**
	 * Picks a conduit's sheath colour (Mantelfarbe) from the microduct colours,
	 * with a swatch of the chosen colour (two-layer colours as stripes).
	 */
	import type { SheathColorOption } from '$lib/remote/conduit/attribute-options.remote';

	import { m } from '$lib/paraglide/messages';

	let {
		options,
		value = $bindable(null),
		name = 'sheath_color'
	}: { options: SheathColorOption[]; value?: number | null; name?: string } = $props();

	const selected = $derived(options.find((option) => option.id === value) ?? null);
	const swatch = $derived(
		selected
			? selected.hex2
				? `repeating-linear-gradient(90deg, ${selected.hex} 0 6px, ${selected.hex2} 6px 12px)`
				: selected.hex
			: 'transparent'
	);
</script>

<div class="flex items-center gap-2">
	<span
		class="inline-block h-8 w-8 shrink-0 rounded border border-surface-400-600"
		style:background={swatch}
		aria-hidden="true"
	></span>
	<select
		class="select"
		{name}
		value={value === null ? '' : String(value)}
		onchange={(event) => {
			const raw = (event.currentTarget as HTMLSelectElement).value;
			value = raw ? Number(raw) : null;
		}}
	>
		<option value="">{m.form_sheath_color_none()}</option>
		{#each options as option (option.id)}
			<option value={String(option.id)}>{option.name}</option>
		{/each}
	</select>
</div>
