<script lang="ts">
	import { Slider } from '@skeletonlabs/skeleton-svelte';

	import { m } from '$lib/paraglide/messages';

	let {
		size,
		onsizechange,
		min = 3,
		max = 30,
		step = 1,
		label = m.settings_node_type_size()
	}: {
		size: number;
		onsizechange: (size: number) => void;
		min?: number;
		max?: number;
		step?: number;
		label?: string;
	} = $props();
</script>

<div class="flex items-center gap-3">
	<span class="text-xs w-16">{label}</span>
	<div class="flex-1">
		<Slider value={[size]} onValueChange={(e) => onsizechange(e.value[0])} {max} {min} {step}>
			<Slider.Control>
				<Slider.Track>
					<Slider.Range class="bg-primary-500" />
				</Slider.Track>
				<Slider.Thumb index={0} class="ring-primary-500">
					<Slider.HiddenInput />
				</Slider.Thumb>
			</Slider.Control>
		</Slider>
	</div>
	<span class="text-xs font-mono w-4 text-right">{size}</span>
</div>
