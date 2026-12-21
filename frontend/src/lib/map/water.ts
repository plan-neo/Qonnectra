import type { WaterLineKey, WaterPointKey, WaterStyleConfig } from './waterStyles';
import type { WaterKind } from '$lib/remote/water/water-data';
import type { FeatureLike } from 'ol/Feature';
import { PUBLIC_API_URL } from '$env/static/public';
import GeoJSON from 'ol/format/GeoJSON.js';
import VectorLayer from 'ol/layer/Vector.js';
import { bbox as bboxStrategy } from 'ol/loadingstrategy.js';
import VectorSource from 'ol/source/Vector.js';
import { Circle, Fill, RegularShape, Stroke, Style, Text } from 'ol/style.js';

import { ensureFreshSession } from '$lib/utils/sessionKeepAlive';
import { ASBESTOS_COLOR, isAsbestos } from '$lib/water/asbestos';

import { DEFAULT_WATER_STYLES, WATER_LINE_KEYS } from './waterStyles';

/**
 * Map layers and styles of the water network (Wassernetz).
 */

/** Below this zoom the water layers are hidden (too dense to read). */
export const WATER_MIN_ZOOM = 13;
const RESOLUTION_Z0 = 156543.03392804097;

/**
 * Whether the map is zoomed in at least to a zoom level.
 * @param resolution - Map resolution in metres per pixel.
 * @param zoom - Zoom level to compare with.
 * @returns True at that zoom or closer.
 */
function atZoom(resolution: number, zoom: number): boolean {
	return resolution <= RESOLUTION_Z0 / 2 ** zoom;
}

/** Halo text style shared by all labels. */
function label(text: string, options: Partial<ConstructorParameters<typeof Text>[0]> = {}) {
	return new Text({
		text,
		font: '11px sans-serif',
		fill: new Fill({ color: '#0f172a' }),
		stroke: new Stroke({ color: '#ffffff', width: 3 }),
		...options
	});
}

/** Whether a feature is planned (dashed). */
function isPlanned(props: Record<string, unknown>): boolean {
	return typeof props.status_name === 'string' && props.status_name.toLowerCase() === 'geplant';
}

const HIDDEN = new Style({});

/** Styles without a label are shared, so a big network renders without creating thousands of objects. */
const styleCache = new Map<string, Style>();
function cachedStyle(key: string, make: () => Style): Style {
	let style = styleCache.get(key);
	if (!style) {
		style = make();
		styleCache.set(key, style);
	}
	return style;
}

/**
 * Style of a pipe: colour and width by function (from the settings), dashed
 * when planned, labelled with DN and material when zoomed in.
 * @param feature - Pipe feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function pipeStyle(
	feature: FeatureLike,
	resolution: number,
	config: WaterStyleConfig = DEFAULT_WATER_STYLES
): Style | Style[] {
	const props = feature.getProperties();
	const key = (WATER_LINE_KEYS as readonly string[]).includes(props.function as string)
		? (props.function as WaterLineKey)
		: 'distribution';
	const look = config.lines[key];
	if (!look.visible) return HIDDEN;
	const parts = [
		props.diameter_dn ? `DN ${props.diameter_dn}` : '',
		(props.material_name as string | null)?.split(' ')[0] ?? ''
	].filter(Boolean);
	const planned = isPlanned(props);
	const stroke = () =>
		new Stroke({ color: look.color, width: look.width, lineDash: planned ? [8, 6] : undefined });
	if (isAsbestos(props.material_name)) {
		// Asbestos cement: warning casing and a warning label close up.
		const casing = cachedStyle(
			`az-casing|${look.width}`,
			() =>
				new Style({
					stroke: new Stroke({ color: ASBESTOS_COLOR, width: look.width + 6, lineDash: [10, 6] }),
					zIndex: -1
				})
		);
		const main = new Style({
			stroke: stroke(),
			text:
				atZoom(resolution, 17) && key !== 'service'
					? label(`⚠ AZ${parts.length ? ' ' + parts[0] : ''}`, {
							placement: 'line',
							offsetY: -(look.width + 8)
						})
					: undefined
		});
		return [casing, main];
	}
	if (!(config.labels && atZoom(resolution, 18) && key !== 'service' && parts.length)) {
		return cachedStyle(
			`pipe|${look.color}|${look.width}|${planned}`,
			() => new Style({ stroke: stroke() })
		);
	}
	return new Style({
		stroke: stroke(),
		text: label(parts.join(' '), { placement: 'line', offsetY: -(look.width + 6) })
	});
}

/**
 * Which point style a fitting uses.
 * @param props - Fitting properties.
 * @returns The style key.
 */
