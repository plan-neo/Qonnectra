import { describe, expect, it } from 'vitest';

import {
	completeMultiLineSettings,
	conduitLineCoords,
	DEFAULT_MULTI_LINE_SETTINGS,
	joinPoint,
	LINE_SPACING_PX,
	lineColor,
	lineDashFor,
	lineSpacingPx,
	NEUTRAL_LINE_COLOR,
	offsetLine,
	orientLine,
	slotOffsetPx,
	snapPoint
} from './multiLine';

describe('offsetLine', () => {
	it('moves a west-east line to the left (north) for positive offsets', () => {
		expect(
			offsetLine(
				[
					[0, 0],
					[10, 0]
				],
				2
			)
		).toEqual([
			[0, 2],
			[10, 2]
		]);
	});

	it('keeps parallel distance at a right-angle corner (mitre)', () => {
		const out = offsetLine(
			[
				[0, 0],
				[10, 0],
				[10, 10]
			],
			1
		);
		expect(out[1][0]).toBeCloseTo(9);
		expect(out[1][1]).toBeCloseTo(1);
		expect(out[2]).toEqual([9, 10]);
	});

	it('returns the input for zero offset', () => {
		const line = [
			[0, 0],
			[5, 5]
		];
		expect(offsetLine(line, 0)).toBe(line);
	});
});

describe('orientLine', () => {
	it('reverses east-west lines', () => {
		expect(
			orientLine([
				[10, 0],
				[0, 0]
			])
		).toEqual([
			[0, 0],
			[10, 0]
		]);
	});

	it('reverses north-south lines', () => {
		expect(
			orientLine([
				[0, 10],
				[0, 0]
			])
		).toEqual([
			[0, 0],
			[0, 10]
		]);
	});
});

describe('slotOffsetPx', () => {
	it('centres the bundle on the trench', () => {
		expect(slotOffsetPx(0, 1)).toBe(0);
		expect(slotOffsetPx(0, 3)).toBe(-LINE_SPACING_PX);
		expect(slotOffsetPx(2, 3)).toBe(LINE_SPACING_PX);
		expect(slotOffsetPx(0, 2)).toBe(-LINE_SPACING_PX / 2);
	});
});

describe('lineColor', () => {
	it('prefers the sheath colour, then the map colour, then neutral grey', () => {
		expect(lineColor({ display_color: '#dc2626', color: '#abcdef' })).toBe('#dc2626');
		expect(lineColor({ display_color: null, color: '#abcdef' })).toBe('#abcdef');
		expect(lineColor({ display_color: null, color: null })).toBe(NEUTRAL_LINE_COLOR);
	});
});

describe('joinPoint', () => {
	it('meets at the mitre corner for equal offsets', () => {
		const p = joinPoint([0, 0], [10, 0], [10, 10], 1, 1);
		expect(p[0]).toBeCloseTo(9);
		expect(p[1]).toBeCloseTo(1);
	});

	it('is the same point seen from both trenches', () => {
		// Trench A runs east into the node, trench B is digitised from its far end.
		const fromA = joinPoint([0, 0], [10, 0], [14, 9], 1.5, -0.5);
		const fromB = joinPoint([14, 9], [10, 0], [0, 0], 0.5, -1.5);
		expect(fromA[0]).toBeCloseTo(fromB[0]);
		expect(fromA[1]).toBeCloseTo(fromB[1]);
	});

	it('takes the middle where a straight line changes its slot', () => {
		expect(joinPoint([0, 0], [10, 0], [20, 0], 1, 0)).toEqual([10, 0.5]);
	});
});

describe('snapPoint', () => {
	it('drops the node onto the offset line of the parent conduit', () => {
		// Parent runs west-east, two spacings to the left (north).
		expect(snapPoint([5, -3], [0, 0, 10, 0, 2], 1.5)).toEqual([5, 3]);
	});
});

describe('conduitLineCoords', () => {
	it('snaps a house connection end onto its bundle line', () => {
		const coords = conduitLineCoords(
			[
				[5, -20],
				[5, 0]
			],
			{ u: 0, snap_end: [0, 0, 10, 0, -1] },
			1
		);
		expect(coords[1]).toEqual([5, -LINE_SPACING_PX]);
	});

	it('joins the neighbouring trench of the same conduit', () => {
		const coords = conduitLineCoords(
			[
				[0, 0],
				[10, 0]
			],
			{ u: 1, next: [10, 10, 1] },
			0.1
		);
		expect(coords[1][0]).toBeCloseTo(10 - LINE_SPACING_PX * 0.1);
		expect(coords[1][1]).toBeCloseTo(LINE_SPACING_PX * 0.1);
	});
});

describe('lineDashFor', () => {
	it('draws 7x16/12 bundles in blocks, planned lines dashed, others solid', () => {
		expect(lineDashFor({ conduit_type: '7x16/12' }, 5, false)).toEqual([10, 6]);
		expect(lineDashFor({ conduit_type: '12x10/6' }, 5, true)).toEqual([6, 4]);
		expect(lineDashFor({ conduit_type: '12x10/6' }, 5, false)).toBeUndefined();
		expect(lineDashFor({ conduit_type: '16/12', single: true }, 2, false)).toBeUndefined();
	});
});

describe('multi-line settings', () => {
	it('completes partial and out-of-range values', () => {
		expect(completeMultiLineSettings({ lineWidth: 99, gap: 'x' })).toEqual({
			...DEFAULT_MULTI_LINE_SETTINGS,
			lineWidth: 16
		});
		expect(completeMultiLineSettings(null)).toEqual(DEFAULT_MULTI_LINE_SETTINGS);
	});

	it('spaces the lines by width plus gap', () => {
		expect(lineSpacingPx({ lineWidth: 6, gap: 4, singleWidth: 2 })).toBe(10);
		const coords = conduitLineCoords(
			[
				[0, 0],
				[10, 0]
			],
			{ u: 1 },
			1,
			10
		);
		expect(coords[0]).toEqual([0, 10]);
	});
});
