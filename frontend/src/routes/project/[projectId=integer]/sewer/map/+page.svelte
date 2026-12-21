<script lang="ts">
	import type { SewerMapContext } from '$lib/components/sewer/SewerMap.svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';

	import { m } from '$lib/paraglide/messages';

	import Drawer from '$lib/components/Drawer.svelte';
	import QueryBoundary from '$lib/components/QueryBoundary.svelte';
	import SewerFeatureForm from '$lib/components/sewer/SewerFeatureForm.svelte';
	import SewerLegend from '$lib/components/sewer/SewerLegend.svelte';
	import SewerMap from '$lib/components/sewer/SewerMap.svelte';
	import { closeFeature, openFeature, queryFeature } from '$lib/utils/urlState';
	import { routeProjectId } from '$lib/context/project';
	import { SEWER_KINDS } from '$lib/remote/sewer/sewer-data';

	const projectId = $derived(routeProjectId());
	// `?feature=pipe:<uuid>` opens the drawer with that feature.
	const feature = $derived(queryFeature(page.url, SEWER_KINDS));
	let drawerTitle = $state('');

	/** Map click: show the feature under the pointer, or close the drawer. */
	function handleClick(event: { pixel: number[] }, context: SewerMapContext) {
		const hit = context.featureAt(event.pixel);
		if (hit) void openFeature(hit.kind, hit.id);
		else void closeFeature();
	}

	/** Link to the planning tab with the feature open, keeping the map view. */
	function planningHref(kind: string, id: string): string {
		return `${resolve('/project/[projectId=integer]/sewer/planning', { projectId })}?feature=${kind}:${id}${page.url.hash}`;
	}
</script>

<svelte:head>
	<title>{m.nav_sewer_map()}</title>
</svelte:head>

<div class="relative flex gap-4 h-full overflow-hidden">
	<div class="relative flex-1 h-full">
		<SewerMap {projectId} selected={feature} onclick={handleClick}>
			<SewerLegend />
		</SewerMap>
	</div>

	<Drawer open={feature !== null} title={feature ? drawerTitle : ''} onclose={closeFeature}>
		{#if feature}
			{#key `${feature.kind}:${feature.id}`}
				<QueryBoundary>
					<SewerFeatureForm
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
