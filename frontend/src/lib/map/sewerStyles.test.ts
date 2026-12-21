import { describe, expect, it } from 'vitest';

import {
	completeSewerStyles,
	conditionColor,
	DEFAULT_SEWER_STYLES,
	sewerLineKey
} from './sewerStyles';

describe('completeSewerStyles', () => {
	it('returns the defaults for nothing stored', () => {
		expect(completeSewerStyles(null)).toEqual(DEFAULT_SEWER_STYLES);
	});

	it('keeps stored values and fills the rest', () => {
		const result = completeSewerStyles({
			lines: { storm: { color: '#000000', width: 9, visible: false } },
			byCondition: true
		} as never);
		expect(result.lines.storm).toEqual({ color: '#000000', width: 9, visible: false });
		expect(result.lines.foul).toEqual(DEFAULT_SEWER_STYLES.lines.foul);
		expect(result.byCondition).toBe(true);
		expect(result.arrows).toBe(true);
	});
});

describe('sewerLineKey', () => {
	it('separates pressure mains and systems', () => {
		expect(sewerLineKey({ pipe_type: 'pressure', system: 'combined' })).toBe('pressure');
		expect(sewerLineKey({ pipe_type: 'gravity', system: 'storm' })).toBe('storm');
		expect(sewerLineKey({ system: 'foul' })).toBe('foul');
		expect(sewerLineKey({})).toBe('combined');
	});
});

describe('conditionColor', () => {
	it('maps classes and falls back to grey', () => {
		expect(conditionColor(0)).toBe('#7f1d1d');
		expect(conditionColor(5)).toBe('#16a34a');
		expect(conditionColor(null)).toBe('#94a3b8');
	});
});
