import type { HeatLineKey, HeatPointKey, HeatStyleConfig } from './heatStyles';
import type { HeatKind } from '$lib/remote/heat/heat-data';
import type { FeatureLike } from 'ol/Feature';
import { PUBLIC_API_URL } from '$env/static/public';
import GeoJSON from 'ol/format/GeoJSON.js';
import VectorLayer from 'ol/layer/Vector.js';
import { bbox as bboxStrategy } from 'ol/loadingstrategy.js';
import VectorSource from 'ol/source/Vector.js';
import { Circle, Fill, RegularShape, Stroke, Style, Text } from 'ol/style.js';

import { ensureFreshSession } from '$lib/utils/sessionKeepAlive';

import { DEFAULT_HEAT_STYLES, HEAT_LINE_KEYS, loadColor } from './heatStyles';

/**
 * Map layers and styles of the district heating network (Wärmenetz).
 */

/** Below this zoom the heating layers are hidden (too dense to read). */
export const HEAT_MIN_ZOOM = 13;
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
 * Style of a heating pipe: supply red with return blue dashes for a pair,
 * one colour for a single conductor; width by network level, dashed outline
 * when planned, DN and pipe system when zoomed in.
 * @param feature - Pipe feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style(s).
 */
export function heatPipeStyle(
	feature: FeatureLike,
	resolution: number,
	config: HeatStyleConfig = DEFAULT_HEAT_STYLES
): Style | Style[] {
	const props = feature.getProperties();
	const key = (HEAT_LINE_KEYS as readonly string[]).includes(props.level as string)
		? (props.level as HeatLineKey)
		: 'distribution';
	const look = config.lines[key];
	if (!look.visible) return HIDDEN;
	const medium = String(props.medium ?? 'pair');
	const planned = isPlanned(props);
	const width = look.width;
	const base = cachedStyle(
		`heat|${medium}|${width}|${planned}|${config.supplyColor}|${config.returnColor}`,
		() => {
			if (medium === 'pair') {
				return new Style({
					stroke: new Stroke({
						color: config.returnColor,
						width,
						lineDash: planned ? [8, 6] : undefined
					})
				});
			}
			return new Style({
				stroke: new Stroke({
					color: medium === 'return' ? config.returnColor : config.supplyColor,
					width,
					lineDash: planned ? [8, 6] : undefined
				})
			});
		}
	);
	const styles: Style[] = [base];
	if (medium === 'pair') {
		styles.push(
			cachedStyle(
				`heat-core|${width}|${config.supplyColor}`,
				() =>
					new Style({
						stroke: new Stroke({ color: config.supplyColor, width: Math.max(1, width * 0.45) })
					})
			)
		);
	}
	if (config.labels && atZoom(resolution, 18) && key !== 'service') {
		const parts = [
			props.diameter_dn ? `DN ${props.diameter_dn}` : '',
			(props.pipe_system_name as string | null)?.split(' ')[0] ?? ''
		].filter(Boolean);
		if (parts.length) {
			styles.push(
				new Style({
					text: label(parts.join(' '), { placement: 'line', offsetY: -(width + 7) })
				})
			);
		}
	}
	return styles;
}

/**
 * Which point style a fitting uses.
 * @param props - Fitting properties.
 * @returns The style key.
 */
export function heatFittingKey(props: Record<string, unknown>): HeatPointKey {
	if (String(props.fitting_type_name ?? '') === 'Hausanschlussarmatur') return 'houseValve';
	if (props.is_valve) return 'valve';
	return 'otherFitting';
}

