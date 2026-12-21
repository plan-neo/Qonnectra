import type { SewerStyleConfig } from './sewerStyles';
import type { SewerKind } from '$lib/remote/sewer/sewer-data';
import type { FeatureLike } from 'ol/Feature';
import type { LineString } from 'ol/geom.js';
import { PUBLIC_API_URL } from '$env/static/public';
import GeoJSON from 'ol/format/GeoJSON.js';
import { Point } from 'ol/geom.js';
import VectorLayer from 'ol/layer/Vector.js';
import { bbox as bboxStrategy } from 'ol/loadingstrategy.js';
import VectorSource from 'ol/source/Vector.js';
import { Circle, Fill, RegularShape, Stroke, Style, Text } from 'ol/style.js';

import { ensureFreshSession } from '$lib/utils/sessionKeepAlive';

import { conditionColor, DEFAULT_SEWER_STYLES, sewerLineKey } from './sewerStyles';

/**
 * Map layers and styles of the sewer network (Abwasser).
 */

/** Below this zoom the sewer layers are hidden (too dense to read). */
export const SEWER_MIN_ZOOM = 13;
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
 * Arrow in flow direction at the middle of the longest segment of a line.
 * @param line - The sewer geometry (drawn upstream → downstream).
 * @param color - Arrow colour.
 * @param size - Arrow size in pixels.
 * @returns The arrow style, or null for a degenerate line.
 */
function flowArrow(line: LineString, color: string, size: number): Style | null {
	const coords = line.getCoordinates();
	let best = -1;
	let index = 0;
	for (let i = 0; i < coords.length - 1; i++) {
		const length = Math.hypot(coords[i + 1][0] - coords[i][0], coords[i + 1][1] - coords[i][1]);
		if (length > best) {
			best = length;
			index = i;
		}
	}
	if (best <= 0) return null;
	const [a, b] = [coords[index], coords[index + 1]];
	return new Style({
		geometry: new Point([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]),
		image: new RegularShape({
			points: 3,
			radius: size,
			rotation: Math.atan2(b[0] - a[0], b[1] - a[1]),
			fill: new Fill({ color }),
			stroke: new Stroke({ color: '#ffffff', width: 1.5 })
		})
	});
}

/**
 * Style of a sewer: colour by sewer system (or condition class), dashed when
 * planned, an arrow in flow direction and DN / slope when zoomed in.
 * @param feature - Sewer feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style(s).
 */
export function sewerPipeStyle(
	feature: FeatureLike,
	resolution: number,
	config: SewerStyleConfig = DEFAULT_SEWER_STYLES
): Style | Style[] {
	const props = feature.getProperties();
	const key = sewerLineKey(props);
	const look = config.lines[key];
	if (!look.visible) return HIDDEN;
	const color = config.byCondition ? conditionColor(props.condition_class) : look.color;
	const planned = isPlanned(props);
	const dash = planned ? [8, 6] : key === 'pressure' ? [12, 4, 2, 4] : undefined;
	const base = cachedStyle(
		`pipe|${color}|${look.width}|${dash?.join(',') ?? ''}`,
		() => new Style({ stroke: new Stroke({ color, width: look.width, lineDash: dash }) })
	);
	const styles: Style[] = [base];
	if (config.arrows && atZoom(resolution, 17) && key !== 'pressure') {
		const arrow = flowArrow(
			feature.getGeometry() as unknown as LineString,
			color,
			Math.max(5, look.width + 2)
		);
		if (arrow) styles.push(arrow);
	}
	if (config.labels && atZoom(resolution, 18)) {
		const parts = [
			props.diameter_dn ? `DN ${props.diameter_dn}` : '',
			typeof props.slope === 'number' ? `${props.slope.toFixed(1)} ‰` : ''
		].filter(Boolean);
		if (parts.length) {
			styles.push(
				new Style({
					text: label(parts.join('  '), { placement: 'line', offsetY: -(look.width + 7) })
				})
			);
		}
	}
	return styles.length === 1 ? base : styles;
}

/**
 * Style of a house connection: a thin line, shown only when zoomed in.
 * @param feature - Connection feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function sewerConnectionStyle(
	feature: FeatureLike,
	resolution: number,
	config: SewerStyleConfig = DEFAULT_SEWER_STYLES
): Style {
	const look = config.lines.connection;
	if (!look.visible || !atZoom(resolution, 16)) return HIDDEN;
	const planned = isPlanned(feature.getProperties());
	return cachedStyle(
		`conn|${look.color}|${look.width}|${planned}`,
		() =>
			new Style({
				stroke: new Stroke({
					color: look.color,
					width: look.width,
					lineDash: planned ? [6, 4] : undefined
				})
			})
	);
}

/**
 * Style of a manhole: a ring, labelled with name and depth close up.
 * @param feature - Manhole feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function manholeStyle(
	feature: FeatureLike,
	resolution: number,
	config: SewerStyleConfig = DEFAULT_SEWER_STYLES
): Style {
	const props = feature.getProperties();
	const look = config.points.manhole;
	if (!look.visible) return HIDDEN;
	const image = () =>
		new Circle({
			radius: look.size,
			fill: new Fill({ color: '#ffffff' }),
			stroke: new Stroke({ color: look.color, width: 2.5 })
		});
	if (!(config.labels && atZoom(resolution, 19) && props.name)) {
		return cachedStyle(`mh|${look.color}|${look.size}`, () => new Style({ image: image() }));
	}
	const depth =
		typeof props.cover_level === 'number' && typeof props.invert_level === 'number'
			? `\nT ${(props.cover_level - props.invert_level).toFixed(2)} m`
			: '';
	return new Style({
		image: image(),
		text: label(`${props.name}${depth}`, { offsetY: look.size + 14, font: '10px sans-serif' })
	});
}

/**
 * Style of a special structure: a labelled square (outlets with a darker border).
 * @param feature - Structure feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function sewerStructureStyle(
	feature: FeatureLike,
	resolution: number,
	config: SewerStyleConfig = DEFAULT_SEWER_STYLES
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
			stroke: new Stroke({ color: props.is_outlet ? '#0f172a' : '#ffffff', width: 2 })
		}),
		text:
			config.labels && atZoom(resolution, 15) && props.name
				? label(String(props.name), { offsetY: look.size + 8, font: 'bold 11px sans-serif' })
				: undefined
	});
}

/**
 * Style of a damage: a diamond in the colour of its condition class.
 * @param feature - Damage feature.
 * @param resolution - Map resolution.
 * @param config - Layout settings.
 * @returns The style.
 */
