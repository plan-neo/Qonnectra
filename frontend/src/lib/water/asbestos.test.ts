import { describe, expect, it } from 'vitest';

import { isAsbestos } from './asbestos';

describe('isAsbestos', () => {
	it('recognises asbestos cement names', () => {
		expect(isAsbestos('AZ (Asbestzement)')).toBe(true);
		expect(isAsbestos('Asbestzement')).toBe(true);
		expect(isAsbestos('PE-HD')).toBe(false);
		expect(isAsbestos('AZUR-Rohr')).toBe(false);
		expect(isAsbestos(null)).toBe(false);
	});
});
