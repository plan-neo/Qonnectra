<script lang="ts">
	import type { HeatLineKey, HeatPointKey, HeatStyleConfig } from '$lib/map/heatStyles';
	import { Switch } from '@skeletonlabs/skeleton-svelte';

	import { m } from '$lib/paraglide/messages';

	import {
		completeHeatStyles,
		DEFAULT_HEAT_STYLES,
		HEAT_LINE_KEYS,
		HEAT_POINT_KEYS
	} from '$lib/map/heatStyles';
	import { heatStyles } from '$lib/stores/store';

	import SizeSlider from './SizeSlider.svelte';
	import StyleCard from './StyleCard.svelte';
	import StyleSection from './StyleSection.svelte';
	import { randomHexColor } from './styleRecords';

	const styles = $derived(completeHeatStyles($heatStyles));

	const lineNames: Record<HeatLineKey, () => string> = {
		main: () => m.heat_level_main(),
		distribution: () => m.heat_level_distribution(),
		service: () => m.heat_level_service()
	};
	const pointNames: Record<HeatPointKey, () => string> = {
		valve: () => m.heat_legend_valve(),
		houseValve: () => m.heat_style_house_valve(),
		otherFitting: () => m.water_legend_other_fitting(),
		source: () => m.heat_legend_source(),
		structure: () => m.heat_layer_structures(),
		substation: () => m.heat_layer_substations()
	};

	function update(change: (config: HeatStyleConfig) => void) {
		const next = structuredClone(styles);
		change(next);
		$heatStyles = next;
	}

	function reset() {
		$heatStyles = structuredClone(DEFAULT_HEAT_STYLES);
	}

	function randomize() {
		update((c) => {
			c.supplyColor = randomHexColor();
			c.returnColor = randomHexColor();
			for (const key of HEAT_POINT_KEYS) c.points[key].color = randomHexColor();
		});
	}
</script>

<StyleSection title={m.settings_heat_style()} onrandomize={randomize} onreset={reset}>
	<div class="mt-4 flex items-center justify-between gap-4 text-sm">
		<p>{m.settings_heat_labels()}</p>
		<Switch
			name="heat-labels"
			checked={styles.labels}
			onCheckedChange={() => update((c) => (c.labels = !c.labels))}
		>
			<Switch.Control>
				<Switch.Thumb />
			</Switch.Control>
			<Switch.HiddenInput />
		</Switch>
	</div>

	<div class="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
		<StyleCard
			name={m.heat_medium_supply()}
			color={styles.supplyColor}
			colorInputName="heat-supply"
			oncolorchange={(color) => update((c) => (c.supplyColor = color))}
			onreset={() => update((c) => (c.supplyColor = DEFAULT_HEAT_STYLES.supplyColor))}
		>
			{#snippet preview()}
				<span class="block h-1.5 w-24 rounded-full" style:background-color={styles.supplyColor}
				></span>
			{/snippet}
		</StyleCard>
		<StyleCard
			name={m.heat_medium_return()}
			color={styles.returnColor}
			colorInputName="heat-return"
			oncolorchange={(color) => update((c) => (c.returnColor = color))}
			onreset={() => update((c) => (c.returnColor = DEFAULT_HEAT_STYLES.returnColor))}
		>
			{#snippet preview()}
				<span class="block h-1.5 w-24 rounded-full" style:background-color={styles.returnColor}
				></span>
			{/snippet}
		</StyleCard>

		{#each HEAT_LINE_KEYS as key (key)}
			{@const look = styles.lines[key]}
			<StyleCard
				name={lineNames[key]()}
				color={styles.supplyColor}
				colorInputName="heat-line-{key}"
				oncolorchange={(color) => update((c) => (c.supplyColor = color))}
				onreset={() => update((c) => (c.lines[key] = { ...DEFAULT_HEAT_STYLES.lines[key] }))}
			>
				{#snippet preview()}
					<span
						class="flex w-24 items-center rounded-full transition-all"
						style:height="{look.width}px"
						style:background-color={styles.returnColor}
						style:opacity={look.visible ? 1 : 0.25}
					>
						<span
							class="block w-full rounded-full"
							style:height="{Math.max(1, look.width * 0.45)}px"
							style:background-color={styles.supplyColor}
						></span>
					</span>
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

		{#each HEAT_POINT_KEYS as key (key)}
			{@const look = styles.points[key]}
			<StyleCard
				name={pointNames[key]()}
				color={look.color}
				colorInputName="heat-point-{key}"
				oncolorchange={(color) => update((c) => (c.points[key].color = color))}
				onreset={() => update((c) => (c.points[key] = { ...DEFAULT_HEAT_STYLES.points[key] }))}
			>
				{#snippet preview()}
					<span
						class="block shadow-sm transition-all"
						class:rounded-full={key === 'source'}
						class:rotate-45={key !== 'source' && key !== 'otherFitting'}
						style:width="{look.size * 2}px"
						style:height="{look.size * 2}px"
						style:background-color={key === 'valve' || key === 'houseValve'
							? '#ffffff'
							: look.color}
						style:border={key === 'valve' || key === 'houseValve'
							? `2px solid ${look.color}`
							: 'none'}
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
			</StyleCard>
		{/each}
	</div>
</StyleSection>
