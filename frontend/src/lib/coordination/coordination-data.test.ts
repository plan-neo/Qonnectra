import { describe, expect, it } from 'vitest';

import { formatMeters, jointSaving, rangesOverlap, utilityLabel } from './coordination-data';

describe('coordination helpers', () => {
	it('computes the joint construction saving', () => {
		expect(jointSaving(1000, 180, 40)).toBe(72000);
		expect(jointSaving(-5, 180, 40)).toBe(0);
	});

	it('detects overlapping date ranges', () => {
		expect(rangesOverlap('2027-03-01', '2027-05-31', '2027-05-01', '2027-06-30')).toBe(true);
		expect(rangesOverlap('2027-03-01', '2027-03-31', '2027-04-01', '2027-04-30')).toBe(false);
	});

	it('formats metres and utility names', () => {
		expect(formatMeters(1234.4)).toBe('1.234 m');
		expect(utilityLabel('unknown')).toBe('unknown');
	});
});
