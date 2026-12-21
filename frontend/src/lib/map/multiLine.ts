import type { MultiLineSettings } from './multiLineSettings';
import type { FeatureLike } from 'ol/Feature';
import type OlMap from 'ol/Map.js';
import { PUBLIC_API_URL } from '$env/static/public';
import GeoJSON from 'ol/format/GeoJSON.js';
import LineString from 'ol/geom/LineString.js';
import VectorLayer from 'ol/layer/Vector.js';
import { bbox as bboxStrategy } from 'ol/loadingstrategy.js';
import VectorSource from 'ol/source/Vector.js';
import { Circle as CircleStyle, Stroke, Style, Text } from 'ol/style.js';
import Fill from 'ol/style/Fill.js';

import { ensureFreshSession } from '$lib/utils/sessionKeepAlive';

import { DEFAULT_MULTI_LINE_SETTINGS, lineSpacingPx } from './multiLineSettings';

/**
 * Multi-line display (Mehrstrichdarstellung): every conduit in a trench is
 * drawn as its own line, side by side with a fixed on-screen spacing,
 * instead of one line per trench.
 */

/** Pixels between two neighbouring lines of a bundle. */
export const LINE_SPACING_PX = 8;
/** Line width in pixels. */
export const LINE_WIDTH_PX = 5;
/** Below this zoom the bundle is too dense to read, the layer stays hidden. */
export const MULTI_LINE_MIN_ZOOM = 16;

export {
	completeMultiLineSettings,
	DEFAULT_MULTI_LINE_SETTINGS,
	lineSpacingPx,
	MULTI_LINE_LIMITS
} from './multiLineSettings';
export type { MultiLineSettings } from './multiLineSettings';

/**
 * Orients a line west to east (or south to north when vertical), so the
 * left/right order of a bundle is the same in every trench, whichever way
 * the trench was digitised.
 * @param coords - Line coordinates.
 * @returns The coordinates, reversed when needed.
 */
export function orientLine(coords: number[][]): number[][] {
	if (coords.length < 2) return coords;
	const first = coords[0];
	const last = coords[coords.length - 1];
	const dx = last[0] - first[0];
	const dy = last[1] - first[1];
	const reverse = Math.abs(dx) >= Math.abs(dy) ? dx < 0 : dy < 0;
	return reverse ? [...coords].reverse() : coords;
}

/**
 * Offsets a polyline sideways by a fixed distance, with mitred joins.
 * Positive offsets go to the left of the direction of travel.
 * @param coords - Line coordinates in a projected CRS.
 * @param offset - Distance in map units.
 * @returns The offset coordinates (same vertex count).
 */
export function offsetLine(coords: number[][], offset: number): number[][] {
	if (offset === 0 || coords.length < 2) return coords;

	const normals: number[][] = [];
	for (let i = 0; i < coords.length - 1; i++) {
		const dx = coords[i + 1][0] - coords[i][0];
		const dy = coords[i + 1][1] - coords[i][1];
		const len = Math.hypot(dx, dy) || 1;
		normals.push([-dy / len, dx / len]);
	}

	return coords.map((point, i) => {
		if (i === 0 || i === coords.length - 1) {
			const n = normals[Math.min(i, normals.length - 1)];
			return [point[0] + n[0] * offset, point[1] + n[1] * offset];
		}
		const a = normals[i - 1];
		const b = normals[i];
		const mx = a[0] + b[0];
		const my = a[1] + b[1];
		const mlen = Math.hypot(mx, my);
		if (mlen < 1e-9) {
			// The line turns back on itself: fall back to the incoming normal.
			return [point[0] + a[0] * offset, point[1] + a[1] * offset];
		}
		const ux = mx / mlen;
		const uy = my / mlen;
		// Mitre length, capped so sharp corners do not spike out.
		const cos = ux * b[0] + uy * b[1];
		const scale = Math.min(1 / Math.max(cos, 1e-6), 3);
		return [point[0] + ux * offset * scale, point[1] + uy * offset * scale];
	});
}

/**
 * Screen offset (in pixels) of a line in its bundle, centred on the trench.
 * @param slot - Zero-based position of the line in the bundle.
 * @param count - Number of lines in the bundle.
 * @returns Offset in pixels; 0 for a single line.
 */
export function slotOffsetPx(slot: number, count: number): number {
	return (slot - (count - 1) / 2) * LINE_SPACING_PX;
}

