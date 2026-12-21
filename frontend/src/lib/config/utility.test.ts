import { describe, expect, it } from 'vitest';

import { utilityForRoute } from './utility';

describe('utilityForRoute', () => {
	it('maps water pages to water', () => {
		expect(utilityForRoute('/project/[projectId=integer]/water/map')).toBe('water');
		expect(utilityForRoute('/project/[projectId=integer]/water/manage')).toBe('water');
	});

	it('maps sewer pages to sewer', () => {
		expect(utilityForRoute('/project/[projectId=integer]/sewer/map')).toBe('sewer');
		expect(utilityForRoute('/project/[projectId=integer]/sewer/flow')).toBe('sewer');
	});

	it('maps heating pages to heat', () => {
		expect(utilityForRoute('/project/[projectId=integer]/heat/map')).toBe('heat');
		expect(utilityForRoute('/project/[projectId=integer]/heat/load')).toBe('heat');
	});

	it('maps other project pages to fibre', () => {
		expect(utilityForRoute('/project/[projectId=integer]/map')).toBe('fiber');
		expect(utilityForRoute('/project/[projectId=integer]/network-schema')).toBe('fiber');
	});

	it('leaves shared and global pages alone', () => {
		expect(utilityForRoute('/project/[projectId=integer]/address')).toBeNull();
		expect(utilityForRoute('/settings')).toBeNull();
		expect(utilityForRoute(null)).toBeNull();
	});
});