export function fittingStyleKey(props: Record<string, unknown>): WaterPointKey {
	const type = String(props.fitting_type_name ?? '');
	if (type === 'Hausanschlussschieber') return 'houseValve';
	if (props.is_valve) return 'valve';
	if (type.startsWith('Hydrant')) return 'hydrant';
	return 'otherFitting';
}

/**
 * Style of a fitting: valves as squares (filled when normally closed),
 * hydrants as circles, other fittings as triangles.
 * @param feature - Fitting feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function fittingStyle(
	feature: FeatureLike,
	resolution: number,
	config: WaterStyleConfig = DEFAULT_WATER_STYLES
): Style {
	const props = feature.getProperties();
	const key = fittingStyleKey(props);
	const look = config.points[key];
	if (!look.visible) return HIDDEN;
	// House valves only make sense close up.
	if (key === 'houseValve' && !atZoom(resolution, 18)) return HIDDEN;
	let image;
	if (key === 'valve' || key === 'houseValve') {
		image = new RegularShape({
			points: 4,
			radius: look.size,
			angle: Math.PI / 4,
			fill: new Fill({ color: props.normally_open === false ? look.color : '#ffffff' }),
			stroke: new Stroke({ color: look.color, width: 2 })
		});
	} else if (key === 'hydrant') {
		image = new Circle({
			radius: look.size,
			fill: new Fill({ color: look.color }),
			stroke: new Stroke({ color: '#ffffff', width: 2 })
		});
	} else {
		image = new RegularShape({
			points: 3,
			radius: look.size,
			fill: new Fill({ color: look.color }),
			stroke: new Stroke({ color: '#ffffff', width: 1.5 })
		});
	}
	return new Style({
		image,
		text:
			config.labels && atZoom(resolution, 19) && key !== 'houseValve' && props.name
				? label(String(props.name), { offsetY: -(look.size + 8) })
				: undefined
	});
}

/**
 * Style of a structure: a labelled square.
 * @param feature - Structure feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function structureStyle(
	feature: FeatureLike,
	resolution: number,
	config: WaterStyleConfig = DEFAULT_WATER_STYLES
): Style {
	const props = feature.getProperties();
	const look = config.points.structure;
	if (!look.visible) return HIDDEN;
	return new Style({
		image: new RegularShape({
			points: 4,
			radius: look.size,
			angle: Math.PI / 4,
			fill: new Fill({ color: look.color }),
			stroke: new Stroke({ color: '#ffffff', width: 2 })
		}),
		text:
			config.labels && atZoom(resolution, 16) && props.name
				? label(String(props.name), { offsetY: look.size + 8, font: 'bold 11px sans-serif' })
				: undefined
	});
}

/**
 * Style of a service connection: a small circle.
 * @param feature - Connection feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function connectionStyle(
	feature: FeatureLike,
	resolution: number,
	config: WaterStyleConfig = DEFAULT_WATER_STYLES
): Style {
	const props = feature.getProperties();
	const look = config.points.connection;
	if (!look.visible) return HIDDEN;
	return new Style({
		image: new Circle({
			radius: look.size,
			fill: new Fill({ color: look.color }),
			stroke: new Stroke({ color: '#ffffff', width: 1.5 })
		}),
		text:
			config.labels && atZoom(resolution, 19) && props.meter_number
				? label(String(props.meter_number), { offsetY: look.size + 7, font: '10px sans-serif' })
				: undefined
	});
}

const STYLES: Record<
	WaterKind,
	(f: FeatureLike, r: number, c: WaterStyleConfig) => Style | Style[]
> = {
	pipe: pipeStyle,
	fitting: fittingStyle,
	structure: structureStyle,
	connection: connectionStyle
};

/** Draw order: pipes below points. */
const Z_INDEX: Record<WaterKind, number> = { pipe: 20, connection: 21, fitting: 22, structure: 23 };