/** Colour of a conduit without sheath colour (Mantelfarbe) or map colour. */
export const NEUTRAL_LINE_COLOR = '#a1a1aa';
/** Line width of single tubes (house connections) in pixels. */
export const SINGLE_LINE_WIDTH_PX = 2;
/** From this zoom on the branch points of conduit bundles are marked. */
export const BRANCH_MARKER_ZOOM = 18;

const HEX = /^#[0-9a-fA-F]{6}$/;

/**
 * Colour of a conduit line: its sheath colour (or, for a single tube without
 * one, the sheath colour of the bundle it branches off), else the map colour
 * stored on the conduit, else a neutral grey.
 * @param props - Feature properties (`display_color`, `color`).
 * @returns A hex colour.
 */
export function lineColor(props: Record<string, unknown>): string {
	for (const value of [props.display_color, props.color]) {
		if (typeof value === 'string' && HEX.test(value)) return value;
	}
	return NEUTRAL_LINE_COLOR;
}

type Point2 = number[];

function unit(a: Point2, b: Point2): Point2 {
	const dx = b[0] - a[0];
	const dy = b[1] - a[1];
	const len = Math.hypot(dx, dy) || 1;
	return [dx / len, dy / len];
}

/**
 * Where two offset segments of one conduit meet at a node: the intersection of
 * segment `a→node` shifted by `offsetIn` and segment `node→b` shifted by
 * `offsetOut` (both to the left of the direction of travel). Both trenches
 * compute the same point, so the conduit runs on without a gap, also where
 * its place in the bundle changes.
 * @param a - Vertex before the node.
 * @param node - The shared node.
 * @param b - Vertex after the node.
 * @param offsetIn - Offset of the incoming segment in map units.
 * @param offsetOut - Offset of the outgoing segment in map units.
 * @returns The joint.
 */