/**
 * Style of a fitting: valves as bow-tie squares (filled when normally
 * closed), other fittings as triangles.
 * @param feature - Fitting feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function heatFittingStyle(
	feature: FeatureLike,
	resolution: number,
	config: HeatStyleConfig = DEFAULT_HEAT_STYLES
): Style {
	const props = feature.getProperties();
	const key = heatFittingKey(props);
	const look = config.points[key];
	if (!look.visible) return HIDDEN;
	if (key === 'houseValve' && !atZoom(resolution, 18)) return HIDDEN;
	const closed = props.normally_open === false;
	const image = () =>
		key === 'otherFitting'
			? new RegularShape({
					points: 3,
					radius: look.size,
					fill: new Fill({ color: look.color }),
					stroke: new Stroke({ color: '#ffffff', width: 1.5 })
				})
			: new RegularShape({
					points: 4,
					radius: look.size,
					angle: Math.PI / 4,
					fill: new Fill({ color: closed ? look.color : '#ffffff' }),
					stroke: new Stroke({ color: look.color, width: 2 })
				});
	if (!(config.labels && atZoom(resolution, 19) && key !== 'houseValve' && props.name)) {
		return cachedStyle(
			`hfit|${key}|${look.color}|${look.size}|${closed}`,
			() => new Style({ image: image() })
		);
	}
	return new Style({
		image: image(),
		text: label(String(props.name), { offsetY: -(look.size + 8) })
	});
}

/**
 * Style of a structure: heat sources as large circles, others as squares.
 * @param feature - Structure feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function heatStructureStyle(
	feature: FeatureLike,
	resolution: number,
	config: HeatStyleConfig = DEFAULT_HEAT_STYLES
): Style {
	const props = feature.getProperties();
	const source = props.is_source === true;
	const look = config.points[source ? 'source' : 'structure'];
	if (!look.visible) return HIDDEN;
	return new Style({
		image: source
			? new Circle({
					radius: look.size,
					fill: new Fill({ color: look.color }),
					stroke: new Stroke({ color: '#ffffff', width: 3 })
				})
			: new RegularShape({
					points: 4,
					radius: look.size,
					angle: Math.PI / 4,
					fill: new Fill({ color: look.color }),
					stroke: new Stroke({ color: '#ffffff', width: 2 })
				}),
		text:
			config.labels && atZoom(resolution, source ? 14 : 17) && props.name
				? label(String(props.name), { offsetY: look.size + 9, font: 'bold 11px sans-serif' })
				: undefined
	});
}

/**
 * Style of a substation: a small square, labelled with its connected load close up.
 * @param feature - Substation feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function substationStyle(
	feature: FeatureLike,
	resolution: number,
	config: HeatStyleConfig = DEFAULT_HEAT_STYLES
): Style {
	const props = feature.getProperties();
	const look = config.points.substation;
	if (!look.visible) return HIDDEN;
	const image = () =>
		new RegularShape({
			points: 4,
			radius: look.size,
			angle: Math.PI / 4,
			fill: new Fill({ color: look.color }),
			stroke: new Stroke({ color: '#7c2d12', width: 1.5 })
		});
	if (!(config.labels && atZoom(resolution, 19) && typeof props.connected_load_kw === 'number')) {
		return cachedStyle(`hus|${look.color}|${look.size}`, () => new Style({ image: image() }));
	}
	return new Style({
		image: image(),
		text: label(`${Math.round(props.connected_load_kw)} kW`, {
			offsetY: look.size + 8,
			font: '10px sans-serif'
		})
	});
}

const STYLES: Record<HeatKind, (f: FeatureLike, r: number, c: HeatStyleConfig) => Style | Style[]> =
	{
		pipe: heatPipeStyle,
		fitting: heatFittingStyle,
		structure: heatStructureStyle,
		substation: substationStyle
	};

/** Draw order: pipes below points. */
const Z_INDEX: Record<HeatKind, number> = { pipe: 20, substation: 21, fitting: 22, structure: 23 };

/**
 * Builds a vector layer for one heating feature kind, loading the features in
 * view from `heat/map/`.
 * @param kind - Feature kind.
 * @param layerName - Name shown in the layer tree.
 * @param getProjectId - Returns the current project id.
 * @param getStyles - Returns the current layout settings.
 * @param onError - Called with a message when loading fails.
 * @returns The layer.
 */
export function createHeatLayer(
	kind: HeatKind,
	layerName: string,
	getProjectId: () => string,
	getStyles: () => HeatStyleConfig = () => DEFAULT_HEAT_STYLES,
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
			const url = `${PUBLIC_API_URL}heat/map/?${params}`;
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
		minZoom: HEAT_MIN_ZOOM,
		declutter: kind === 'pipe' ? 'heat-pipes' : 'heat-points',
		zIndex: Z_INDEX[kind],
		properties: { layerId: `heat-${kind}-layer`, layerName, heatKind: kind }
	});
}

/**
 * Style factory of the load balance overlay: pipe width and colour grow
 * with the connected load they carry.
 * @param maxLoad - Largest load in the network (kW).
 * @param getLoad - Load of a pipe feature in kW (0 when it carries none).
 * @returns A style function for the pipe layer.
 */
export function loadStyle(maxLoad: number, getLoad: (feature: FeatureLike) => number) {
	return (feature: FeatureLike, resolution: number): Style => {
		const kw = getLoad(feature);
		if (kw <= 0) {
			return cachedStyle(
				'load-none',
				() => new Style({ stroke: new Stroke({ color: 'rgba(148, 163, 184, 0.6)', width: 1.5 }) })
			);
		}
		const share = maxLoad > 0 ? Math.sqrt(kw / maxLoad) : 0;
		return new Style({
			stroke: new Stroke({ color: loadColor(share), width: 2 + share * 12 }),
			text:
				atZoom(resolution, 18) && kw > 0
					? label(kw >= 1000 ? `${(kw / 1000).toFixed(1)} MW` : `${Math.round(kw)} kW`, {
							placement: 'line',
							offsetY: -(10 + share * 6)
						})
					: undefined
		});
	};
}

export { selectedStyle as heatSelectedStyle, shutoffStyle as heatShutoffStyle } from './water';
