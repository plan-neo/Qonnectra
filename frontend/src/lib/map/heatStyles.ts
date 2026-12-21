/**
 * User-adjustable layout of the district heating layers (Einstellungen →
 * Wärmenetz). Stored per browser and synced like the other map styles.
 */

/** Width and visibility of a network level; colours come from supply/return. */
export interface HeatLineStyle {
	width: number;
	visible: boolean;
}

/** Style of a point element (fittings, structures, substations). */
export interface HeatPointStyle {
	color: string;
	size: number;
	visible: boolean;
}

export const HEAT_LINE_KEYS = ['main', 'distribution', 'service'] as const;
export const HEAT_POINT_KEYS = [
	'valve',
	'houseValve',
	'otherFitting',
	'source',
	'structure',
	'substation'
] as const;
export type HeatLineKey = (typeof HEAT_LINE_KEYS)[number];
export type HeatPointKey = (typeof HEAT_POINT_KEYS)[number];

export interface HeatStyleConfig {
	/** Colour of the supply pipe (Vorlauf). */
	supplyColor: string;
	/** Colour of the return pipe (Rücklauf). */
	returnColor: string;
	lines: Record<HeatLineKey, HeatLineStyle>;
	points: Record<HeatPointKey, HeatPointStyle>;
	/** Show names, DN and loads when zoomed in. */
	labels: boolean;
}

export const DEFAULT_HEAT_STYLES: HeatStyleConfig = {
	supplyColor: '#dc2626',
	returnColor: '#2563eb',
	lines: {
		main: { width: 7, visible: true },
		distribution: { width: 4.5, visible: true },
		service: { width: 2.5, visible: true }
	},
	points: {
		valve: { color: '#991b1b', size: 7, visible: true },
		houseValve: { color: '#991b1b', size: 4, visible: true },
		otherFitting: { color: '#64748b', size: 6, visible: true },
		source: { color: '#ea580c', size: 12, visible: true },
		structure: { color: '#7c3aed', size: 9, visible: true },
		substation: { color: '#f59e0b', size: 5, visible: true }
	},
	labels: true
};

/**
 * Fills gaps in a stored config with the defaults, so a config saved by an
 * older version (or a hand-edited one) never breaks the map.
 * @param stored - Config from storage, possibly partial.
 * @returns A complete config.
 */
export function completeHeatStyles(
	stored: Partial<HeatStyleConfig> | null | undefined
): HeatStyleConfig {
	const lines = { ...DEFAULT_HEAT_STYLES.lines };
	const points = { ...DEFAULT_HEAT_STYLES.points };
	for (const key of HEAT_LINE_KEYS) {
		lines[key] = { ...DEFAULT_HEAT_STYLES.lines[key], ...(stored?.lines?.[key] ?? {}) };
	}
	for (const key of HEAT_POINT_KEYS) {
		points[key] = { ...DEFAULT_HEAT_STYLES.points[key], ...(stored?.points?.[key] ?? {}) };
	}
	return {
		supplyColor: stored?.supplyColor ?? DEFAULT_HEAT_STYLES.supplyColor,
		returnColor: stored?.returnColor ?? DEFAULT_HEAT_STYLES.returnColor,
		lines,
		points,
		labels: stored?.labels ?? DEFAULT_HEAT_STYLES.labels
	};
}

/**
 * Colour of a load relative to the largest load in the network
 * (yellow → orange → dark red), for the load balance view.
 * @param share - Load divided by the largest load, 0 … 1.
 * @returns A CSS colour.
 */
export function loadColor(share: number): string {
	const t = Math.max(0, Math.min(1, share));
	const stops: [number, number, number][] = [
		[250, 204, 21],
		[249, 115, 22],
		[220, 38, 38],
		[127, 29, 29]
	];
	const scaled = t * (stops.length - 1);
	const i = Math.min(stops.length - 2, Math.floor(scaled));
	const f = scaled - i;
	const [a, b] = [stops[i], stops[i + 1]];
	const mix = (k: number) => Math.round(a[k] + (b[k] - a[k]) * f);
	return `rgb(${mix(0)}, ${mix(1)}, ${mix(2)})`;
}
