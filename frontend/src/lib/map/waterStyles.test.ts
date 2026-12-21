import type { Style } from 'ol/style.js';
import Feature from 'ol/Feature.js';
import LineString from 'ol/geom/LineString.js';
import Point from 'ol/geom/Point.js';
import { describe, expect, it } from 'vitest';

import { fittingStyleKey, pipeStyle } from './water';
import { completeWaterStyles, DEFAULT_WATER_STYLES } from './waterStyles';

describe('completeWaterStyles', () => {
	it('fills missing parts with the defaults', () => {
		const config = completeWaterStyles({ lines: { service: { color: '#000000' } } } as never);
		expect(config.lines.service.color).toBe('#000000');
		expect(config.lines.service.width).toBe(DEFAULT_WATER_STYLES.lines.service.width);
		expect(config.points.hydrant).toEqual(DEFAULT_WATER_STYLES.points.hydrant);
		expect(config.labels).toBe(true);
	});
});

describe('water styles follow the settings', () => {
	const pipe = new Feature({
		geometry: new LineString([
			[0, 0],
			[10, 0]
		]),
		function: 'transport'
	});

	it('uses the configured colour and width', () => {
		const config = completeWaterStyles({
			lines: { transport: { color: '#ff0000', width: 9, visible: true } }
		} as never);
		const stroke = (pipeStyle(pipe, 1, config) as Style).getStroke();
		expect(stroke?.getColor()).toBe('#ff0000');
		expect(stroke?.getWidth()).toBe(9);
	});

	it('hides invisible element groups', () => {
		const config = completeWaterStyles({
			lines: { transport: { visible: false } }
		} as never);
		expect((pipeStyle(pipe, 1, config) as Style).getStroke()).toBeNull();
	});

	it('picks the point style of a fitting', () => {
		const props = (p: Record<string, unknown>) =>
			new Feature({ geometry: new Point([0, 0]), ...p }).getProperties();
		expect(fittingStyleKey(props({ is_valve: true, fitting_type_name: 'Schieber' }))).toBe('valve');
		expect(
			fittingStyleKey(props({ is_valve: true, fitting_type_name: 'Hausanschlussschieber' }))
		).toBe('houseValve');
		expect(fittingStyleKey(props({ fitting_type_name: 'Hydrant Unterflur' }))).toBe('hydrant');
		expect(fittingStyleKey(props({ fitting_type_name: 'Entleerung' }))).toBe('otherFitting');
	});
});
