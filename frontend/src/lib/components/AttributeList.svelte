<script lang="ts">
	/**
	 * Attributes as plain, fully legible label/value pairs: the read view of a
	 * feature outside the planning tab, instead of a disabled (greyed) form.
	 */
	let { rows }: { rows: { label: string; value: string | number | null | undefined }[] } = $props();
</script>

<dl class="mr-4 flex flex-col gap-3">
	{#each rows as row, index (index)}
		<div class="flex flex-col gap-0.5 border-b border-surface-200-800 pb-2">
			<dt class="text-xs font-medium uppercase tracking-wide text-surface-600-400">{row.label}</dt>
			<dd class="whitespace-pre-line text-sm">
				{row.value === null || row.value === undefined || row.value === '' ? '–' : row.value}
			</dd>
		</div>
	{/each}
</dl>
