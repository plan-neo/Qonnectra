import type { Utility } from '$lib/config/utility';
import type BaseLayer from 'ol/layer/Base.js';
import { get } from 'svelte/store';

import { m } from '$lib/paraglide/messages';

import { createHeatLayer } from '$lib/map/heat';
import { completeHeatStyles } from '$lib/map/heatStyles';
import { createTrenchLayer } from '$lib/map/layers';
import { createSewerLayer } from '$lib/map/sewer';
import { completeSewerStyles } from '$lib/map/sewerStyles';
import { createTrenchTileSource } from '$lib/map/tileSources';
import { createWaterLayer } from '$lib/map/water';
import { completeWaterStyles } from '$lib/map/waterStyles';
import { heatStyles, sewerStyles, waterStyles } from '$lib/stores/store';

/**
 * One map layer per utility network of a project, in the user's styles, for
 * the cross-utility pages.
 * @param projectId - Project id.
 * @returns The layers keyed by utility.
 */
export function createNetworkLayers(projectId: string): Record<Utility, BaseLayer> {
	const noError = () => {};
	return {
		fiber: createTrenchLayer(createTrenchTileSource(projectId, undefined), m.utility_fiber()),
		water: createWaterLayer(
			'pipe',
			m.utility_water(),
			() => projectId,
			() => completeWaterStyles(get(waterStyles)),
			noError
		),
		sewer: createSewerLayer(
			'pipe',
			m.utility_sewer(),
			() => projectId,
			() => completeSewerStyles(get(sewerStyles)),
			noError
		),
		heat: createHeatLayer(
			'pipe',
			m.utility_heat(),
			() => projectId,
			() => completeHeatStyles(get(heatStyles)),
			noError
		)
	};
}
