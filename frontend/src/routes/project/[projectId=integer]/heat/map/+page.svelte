<script lang="ts">
	import type { HeatMapContext } from '$lib/components/heat/HeatMap.svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import HeatFeatureForm from '$lib/components/heat/HeatFeatureForm.svelte';
	import HeatLegend from '$lib/components/heat/HeatLegend.svelte';
	import HeatMap from '$lib/components/heat/HeatMap.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import { closeFeature, openFeature, queryFeature } from '$lib/utils/urlState';
	import { routeProjectId } from '$lib/context/project';
	import { HEAT_KINDS } from '$lib/remote/heat/heat-data';

	const projectId = $derived(routeProjectId());
	// `?feature=pipe:<uuid>` opens the drawer with that feature.
	const feature = $derived(queryFeature(page.url, HEAT_KINDS));
	let drawerTitle = $state('');

	/** Map click: show the feature under the pointer, or close the drawer. */
	function handleClick(event: { pixel: number[] }, context: HeatMapContext) {
		const hit = context.featureAt(event.pixel);
		if (hit) void openFeature(hit.kind, hit.id);
		else void closeFeature();
	}

	/** Link to the planning tab with the feature open, keeping the map view. */
	function planningHref(kind: string, id: string): string {
		return `${resolve('/project/[projectId=integer]/heat/planning', { projectId })}?feature=${kind}:${id}${page.url.hash}`;
	}
</script>

<svelte:head>
	<title>{m.nav_heat_map()}</title>
</svelte:head>

<div class="relative flex gap-4 h-full overflow-hidden">
	<div class="relative flex-1 h-full">
		<HeatMap {projectId} selected={feature} onclick={handleClick}>
			<HeatLegend />
		</HeatMap>
	</div>

	<Drawer open={feature !== null} title={feature ? drawerTitle : ''} onclose={closeFeature}>
		{#if feature}
			{#key `${feature.kind}:${feature.id}`}
				<QueryBoundary>
					<HeatFeatureForm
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
