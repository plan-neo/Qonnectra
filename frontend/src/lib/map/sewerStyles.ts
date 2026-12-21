/**
 * User-adjustable layout of the sewer network layers (Einstellungen →
 * Abwassernetz). Stored per browser and synced like the other map styles.
 */

/** Style of a line element (sewers, house connections). */
export interface SewerLineStyle {
	color: string;
	width: number;
	visible: boolean;
}

/** Style of a point element (manholes, structures, damages). */
export interface SewerPointStyle {
	color: string;
	size: number;
	visible: boolean;
}

/** Element groups with their own layout. */
export const SEWER_LINE_KEYS = ['combined', 'foul', 'storm', 'pressure', 'connection'] as const;
export const SEWER_POINT_KEYS = ['manhole', 'structure', 'damage'] as const;
export type SewerLineKey = (typeof SEWER_LINE_KEYS)[number];
export type SewerPointKey = (typeof SEWER_POINT_KEYS)[number];

export interface SewerStyleConfig {
	lines: Record<SewerLineKey, SewerLineStyle>;
	points: Record<SewerPointKey, SewerPointStyle>;
	/** Show names, DN, slope and levels when zoomed in. */
	labels: boolean;
	/** Show the flow direction as arrows on the sewers. */
	arrows: boolean;
	/** Colour sewers by condition class instead of sewer system. */
	byCondition: boolean;
}

/** Colours of the condition classes 0 (immediate action) … 5 (no defects); index 6 = not inspected. */
export const CONDITION_COLORS = [
	'#7f1d1d',
	'#dc2626',
	'#f97316',
	'#eab308',
	'#84cc16',
	'#16a34a',
	'#94a3b8'
] as const;

export const DEFAULT_SEWER_STYLES: SewerStyleConfig = {
	lines: {
		combined: { color: '#a21caf', width: 5, visible: true },
		foul: { color: '#92400e', width: 5, visible: true },
		storm: { color: '#2563eb', width: 5, visible: true },
		pressure: { color: '#be123c', width: 4, visible: true },
		connection: { color: '#d97706', width: 2, visible: true }
	},
	points: {
		manhole: { color: '#334155', size: 6, visible: true },
		structure: { color: '#7c3aed', size: 10, visible: true },
		damage: { color: '#dc2626', size: 6, visible: true }
	},
	labels: true,
	arrows: true,
	byCondition: false
};

/**
 * Fills gaps in a stored config with the defaults, so a config saved by an
 * older version (or a hand-edited one) never breaks the map.
 * @param stored - Config from storage, possibly partial.
 * @returns A complete config.
 */
export function completeSewerStyles(
	stored: Partial<SewerStyleConfig> | null | undefined
): SewerStyleConfig {
	const lines = { ...DEFAULT_SEWER_STYLES.lines };
	const points = { ...DEFAULT_SEWER_STYLES.points };
	for (const key of SEWER_LINE_KEYS) {
		lines[key] = { ...DEFAULT_SEWER_STYLES.lines[key], ...(stored?.lines?.[key] ?? {}) };
	}
	for (const key of SEWER_POINT_KEYS) {
		points[key] = { ...DEFAULT_SEWER_STYLES.points[key], ...(stored?.points?.[key] ?? {}) };
	}
	return {
		lines,
		points,
		labels: stored?.labels ?? DEFAULT_SEWER_STYLES.labels,
		arrows: stored?.arrows ?? DEFAULT_SEWER_STYLES.arrows,
		byCondition: stored?.byCondition ?? DEFAULT_SEWER_STYLES.byCondition
	};
}

/**
 * Which line style a sewer uses: pressure mains their own, else by system.
 * @param props - Sewer properties (`pipe_type`, `system`).
 * @returns The style key.
 */
export function sewerLineKey(props: Record<string, unknown>): SewerLineKey {
	if (props.pipe_type === 'pressure') return 'pressure';
	if (props.system === 'foul' || props.system === 'storm') return props.system;
	return 'combined';
}

/**
 * Colour of a condition class.
 * @param value - 0 … 5, or null when not inspected.
 * @returns A hex colour.
 */
export function conditionColor(value: unknown): string {
	return typeof value === 'number' && value >= 0 && value <= 5
		? CONDITION_COLORS[value]
		: CONDITION_COLORS[6];
}
