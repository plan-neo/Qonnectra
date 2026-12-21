<script lang="ts">
	/** Warning shown for asbestos cement pipes (TRGS 519). */
	import { IconAlertTriangleFilled } from '@tabler/icons-svelte';

	import { m } from '$lib/paraglide/messages';

	let { length = null }: { length?: number | null } = $props();
</script>

<div
	class="mb-3 mr-4 flex gap-2 rounded-md border-2 border-warning-500 bg-warning-100 p-3 text-sm text-warning-950 dark:bg-warning-950/40 dark:text-warning-100"
	role="alert"
>
	<IconAlertTriangleFilled class="size-5 shrink-0 text-warning-600" />
	<div>
		<p class="font-semibold">
			{m.water_asbestos_title()}{length ? ` (${Math.round(length).toLocaleString('de-DE')} m)` : ''}
		</p>
		<p class="text-xs">{m.water_asbestos_text()}</p>
	</div>
</div>
