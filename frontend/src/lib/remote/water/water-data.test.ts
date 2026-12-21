import { describe, expect, it } from 'vitest';

import { pipeFunctionLabel, waterLabel } from './water-data';

describe('waterLabel', () => {
	it('prefers the name', () => {
		expect(waterLabel('pipe', { name: 'VL Testweg 01' })).toBe('VL Testweg 01');
	});

	it('falls back to type and diameter', () => {
		expect(waterLabel('fitting', { fitting_type_name: 'Schieber', diameter_dn: 100 })).toBe(
			'Schieber DN 100'
		);
		expect(waterLabel('connection', { address_label: 'Testweg 1' })).toBe('Testweg 1');
	});

	it('labels pipes by function', () => {
		expect(waterLabel('pipe', { function: 'service', diameter_dn: 32 })).toBe(
			`${pipeFunctionLabel('service')} DN 32`
		);
		expect(pipeFunctionLabel('unknown')).toBe('unknown');
	});
});
