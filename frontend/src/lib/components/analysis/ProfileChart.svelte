<script lang="ts">
	/** Longitudinal section of a sewer path: cover, invert and crown levels. */
	import type { ProfileSegment, ProfileStation } from '$lib/analysis/analysis-data';

	let { stations, segments }: { stations: ProfileStation[]; segments: ProfileSegment[] } = $props();

	const W = 1000;
	const H = 220;
	const PAD = { left: 48, right: 12, top: 26, bottom: 24 };

	const length = $derived(Math.max(1, stations.at(-1)?.x ?? 1));
	const levels = $derived(
		[
			...stations.flatMap((s) => [s.cover, s.invert]),
			...segments.flatMap((s) => [
				s.inv0,
				s.inv1,
				s.inv0 !== null && s.dn ? s.inv0 + s.dn / 1000 : null
			])
		].filter((v): v is number => typeof v === 'number')
	);
	const minY = $derived(levels.length ? Math.floor(Math.min(...levels) - 0.5) : 0);
	const maxY = $derived(levels.length ? Math.ceil(Math.max(...levels) + 0.5) : 1);

	const sx = (x: number) => PAD.left + (x / length) * (W - PAD.left - PAD.right);
	const sy = (y: number) =>
		PAD.top + ((maxY - y) / Math.max(maxY - minY, 0.1)) * (H - PAD.top - PAD.bottom);

	const ground = $derived(
		stations
			.filter((s) => s.cover !== null)
			.map((s) => `${sx(s.x)},${sy(s.cover as number)}`)
			.join(' ')
	);
	const ticks = $derived.by(() => {
		const span = maxY - minY;
		const step = span > 20 ? 5 : span > 8 ? 2 : 1;
		const out: number[] = [];
		for (let y = Math.ceil(minY / step) * step; y <= maxY; y += step) out.push(y);
		return out;
	});
	const labelEvery = $derived(Math.max(1, Math.ceil(stations.length / 14)));
</script>

<svg viewBox="0 0 {W} {H}" class="w-full h-auto" role="img" aria-label="Längsschnitt">
	{#each ticks as y (y)}
		<line
			x1={PAD.left}
			x2={W - PAD.right}
			y1={sy(y)}
			y2={sy(y)}
			stroke="currentColor"
			stroke-opacity="0.12"
		/>
		<text x={PAD.left - 6} y={sy(y) + 4} text-anchor="end" font-size="11" fill="currentColor"
			>{y}</text
		>
	{/each}
	<text x="4" y="14" font-size="11" fill="currentColor">m ü. NHN</text>

	{#each stations as s (s.x)}
		{#if s.cover !== null && s.invert !== null}
			<line
				x1={sx(s.x)}
				x2={sx(s.x)}
				y1={sy(s.cover)}
				y2={sy(s.invert)}
				stroke="#6b7280"
				stroke-width="3"
			/>
		{/if}
	{/each}
	{#if ground}
		<polyline points={ground} fill="none" stroke="#92400e" stroke-width="2" />
	{/if}
	{#each segments as seg, i (i)}
		{#if seg.inv0 !== null && seg.inv1 !== null}
			<polygon
				points="{sx(seg.x0)},{sy(seg.inv0)} {sx(seg.x1)},{sy(seg.inv1)} {sx(seg.x1)},{sy(
					seg.inv1 + (seg.dn ?? 300) / 1000
				)} {sx(seg.x0)},{sy(seg.inv0 + (seg.dn ?? 300) / 1000)}"
				fill={seg.slope !== null && seg.slope < 0 ? 'rgba(220,38,38,0.5)' : 'rgba(37,99,235,0.35)'}
				stroke="#2563eb"
				stroke-width="1"
			>
				<title>{seg.name ?? ''} DN {seg.dn ?? '?'}, {seg.slope ?? '?'} ‰</title>
			</polygon>
		{/if}
	{/each}
	{#each stations as s, i (s.x)}
		{#if s.name && i % labelEvery === 0}
			<text
				x={sx(s.x)}
				y={PAD.top - 8}
				font-size="10"
				fill="currentColor"
				text-anchor="middle"
				transform="rotate(-20 {sx(s.x)} {PAD.top - 8})">{s.name}</text
			>
		{/if}
	{/each}
	<text x={W - PAD.right} y={H - 6} text-anchor="end" font-size="11" fill="currentColor"
		>{Math.round(length)} m</text
	>
	<text x={PAD.left} y={H - 6} font-size="11" fill="currentColor">0 m</text>
</svg>
