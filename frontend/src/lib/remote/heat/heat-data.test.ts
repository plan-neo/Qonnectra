import { describe, expect, it } from 'vitest';

import { formatPower, heatLabel, levelLabel, mediumLabel } from './heat-data';

describe('heatLabel', () => {
	it('prefers the name', () => {
		expect(heatLabel('pipe', { name: 'FW-HL Wall 01' })).toBe('FW-HL Wall 01');
	});

	it('falls back to level / type and diameter', () => {
		expect(heatLabel('pipe', { level: 'main', diameter_dn: 200 })).toBe(
			`${levelLabel('main')} DN 200`
		);
		expect(heatLabel('fitting', { fitting_type_name: 'Absperrarmatur', diameter_dn: 80 })).toBe(
			'Absperrarmatur DN 80'
		);
		expect(heatLabel('substation', { address_label: 'Testweg 1' })).toBe('Testweg 1');
	});
});

describe('labels and formatting', () => {
	it('keeps unknown ids', () => {
		expect(levelLabel('x')).toBe('x');
		expect(mediumLabel('x')).toBe('x');
	});

	it('formats kW and MW', () => {
		expect(formatPower(850)).toBe('850 kW');
		expect(formatPower(2400)).toBe('2,4 MW');
		expect(formatPower(null)).toBe('');
	});
});
