<script lang="ts">
	/**
	 * Sliders for the line width and spacing of the fibre multi-line display,
	 * used on the settings page and in the map next to the Mehrstrich button.
	 */
	import type { MultiLineSettings } from '$lib/map/multiLineSettings';
	import { Slider } from '@skeletonlabs/skeleton-svelte';

	import { m } from '$lib/paraglide/messages';

	import {
		completeMultiLineSettings,
		DEFAULT_MULTI_LINE_SETTINGS,
		MULTI_LINE_LIMITS
	} from '$lib/map/multiLineSettings';
	import { multiLineSettings } from '$lib/stores/store';

	const settings = $derived(completeMultiLineSettings($multiLineSettings));

	const rows: { key: keyof MultiLineSettings; label: () => string }[] = [
		{ key: 'lineWidth', label: () => m.settings_multi_line_width() },
		{ key: 'gap', label: () => m.settings_multi_line_gap() },
		{ key: 'singleWidth', label: () => m.settings_multi_line_single_width() }
	];

	function set(key: keyof MultiLineSettings, value: number) {
		$multiLineSettings = completeMultiLineSettings({ ...settings, [key]: value });
	}
</script>

<div class="flex flex-col gap-3">
	{#each rows as row (row.key)}
		<div class="flex items-center gap-3">
			<span class="text-xs w-28 shrink-0">{row.label()}</span>
			<div class="flex-1 min-w-24">
				<Slider
					value={[settings[row.key]]}
					onValueChange={(e) => set(row.key, e.value[0])}
					min={MULTI_LINE_LIMITS[row.key].min}
					max={MULTI_LINE_LIMITS[row.key].max}
					step={1}
				>
					<Slider.Control>
						<Slider.Track>
							<Slider.Range class="bg-primary-500" />
						</Slider.Track>
						<Slider.Thumb index={0} class="ring-primary-500">
							<Slider.HiddenInput name={`multi-line-${row.key}`} />
						</Slider.Thumb>
					</Slider.Control>
				</Slider>
			</div>
			<span class="text-xs font-mono w-10 text-right">{settings[row.key]} px</span>
		</div>
	{/each}
	<div class="flex justify-end">
		<button
			type="button"
			class="font-semibold text-sm text-primary-500 hover:text-primary-600-400"
			onclick={() => ($multiLineSettings = { ...DEFAULT_MULTI_LINE_SETTINGS })}
		>
			{m.common_reset_all()}
		</button>
	</div>
</div>
