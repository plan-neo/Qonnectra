/**
 * User-adjustable layout of the water network layers (Einstellungen →
 * Wassernetz). Stored per browser and synced like the other map styles.
 */

/** Style of a line element (pipes). */
export interface WaterLineStyle {
	color: string;
	width: number;
	visible: boolean;
}

/** Style of a point element (fittings, structures, connections). */
export interface WaterPointStyle {
	color: string;
	size: number;
	visible: boolean;
}

/** Element groups with their own layout. */
export const WATER_LINE_KEYS = ['transport', 'distribution', 'service'] as const;
export const WATER_POINT_KEYS = [
	'valve',
	'houseValve',
	'hydrant',
	'otherFitting',
	'structure',
	'connection'
] as const;
export type WaterLineKey = (typeof WATER_LINE_KEYS)[number];
export type WaterPointKey = (typeof WATER_POINT_KEYS)[number];

export interface WaterStyleConfig {
	lines: Record<WaterLineKey, WaterLineStyle>;
	points: Record<WaterPointKey, WaterPointStyle>;
	/** Show names, DN and meter numbers when zoomed in. */
	labels: boolean;
}

export const DEFAULT_WATER_STYLES: WaterStyleConfig = {
	lines: {
		transport: { color: '#1e3a8a', width: 6, visible: true },
		distribution: { color: '#2563eb', width: 4, visible: true },
		service: { color: '#38bdf8', width: 2.5, visible: true }
	},
	points: {
		valve: { color: '#1d4ed8', size: 7, visible: true },
		houseValve: { color: '#1d4ed8', size: 4, visible: true },
		hydrant: { color: '#dc2626', size: 6, visible: true },
		otherFitting: { color: '#64748b', size: 6, visible: true },
		structure: { color: '#7c3aed', size: 10, visible: true },
		connection: { color: '#0891b2', size: 5, visible: true }
	},
	labels: true
};

/**
 * Fills gaps in a stored config with the defaults, so a config saved by an
 * older version (or a hand-edited one) never breaks the map.
 * @param stored - Config from storage, possibly partial.
 * @returns A complete config.
 */
export function completeWaterStyles(
	stored: Partial<WaterStyleConfig> | null | undefined
): WaterStyleConfig {
	const lines = { ...DEFAULT_WATER_STYLES.lines };
	const points = { ...DEFAULT_WATER_STYLES.points };
	for (const key of WATER_LINE_KEYS) {
		lines[key] = { ...DEFAULT_WATER_STYLES.lines[key], ...(stored?.lines?.[key] ?? {}) };
	}
	for (const key of WATER_POINT_KEYS) {
		points[key] = { ...DEFAULT_WATER_STYLES.points[key], ...(stored?.points?.[key] ?? {}) };
	}
	return { lines, points, labels: stored?.labels ?? DEFAULT_WATER_STYLES.labels };
}
