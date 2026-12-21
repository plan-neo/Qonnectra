import { describe, expect, it, vi } from 'vitest';

import { exportRequest, parseNetworks } from './networkExport';

vi.mock('$env/static/public', () => ({ PUBLIC_API_URL: 'https://api.test/api/v1/' }));

describe('parseNetworks', () => {
	it('keeps known networks in display order', () => {
		expect(parseNetworks('heat,fiber,gas')).toEqual(['fiber', 'heat']);
	});

	it('falls back to all networks', () => {
		expect(parseNetworks('')).toEqual(['fiber', 'water', 'sewer', 'heat']);
		expect(parseNetworks(null)).toEqual(['fiber', 'water', 'sewer', 'heat']);
	});
});

describe('exportRequest', () => {
	it('posts project, networks, styles and the polygon', () => {
		const { url, body } = exportRequest({
			projectId: '7',
			networks: ['water', 'sewer'],
			polygon: {
				type: 'Polygon',
				coordinates: [
					[
						[0, 0],
						[1, 0],
						[1, 1],
						[0, 0]
					]
				]
			}
		});
		expect(url).toBe('https://api.test/api/v1/netinfo/export/');
		expect(body.project).toBe(7);
		expect(body.networks).toBe('water,sewer');
		expect((body.polygon as { type: string }).type).toBe('Polygon');
		expect(body.styles).toHaveProperty('water');
	});

	it('sends no polygon for the whole network', () => {
		const { body } = exportRequest({ projectId: '7', networks: ['fiber'], polygon: null });
		expect(body.polygon).toBeNull();
	});
});
