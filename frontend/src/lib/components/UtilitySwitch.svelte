<script lang="ts">
	import type { Utility } from '$lib/config/utility';
	import { untrack } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { IconDroplet, IconFlame } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	import { readStoredView } from '$lib/map/storedView';
	import { withViewHash } from '$lib/map/viewHash';
	import { activeUtility } from '$lib/stores/store';
	import { tooltip } from '$lib/utils/tooltip';
	import { utilityForRoute } from '$lib/config/utility';

	import FiberIcon from './FiberIcon.svelte';
	import SewerIcon from './SewerIcon.svelte';

	/** The project links point at; null on a global page without a project. */
	const projectId = $derived(page.params.projectId ?? null);

	/** The utility of the current page (null on pages shared by all). */
	const routeUtility = $derived(utilityForRoute(page.route.id));

	/** The utility just clicked, shown at once while its map loads. */
	let pending = $state<Utility | null>(null);

	/** What the switch shows: the click in progress, else the page, else the last choice. */
	const shown = $derived(pending ?? routeUtility ?? $activeUtility);

	// A page of one utility switches the toggle along (deep links, back button).
	// Only the route triggers this, so a click is never undone before its page opens.
	$effect(() => {
		const utility = routeUtility;
		untrack(() => {
			if (utility && get(activeUtility) !== utility) activeUtility.set(utility);
		});
	});

	/**
	 * Switches the utility and opens its map on the same map section.
	 * @param utility - The utility to show.
	 */
	async function switchTo(utility: Utility) {
		if (utility === shown) return;
		activeUtility.set(utility);
		if (!projectId) return;
		pending = utility;
		const targets: Record<Utility, string> = {
			fiber: resolve('/project/[projectId=integer]/map', { projectId }),
			water: resolve('/project/[projectId=integer]/water/map', { projectId }),
			sewer: resolve('/project/[projectId=integer]/sewer/map', { projectId }),
			heat: resolve('/project/[projectId=integer]/heat/map', { projectId })
		};
		// The view is remembered on every move, also before the URL hash catches up.
		const view = readStoredView(projectId);
		const hash = view ? withViewHash(location.hash, view) : location.hash;
		try {
			// eslint-disable-next-line svelte/no-navigation-without-resolve -- target comes from resolve(); only a hash is appended
			await goto(`${targets[utility]}${hash}`);
		} finally {
			pending = null;
		}
	}

	const options: {
		id: Utility;
		label: () => string;
		icon: typeof IconDroplet | typeof FiberIcon;
	}[] = [
		{ id: 'fiber', label: () => m.utility_fiber(), icon: FiberIcon },
		{ id: 'water', label: () => m.utility_water(), icon: IconDroplet },
		{ id: 'sewer', label: () => m.utility_sewer(), icon: SewerIcon },
		{ id: 'heat', label: () => m.utility_heat(), icon: IconFlame }
	];
</script>

<div
	class="utility-switch btn-group preset-outlined-surface-200-800 shrink-0"
	role="radiogroup"
	aria-label={m.utility_switch_label()}
>
	{#each options as option (option.id)}
		{@const Icon = option.icon}
		{@const active = shown === option.id}
		<button
			type="button"
			role="radio"
			aria-checked={active}
			class="btn btn-sm gap-1 {active ? 'preset-filled-primary-500' : 'hover:preset-tonal'}"
			onclick={() => switchTo(option.id)}
			{@attach tooltip(option.label(), { position: 'bottom' })}
		>
			<Icon class="size-4" />
			<span class="hidden min-[1700px]:inline">{option.label()}</span>
		</button>
	{/each}
</div>
