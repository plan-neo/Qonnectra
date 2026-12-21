import { describe, expect, it } from 'vitest';

import { completeHeatStyles, DEFAULT_HEAT_STYLES, loadColor } from './heatStyles';

describe('completeHeatStyles', () => {
	it('returns the defaults for nothing stored', () => {
		expect(completeHeatStyles(undefined)).toEqual(DEFAULT_HEAT_STYLES);
	});

	it('keeps stored values and fills the rest', () => {
		const result = completeHeatStyles({
			supplyColor: '#ff0000',
			lines: { main: { width: 10, visible: false } }
		} as never);
		expect(result.supplyColor).toBe('#ff0000');
		expect(result.returnColor).toBe(DEFAULT_HEAT_STYLES.returnColor);
		expect(result.lines.main).toEqual({ width: 10, visible: false });
		expect(result.lines.service).toEqual(DEFAULT_HEAT_STYLES.lines.service);
	});
});

describe('loadColor', () => {
	it('runs from yellow to dark red and clamps', () => {
		expect(loadColor(0)).toBe('rgb(250, 204, 21)');
		expect(loadColor(1)).toBe('rgb(127, 29, 29)');
		expect(loadColor(5)).toBe(loadColor(1));
	});
});
