<script lang="ts">
	import type { SewerLineKey, SewerPointKey, SewerStyleConfig } from '$lib/map/sewerStyles';
	import { Switch } from '@skeletonlabs/skeleton-svelte';

	import { m } from '$lib/paraglide/messages';

	import {
		completeSewerStyles,
		DEFAULT_SEWER_STYLES,
		SEWER_LINE_KEYS,
		SEWER_POINT_KEYS
	} from '$lib/map/sewerStyles';
	import { sewerStyles } from '$lib/stores/store';

	import SizeSlider from './SizeSlider.svelte';
	import StyleCard from './StyleCard.svelte';
	import StyleSection from './StyleSection.svelte';
	import { randomHexColor } from './styleRecords';

	const styles = $derived(completeSewerStyles($sewerStyles));

	const lineNames: Record<SewerLineKey, () => string> = {
		combined: () => m.sewer_system_combined(),
		foul: () => m.sewer_system_foul(),
		storm: () => m.sewer_system_storm(),
		pressure: () => m.sewer_pipe_type_pressure(),
		connection: () => m.sewer_layer_connections()
	};
	const pointNames: Record<SewerPointKey, () => string> = {
		manhole: () => m.sewer_layer_manholes(),
		structure: () => m.sewer_layer_structures(),
		damage: () => m.sewer_layer_damages()
	};

	/** Switches of the section: setting key and label. */
	const toggles: { key: 'labels' | 'arrows' | 'byCondition'; label: () => string }[] = [
		{ key: 'labels', label: () => m.settings_sewer_labels() },
		{ key: 'arrows', label: () => m.settings_sewer_arrows() },
		{ key: 'byCondition', label: () => m.settings_sewer_by_condition() }
	];

	function update(change: (config: SewerStyleConfig) => void) {
		const next = structuredClone(styles);
		change(next);
		$sewerStyles = next;
	}

	function reset() {
		$sewerStyles = structuredClone(DEFAULT_SEWER_STYLES);
	}

	function randomize() {
		update((c) => {
			for (const key of SEWER_LINE_KEYS) c.lines[key].color = randomHexColor();
			for (const key of SEWER_POINT_KEYS) c.points[key].color = randomHexColor();
		});
	}
</script>

<StyleSection title={m.settings_sewer_style()} onrandomize={randomize} onreset={reset}>
	{#each toggles as toggle (toggle.key)}
		<div class="mt-4 flex items-center justify-between gap-4 text-sm">
			<p>{toggle.label()}</p>
			<Switch
				name="sewer-{toggle.key}"
				checked={styles[toggle.key]}
				onCheckedChange={() => update((c) => (c[toggle.key] = !c[toggle.key]))}
			>
				<Switch.Control>
					<Switch.Thumb />
				</Switch.Control>
				<Switch.HiddenInput />
			</Switch>
		</div>
	{/each}

	<div class="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
		{#each SEWER_LINE_KEYS as key (key)}
			{@const look = styles.lines[key]}
			<StyleCard
				name={lineNames[key]()}
				color={look.color}
				colorInputName="sewer-line-{key}"
				oncolorchange={(color) => update((c) => (c.lines[key].color = color))}
				onreset={() => update((c) => (c.lines[key] = { ...DEFAULT_SEWER_STYLES.lines[key] }))}
			>
				{#snippet preview()}
					<span
						class="block w-24 rounded-full transition-all"
						style:height="{look.width}px"
						style:background-color={look.color}
						style:opacity={look.visible ? 1 : 0.25}
					></span>
				{/snippet}
				<SizeSlider
					size={look.width}
					min={1}
					max={14}
					step={0.5}
					label={m.settings_water_width()}
					onsizechange={(width) => update((c) => (c.lines[key].width = width))}
				/>
				<label class="flex items-center gap-2 text-xs">
					<input
						type="checkbox"
						class="checkbox"
						checked={look.visible}
						onchange={(e) => update((c) => (c.lines[key].visible = e.currentTarget.checked))}
					/>
					{m.settings_water_visible()}
				</label>
			</StyleCard>
		{/each}

		{#each SEWER_POINT_KEYS as key (key)}
			{@const look = styles.points[key]}
			<StyleCard
				name={pointNames[key]()}
				color={look.color}
				colorInputName="sewer-point-{key}"
				oncolorchange={(color) => update((c) => (c.points[key].color = color))}
				onreset={() => update((c) => (c.points[key] = { ...DEFAULT_SEWER_STYLES.points[key] }))}
			>
				{#snippet preview()}
					<span
						class="block shadow-sm transition-all"
						class:rounded-full={key === 'manhole'}
						class:rotate-45={key !== 'manhole'}
						style:width="{look.size * 2}px"
						style:height="{look.size * 2}px"
						style:background-color={key === 'manhole' ? '#ffffff' : look.color}
						style:border={key === 'manhole' ? `3px solid ${look.color}` : 'none'}
						style:opacity={look.visible ? 1 : 0.25}
					></span>
				{/snippet}
				<SizeSlider
					size={look.size}
					min={2}
					max={20}
					onsizechange={(size) => update((c) => (c.points[key].size = size))}
				/>
				<label class="flex items-center gap-2 text-xs">
					<input
						type="checkbox"
						class="checkbox"
						checked={look.visible}
						onchange={(e) => update((c) => (c.points[key].visible = e.currentTarget.checked))}
					/>
					{m.settings_water_visible()}
				</label>
				{#if key === 'damage'}
					<p class="text-xs opacity-70">{m.settings_sewer_damage_hint()}</p>
				{/if}
			</StyleCard>
		{/each}
	</div>
</StyleSection>
