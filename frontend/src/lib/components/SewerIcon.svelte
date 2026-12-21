<script lang="ts">
	/**
	 * Manhole cover seen from above: the symbol of the sewer network.
	 * Drawn in the stroke style of the Tabler icons used elsewhere.
	 */
	let { class: className = '', size = 24 }: { class?: string; size?: number } = $props();
</script>

<svg
	xmlns="http://www.w3.org/2000/svg"
	width={size}
	height={size}
	viewBox="0 0 24 24"
	fill="none"
	stroke="currentColor"
	stroke-width="2"
	stroke-linecap="round"
	stroke-linejoin="round"
	class={className}
	aria-hidden="true"
>
	<circle cx="12" cy="12" r="9" />
	<circle cx="12" cy="12" r="5.5" />
	<path d="M6.5 12h11" />
	<path d="M12 6.5v11" />
</svg>
