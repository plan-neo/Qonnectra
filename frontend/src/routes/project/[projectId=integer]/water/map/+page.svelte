<script lang="ts">
	import type { WaterMapContext } from '$lib/components/water/WaterMap.svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import WaterFeatureForm from '$lib/components/water/WaterFeatureForm.svelte';
	import WaterLegend from '$lib/components/water/WaterLegend.svelte';
	import WaterMap from '$lib/components/water/WaterMap.svelte';
	import { closeFeature, openFeature, queryFeature } from '$lib/utils/urlState';
	import { routeProjectId } from '$lib/context/project';
	import { WATER_KINDS } from '$lib/remote/water/water-data';

	const projectId = $derived(routeProjectId());
	// `?feature=pipe:<uuid>` opens the drawer with that feature.
	const feature = $derived(queryFeature(page.url, WATER_KINDS));
	let drawerTitle = $state('');

	/** Map click: show the feature under the pointer, or close the drawer. */
	function handleClick(event: { pixel: number[] }, context: WaterMapContext) {
		const hit = context.featureAt(event.pixel);
		if (hit) void openFeature(hit.kind, hit.id);
		else void closeFeature();
	}

	/** Link to the planning tab with the feature open, keeping the map view. */
	function planningHref(kind: string, id: string): string {
		return `${resolve('/project/[projectId=integer]/water/planning', { projectId })}?feature=${kind}:${id}${page.url.hash}`;
	}
</script>

<svelte:head>
	<title>{m.nav_water_map()}</title>
</svelte:head>

<div class="relative flex gap-4 h-full overflow-hidden">
	<div class="relative flex-1 h-full">
		<WaterMap {projectId} selected={feature} onclick={handleClick}>
			<WaterLegend />
		</WaterMap>
	</div>

	<Drawer open={feature !== null} title={feature ? drawerTitle : ''} onclose={closeFeature}>
		{#if feature}
			{#key `${feature.kind}:${feature.id}`}
				<QueryBoundary>
					<WaterFeatureForm
						kind={feature.kind}
						uuid={feature.id}
						readonly={true}
						editHref={planningHref(feature.kind, feature.id)}
						ontitle={(title) => (drawerTitle = title)}
					/>
				</QueryBoundary>
			{/key}
		{/if}
	</Drawer>
</div>