export function damageStyle(
	feature: FeatureLike,
	resolution: number,
	config: SewerStyleConfig = DEFAULT_SEWER_STYLES
): Style {
	const props = feature.getProperties();
	const look = config.points.damage;
	if (!look.visible || !atZoom(resolution, 16)) return HIDDEN;
	const color = conditionColor(props.condition_class);
	const image = () =>
		new RegularShape({
			points: 4,
			radius: look.size,
			fill: new Fill({ color }),
			stroke: new Stroke({ color: '#ffffff', width: 1.5 })
		});
	if (!(config.labels && atZoom(resolution, 19) && props.code)) {
		return cachedStyle(`dmg|${color}|${look.size}`, () => new Style({ image: image() }));
	}
	return new Style({
		image: image(),
		text: label(String(props.code), { offsetX: look.size + 12, font: 'bold 10px sans-serif' })
	});
}

const STYLES: Record<
	SewerKind,
	(f: FeatureLike, r: number, c: SewerStyleConfig) => Style | Style[]
> = {
	pipe: sewerPipeStyle,
	manhole: manholeStyle,
	connection: sewerConnectionStyle,
	structure: sewerStructureStyle,
	damage: damageStyle
};

/** Draw order: lines below points. */
const Z_INDEX: Record<SewerKind, number> = {
	connection: 19,
	pipe: 20,
	damage: 21,
	manhole: 22,
	structure: 23
};

/**
 * Builds a vector layer for one sewer feature kind, loading the features in
 * view from `sewer/map/`.
 * @param kind - Feature kind.
 * @param layerName - Name shown in the layer tree.
 * @param getProjectId - Returns the current project id.
 * @param getStyles - Returns the current layout settings.
 * @param onError - Called with a message when loading fails.
 * @returns The layer.
 */
export function createSewerLayer(
	kind: SewerKind,
	layerName: string,
	getProjectId: () => string,
	getStyles: () => SewerStyleConfig = () => DEFAULT_SEWER_STYLES,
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
			const url = `${PUBLIC_API_URL}sewer/map/?${params}`;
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
		minZoom: SEWER_MIN_ZOOM,
		declutter: kind === 'pipe' ? 'sewer-pipes' : kind === 'connection' ? false : 'sewer-points',
		zIndex: Z_INDEX[kind],
		properties: { layerId: `sewer-${kind}-layer`, layerName, sewerKind: kind }
	});
}

/**
 * Style of the flow path overlay: the path (downstream) or catchment
 * (upstream) highlighted, the start marked, connections and structures on
 * the path emphasised.
 * @param feature - Overlay feature with `role` and `direction` properties.
 * @returns The style.
 */
export function flowStyle(feature: FeatureLike): Style {
	const down = feature.get('direction') !== 'up';
	switch (feature.get('role')) {
		case 'start':
			return new Style({
				stroke: new Stroke({ color: '#000000', width: 11, lineDash: [2, 6] }),
				image: new Circle({
					radius: 12,
					fill: new Fill({ color: 'rgba(0, 0, 0, 0.25)' }),
					stroke: new Stroke({ color: '#000000', width: 3 })
				})
			});
		case 'pipe':
			return new Style({
				stroke: new Stroke({
					color: down ? 'rgba(6, 182, 212, 0.8)' : 'rgba(245, 158, 11, 0.8)',
					width: 9
				})
			});
		case 'connection':
			return new Style({
				stroke: new Stroke({
					color: down ? 'rgba(14, 116, 144, 0.9)' : 'rgba(194, 65, 12, 0.9)',
					width: 4
				})
			});
		case 'structure':
			return new Style({
				image: new Circle({
					radius: 15,
					fill: new Fill({ color: 'rgba(250, 204, 21, 0.6)' }),
					stroke: new Stroke({ color: '#a16207', width: 3 })
				})
			});
		default:
			return HIDDEN;
	}
}

/**
 * Highlight of the selected sewer feature.
 * @param feature - The selected feature.
 * @returns A halo style matching the geometry type.
 */
export function sewerSelectedStyle(feature: FeatureLike): Style {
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