export function joinPoint(
	a: Point2,
	node: Point2,
	b: Point2,
	offsetIn: number,
	offsetOut: number
): Point2 {
	const d1 = unit(a, node);
	const d2 = unit(node, b);
	const n1 = [-d1[1], d1[0]];
	const n2 = [-d2[1], d2[0]];
	const p1 = [node[0] + n1[0] * offsetIn, node[1] + n1[1] * offsetIn];
	const p2 = [node[0] + n2[0] * offsetOut, node[1] + n2[1] * offsetOut];
	const fallback = [(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2];
	const cross = d1[0] * d2[1] - d1[1] * d2[0];
	if (Math.abs(cross) < 0.05) return fallback;
	// p1 + t*d1 = p2 + s*d2
	const t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / cross;
	const joint = [p1[0] + d1[0] * t, p1[1] + d1[1] * t];
	const limit = 4 * Math.max(Math.abs(offsetIn), Math.abs(offsetOut), 1e-9);
	return Math.hypot(joint[0] - node[0], joint[1] - node[1]) > limit ? fallback : joint;
}

/**
 * Foot of the perpendicular from a node onto the offset line of another
 * conduit: where a house connection meets the bundle line it branches off.
 * @param node - End of the line that snaps.
 * @param snap - `[ax, ay, bx, by, u]`: nearest segment of the parent trench
 *   and the parent's lateral position in line spacings.
 * @param spacing - Line spacing in map units.
 * @returns The snap point.
 */
export function snapPoint(node: Point2, snap: number[], spacing: number): Point2 {
	const [ax, ay, bx, by, u] = snap;
	const d = unit([ax, ay], [bx, by]);
	const ox = ax - d[1] * u * spacing;
	const oy = ay + d[0] * u * spacing;
	const t = (node[0] - ox) * d[0] + (node[1] - oy) * d[1];
	return [ox + d[0] * t, oy + d[1] * t];
}

/**
 * The drawn geometry of one conduit line at a resolution: offset beside the
 * trench, joined to the same conduit in the neighbouring trenches and snapped
 * onto the bundle it branches off.
 * @param coords - Trench coordinates as delivered (already oriented).
 * @param props - Feature properties (`u`, `prev`, `next`, `snap_start`, `snap_end`).
 * @param resolution - Map units per pixel.
 * @param spacingPx - Distance between neighbouring lines in pixels.
 * @returns The line coordinates.
 */
export function conduitLineCoords(
	coords: number[][],
	props: Record<string, unknown>,
	resolution: number,
	spacingPx: number = LINE_SPACING_PX
): number[][] {
	const spacing = spacingPx * resolution;
	const u =
		typeof props.u === 'number'
			? props.u
			: Number(props.slot ?? 0) - (Number(props.slot_count ?? 1) - 1) / 2;
	const out = offsetLine(coords, u * spacing);
	if (coords.length < 2) return out;
	const n = coords.length - 1;
	const prev = props.prev as number[] | null | undefined;
	const next = props.next as number[] | null | undefined;
	const snapStart = props.snap_start as number[] | null | undefined;
	const snapEnd = props.snap_end as number[] | null | undefined;

	if (Array.isArray(prev) && prev.length === 3) {
		out[0] = joinPoint([prev[0], prev[1]], coords[0], coords[1], prev[2] * spacing, u * spacing);
	} else if (Array.isArray(snapStart) && snapStart.length === 5) {
		out[0] = snapPoint(coords[0], snapStart, spacing);
	}
	if (Array.isArray(next) && next.length === 3) {
		out[n] = joinPoint(
			coords[n - 1],
			coords[n],
			[next[0], next[1]],
			u * spacing,
			next[2] * spacing
		);
	} else if (Array.isArray(snapEnd) && snapEnd.length === 5) {
		out[n] = snapPoint(coords[n], snapEnd, spacing);
	}
	return out;
}

const branchStyle = new Style({
	image: new CircleStyle({
		radius: 7,
		fill: new Fill({ color: '#dc2626' }),
		stroke: new Stroke({ color: '#111', width: 1.5 }),
		declutterMode: 'none'
	}),
	text: new Text({
		text: '\u2715',
		font: 'bold 10px sans-serif',
		fill: new Fill({ color: '#111' }),
		declutterMode: 'none'
	}),
	zIndex: 30
});

/**
 * Style function for the multi-line layer.
 * @param feature - Trench/conduit line or branch point from the backend.
 * @param resolution - Current map resolution (map units per pixel).
 * @param selectedConduit - UUID of the conduit to highlight, if any.
 * @param settings - Line width and spacing.
 * @returns The line style (with casing, stripes and highlight).
 */
export function multiLineStyle(
	feature: FeatureLike,
	resolution: number,
	selectedConduit: string | null = null,
	settings: MultiLineSettings = DEFAULT_MULTI_LINE_SETTINGS
): Style[] {
	const props = feature.getProperties();
	if (props.kind === 'branch') {
		return resolution <= zoomResolution(BRANCH_MARKER_ZOOM) ? [branchStyle] : [];
	}
	const geometry = feature.getGeometry() as LineString | undefined;
	if (!geometry || geometry.getType() !== 'LineString') return [];

	// The backend delivers the trench already oriented; older payloads are not.
	const raw = geometry.getCoordinates();
	const coords = typeof props.u === 'number' ? raw : orientLine(raw);
	const line = new LineString(
		conduitLineCoords(coords, props, resolution, lineSpacingPx(settings))
	);
	const planned = typeof props.status === 'string' && props.status.toLowerCase() === 'geplant';
	const color = lineColor(props);
	const single = props.single === true;
	const width = single ? settings.singleWidth : settings.lineWidth;
	const selected = selectedConduit !== null && props.conduit_uuid === selectedConduit;
	const dash = lineDashFor(props, width, planned);

	const styles: Style[] = [];
	if (selected) {
		styles.push(
			new Style({
				geometry: line,
				stroke: new Stroke({ color: 'rgba(0, 229, 255, 0.75)', width: width + 8 }),
				zIndex: 1
			})
		);
	}
	styles.push(
		new Style({
			geometry: line,
			stroke: new Stroke({
				color: 'rgba(17, 17, 17, 0.55)',
				width: width + 2,
				lineDash: dash,
				lineCap: 'butt'
			}),
			zIndex: single ? 2 : 3
		}),
		new Style({
			geometry: line,
			stroke: new Stroke({
				color,
				width,
				lineDash: dash,
				lineCap: 'butt'
			}),
			zIndex: single ? 2 : 3
		})
	);
	const color2 = props.display_color2;
	if (typeof color2 === 'string' && HEX.test(color2)) {
		styles.push(
			new Style({
				geometry: line,
				stroke: new Stroke({ color: color2, width, lineDash: [8, 8], lineCap: 'butt' }),
				zIndex: single ? 2 : 3
			})
		);
	}

	return styles;
}

/**
 * Dash pattern of a conduit line. Bundles of 16/12 tubes (supply lines and
 * backbone, 7x16/12) are drawn in blocks like in the conduit plan legend,
 * planned conduits with short dashes, everything else solid.
 * @param props - Feature properties (`conduit_type`, `single`).
 * @param width - Line width in pixels.
 * @param planned - Whether the conduit is planned.
 * @returns The dash pattern, or `undefined` for a solid line.
 */
export function lineDashFor(
	props: Record<string, unknown>,
	width: number,
	planned: boolean
): number[] | undefined {
	const type = typeof props.conduit_type === 'string' ? props.conduit_type : '';
	if (props.single !== true && type.includes('16/12')) {
		return [width * 2, width * 1.2];
	}
	return planned ? [6, 4] : undefined;
}

/** Resolution of a zoom level in the web-mercator tile grid. */
function zoomResolution(zoom: number): number {
	return 156543.03392804097 / 2 ** zoom;
}

/**
 * The conduit line under a pixel, if any.
 * @param map - The OpenLayers map.
 * @param layer - Layer from {@link createMultiLineLayer}.
 * @param pixel - Clicked pixel.
 * @returns Trench and conduit of the line, or `null`.
 */
export function conduitLineAtPixel(
	map: OlMap,
	layer: VectorLayer,
	pixel: number[]
): { trenchUuid: string; conduitUuid: string } | null {
	if (!map.getLayers().getArray().includes(layer)) return null;
	let hit: { trenchUuid: string; conduitUuid: string } | null = null;
	map.forEachFeatureAtPixel(
		pixel,
		(feature) => {
			const props = feature.getProperties();
			if (props.kind === 'branch' || !props.conduit_uuid || !props.trench_uuid) return undefined;
			hit = { trenchUuid: String(props.trench_uuid), conduitUuid: String(props.conduit_uuid) };
			return true;
		},
		{ hitTolerance: 3, layerFilter: (candidate) => candidate === layer }
	);
	return hit;
}

/**
 * Highlights one conduit (all its lines) on the multi-line layer.
 * @param layer - Layer from {@link createMultiLineLayer}.
 * @param conduitUuid - Conduit to highlight, or `null` for none.
 */
export function setSelectedConduit(layer: VectorLayer, conduitUuid: string | null): void {
	if (layer.get('selectedConduit') === conduitUuid) return;
	layer.set('selectedConduit', conduitUuid);
	layer.changed();
}

/**
 * Builds the multi-line layer. It loads the conduits of the trenches in view
 * from `trench-conduit-lines/` and is hidden below {@link MULTI_LINE_MIN_ZOOM}.
 * @param getProjectId - Returns the project id, or `null` in the global view.
 * @returns The layer, with its source reachable via `getSource()`.
 */
export function createMultiLineLayer(getProjectId: () => string | null): VectorLayer {
	const format = new GeoJSON();
	const source = new VectorSource({
		strategy: bboxStrategy,
		loader: (extent, _resolution, projection, success, failure) => {
			const params = new URLSearchParams({ bbox: extent.join(',') });
			const projectId = getProjectId();
			if (projectId) params.set('project', projectId);
			const url = `${PUBLIC_API_URL}trench-conduit-lines/?${params}`;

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
				.catch((error) => {
					console.error('Error loading multi-line data:', error);
					source.removeLoadedExtent(extent);
					failure?.();
				});
		}
	});

	const layer: VectorLayer = new VectorLayer({
		source,
		style: (feature, resolution) =>
			multiLineStyle(
				feature,
				resolution,
				(layer.get('selectedConduit') as string | null) ?? null,
				(layer.get('settings') as MultiLineSettings | undefined) ?? DEFAULT_MULTI_LINE_SETTINGS
			),
		minZoom: MULTI_LINE_MIN_ZOOM,
		declutter: true,
		updateWhileInteracting: false,
		zIndex: 50,
		properties: {
			layerId: 'multi-line-layer',
			layerName: 'Mehrstrichdarstellung'
		}
	});
	return layer;
}

/**
 * Applies new line widths and spacing to the multi-line layer.
 * @param layer - Layer from {@link createMultiLineLayer}.
 * @param settings - The settings to draw with.
 */
export function setMultiLineSettings(layer: VectorLayer, settings: MultiLineSettings): void {
	layer.set('settings', settings);
	layer.changed();
}

/**
 * Adds or removes the multi-line layer on a map.
 * @param map - The OpenLayers map.
 * @param layer - Layer from {@link createMultiLineLayer}.
 * @param enabled - Whether the multi-line display is on.
 */
export function setMultiLineEnabled(map: OlMap, layer: VectorLayer, enabled: boolean): void {
	const present = map.getLayers().getArray().includes(layer);
	if (enabled && !present) map.addLayer(layer);
	if (!enabled && present) map.removeLayer(layer);
}
