/** Settings of the fibre multi-line display, kept free of map imports so the stores can use them. */

/** Adjustable look of the multi-line display (Einstellungen → Mehrstrich). */
export interface MultiLineSettings {
	/** Width of a conduit bundle line in pixels. */
	lineWidth: number;
	/** Free space between two neighbouring lines in pixels. */
	gap: number;
	/** Width of single tubes (house connections) in pixels. */
	singleWidth: number;
}

export const DEFAULT_MULTI_LINE_SETTINGS: MultiLineSettings = {
	lineWidth: 5,
	gap: 3,
	singleWidth: 2
};

/** Allowed ranges of the settings, also used by the sliders. */
export const MULTI_LINE_LIMITS = {
	lineWidth: { min: 1, max: 16 },
	gap: { min: 0, max: 20 },
	singleWidth: { min: 1, max: 8 }
} as const;

/**
 * Fills missing or invalid values of stored settings with the defaults and
 * keeps them in range.
 * @param value - Stored settings, possibly partial or from an older version.
 * @returns Complete settings.
 */
export function completeMultiLineSettings(value: unknown): MultiLineSettings {
	const stored = (value && typeof value === 'object' ? value : {}) as Record<string, unknown>;
	const result = { ...DEFAULT_MULTI_LINE_SETTINGS };
	for (const key of Object.keys(MULTI_LINE_LIMITS) as (keyof MultiLineSettings)[]) {
		const raw = stored[key];
		if (typeof raw !== 'number' || !Number.isFinite(raw)) continue;
		const { min, max } = MULTI_LINE_LIMITS[key];
		result[key] = Math.min(max, Math.max(min, raw));
	}
	return result;
}

/**
 * Distance between the axes of two neighbouring lines in pixels.
 * @param settings - Multi-line settings.
 * @returns Line width plus gap.
 */
export function lineSpacingPx(settings: MultiLineSettings): number {
	return settings.lineWidth + settings.gap;
}