/**
 * Builds a vector layer for one water feature kind, loading the features in
 * view from `water/map/`.
 * @param kind - Feature kind.
 * @param layerName - Name shown in the layer tree.
 * @param getProjectId - Returns the current project id.
 * @param getStyles - Returns the current layout settings.
 * @param onError - Called with a message when loading fails.
 * @returns The layer.
 */
export function createWaterLayer(
	kind: WaterKind,
	layerName: string,
	getProjectId: () => string,
	getStyles: () => WaterStyleConfig = () => DEFAULT_WATER_STYLES,
	onError?: (message: string) => void
): VectorLayer<VectorSource> {
	const format = new GeoJSON();
	const source = new VectorSource({
		strategy: bboxStrategy,
		loader: (extent, _resolution, projection, success, failure) => {
			const params = new URLSearchParams({
				kind,
				bbox: extent.join(','),
				project: getProjectId()
			});
			const url = `${PUBLIC_API_URL}water/map/?${params}`;
			const load = () => fetch(url, { credentials: 'include' });
			load()
				.then(async (response) => {
					if (response.status === 401) {
						await ensureFreshSession();
						response = await load();
					}
					if (!response.ok) throw new Error(response.statusText);
					return response.json();
				})
				.then((data) => {
					const features = format.readFeatures(data, {
						dataProjection: 'EPSG:3857',
						featureProjection: projection
					});
					source.addFeatures(features);
					success?.(features);
				})
				.catch((error: Error) => {
					source.removeLoadedExtent(extent);
					onError?.(error.message);
					failure?.();
				});
		}
	});
	return new VectorLayer({
		source,
		style: (feature, resolution) => STYLES[kind](feature, resolution, getStyles()),
		minZoom: WATER_MIN_ZOOM,
		declutter: kind === 'pipe' ? 'pipes' : 'points',
		zIndex: Z_INDEX[kind],
		properties: { layerId: `water-${kind}-layer`, layerName, waterKind: kind }
	});
}

/**
 * Style of the shut-off simulation overlay: affected pipes red, valves to
 * close as large marked squares, affected connections orange.
 * @param feature - Overlay feature with a `role` property.
 * @returns The style.
 */
export function shutoffStyle(feature: FeatureLike): Style | Style[] {
	switch (feature.get('role')) {
		case 'damage':
			return new Style({ stroke: new Stroke({ color: '#000000', width: 10, lineDash: [2, 6] }) });
		case 'pipe':
			return new Style({ stroke: new Stroke({ color: 'rgba(220, 38, 38, 0.75)', width: 9 }) });
		case 'valve':
			return [
				new Style({
					image: new Circle({
						radius: 14,
						fill: new Fill({ color: 'rgba(250, 204, 21, 0.85)' }),
						stroke: new Stroke({ color: '#b91c1c', width: 3 })
					})
				}),
				new Style({
					text: new Text({
						text: '✕',
						font: 'bold 14px sans-serif',
						fill: new Fill({ color: '#b91c1c' })
					})
				})
			];
		case 'connection':
			return new Style({
				image: new Circle({
					radius: 8,
					fill: new Fill({ color: 'rgba(249, 115, 22, 0.9)' }),
					stroke: new Stroke({ color: '#ffffff', width: 2 })
				})
			});
		default:
			return new Style({});
	}
}

/**
 * Highlight of the selected water feature.
 * @param feature - The selected feature.
 * @returns A halo style matching the geometry type.
 */
export function selectedStyle(feature: FeatureLike): Style {
	const type = feature.getGeometry()?.getType();
	if (type === 'Point') {
		return new Style({
			image: new Circle({
				radius: 13,
				fill: new Fill({ color: 'rgba(250, 204, 21, 0.35)' }),
				stroke: new Stroke({ color: '#eab308', width: 3 })
			})
		});
	}
	return new Style({ stroke: new Stroke({ color: 'rgba(250, 204, 21, 0.8)', width: 10 }) });
}
