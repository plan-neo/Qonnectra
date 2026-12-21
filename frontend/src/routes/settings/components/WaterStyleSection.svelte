<script lang="ts">
	import type { WaterLineKey, WaterPointKey, WaterStyleConfig } from '$lib/map/waterStyles';
	import { Switch } from '@skeletonlabs/skeleton-svelte';

	import { m } from '$lib/paraglide/messages';

	import {
		completeWaterStyles,
		DEFAULT_WATER_STYLES,
		WATER_LINE_KEYS,
		WATER_POINT_KEYS
	} from '$lib/map/waterStyles';
	import { waterStyles } from '$lib/stores/store';

	import SizeSlider from './SizeSlider.svelte';
	import StyleCard from './StyleCard.svelte';
	import StyleSection from './StyleSection.svelte';
	import { randomHexColor } from './styleRecords';

	const styles = $derived(completeWaterStyles($waterStyles));

	const lineNames: Record<WaterLineKey, () => string> = {
		transport: () => m.water_function_transport(),
		distribution: () => m.water_function_distribution(),
		service: () => m.water_function_service()
	};
	const pointNames: Record<WaterPointKey, () => string> = {
		valve: () => m.water_style_valve(),
		houseValve: () => m.water_style_house_valve(),
		hydrant: () => m.water_legend_hydrant(),
		otherFitting: () => m.water_legend_other_fitting(),
		structure: () => m.water_layer_structures(),
		connection: () => m.water_layer_connections()
	};

	function update(change: (config: WaterStyleConfig) => void) {
		const next = structuredClone(styles);
		change(next);
		$waterStyles = next;
	}

	function reset() {
		$waterStyles = structuredClone(DEFAULT_WATER_STYLES);
	}

	function randomize() {
		update((c) => {
			for (const key of WATER_LINE_KEYS) c.lines[key].color = randomHexColor();
			for (const key of WATER_POINT_KEYS) c.points[key].color = randomHexColor();
		});
	}
</script>

<StyleSection title={m.settings_water_style()} onrandomize={randomize} onreset={reset}>
	<div class="mt-4 flex items-center justify-between gap-4 text-sm">
		<p>{m.settings_water_labels()}</p>
		<Switch
			name="water-labels"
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
		{#each WATER_LINE_KEYS as key (key)}
			{@const look = styles.lines[key]}
			<StyleCard
				name={lineNames[key]()}
				color={look.color}
				colorInputName="water-line-{key}"
				oncolorchange={(color) => update((c) => (c.lines[key].color = color))}
				onreset={() => update((c) => (c.lines[key] = { ...DEFAULT_WATER_STYLES.lines[key] }))}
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

		{#each WATER_POINT_KEYS as key (key)}
			{@const look = styles.points[key]}
			<StyleCard
				name={pointNames[key]()}
				color={look.color}
				colorInputName="water-point-{key}"
				oncolorchange={(color) => update((c) => (c.points[key].color = color))}
				onreset={() => update((c) => (c.points[key] = { ...DEFAULT_WATER_STYLES.points[key] }))}
			>
				{#snippet preview()}
					<span
						class="block shadow-sm transition-all"
						class:rounded-full={key === 'hydrant' || key === 'connection'}
						class:rotate-45={key === 'valve' || key === 'houseValve' || key === 'structure'}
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
