import { describe, expect, it } from 'vitest';

import { conditionLabel, damageLabel, sewerLabel, systemLabel } from './sewer-data';

describe('sewerLabel', () => {
	it('prefers the name', () => {
		expect(sewerLabel('pipe', { name: 'H Holstenstraße 03' })).toBe('H Holstenstraße 03');
	});

	it('falls back to system and diameter, address or damage code', () => {
		expect(sewerLabel('pipe', { system: 'storm', diameter_dn: 400 })).toBe(
			`${systemLabel('storm')} DN 400`
		);
		expect(sewerLabel('connection', { address_label: 'Testweg 1' })).toBe('Testweg 1');
		expect(sewerLabel('damage', { code: 'BBA' })).toBe(damageLabel('BBA'));
	});
});

describe('labels', () => {
	it('keeps unknown ids and formats condition classes', () => {
		expect(systemLabel('unknown')).toBe('unknown');
		expect(damageLabel('XYZ')).toBe('XYZ');
		expect(damageLabel('BAB').startsWith('BAB – ')).toBe(true);
		expect(conditionLabel(2).startsWith('ZK 2 – ')).toBe(true);
		expect(conditionLabel(null)).toBe('');
	});
});
