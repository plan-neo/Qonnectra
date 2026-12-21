<script lang="ts">
	/**
	 * Fibre optic cable in cross-section: the sheath with its fibre cores.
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
	<!-- fibre optic cable in cross-section: sheath with fibre cores -->
	<circle cx="12" cy="12" r="9" />
	<circle cx="12" cy="12" r="1.5" />
	<circle cx="12" cy="6.8" r="1.5" />
	<circle cx="16.5" cy="14.6" r="1.5" />
	<circle cx="7.5" cy="14.6" r="1.5" />
</svg>
