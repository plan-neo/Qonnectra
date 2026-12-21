import type { ShutoffResult, WaterListPage, WaterLookups, WaterRecord } from './water-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

import { WATER_KINDS, WATER_PATHS } from './water-data';

const KindSchema = v.picklist(WATER_KINDS);
const UuidSchema = v.pipe(v.string(), v.uuid());

/** Editable attributes; unknown keys are dropped by the backend serializer. */
const FieldsSchema = v.record(
	v.string(),
	v.union([v.string(), v.number(), v.boolean(), v.null(), v.record(v.string(), v.unknown())])
);

/**
 * Choice lists for the water forms (materials, fitting and structure types, functions).
 * @returns The lookups.
 */
export const getWaterLookups = query(async (): Promise<WaterLookups> => {
	const response = await fetch(`${API_URL}water/lookups/`, { headers: djangoHeaders() });
	if (!response.ok) await failFromResponse(response, 'Failed to fetch water lookups');
	return (await response.json()) as WaterLookups;
});

/**
 * One water feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @returns The feature.
 */
export const getWaterFeature = query(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<WaterRecord> => {
		const response = await fetch(`${API_URL}water/${WATER_PATHS[kind]}/${uuid}/`, {
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to fetch water feature');
		return (await response.json()) as WaterRecord;
	}
);

/**
 * One page of water features of a kind in a project.
 * @param input.kind - Feature kind.
 * @param input.projectId - Project id.
 * @param input.search - Free-text search.
 * @param input.page - 1-based page.
 * @param input.pageSize - Rows per page (max 100).
 * @returns The rows and the total count.
 */
export const getWaterList = query(
	v.object({
		kind: KindSchema,
		projectId: v.string(),
		search: v.optional(v.string(), ''),
		page: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 1),
		pageSize: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 50)
	}),
	async ({ kind, projectId, search, page, pageSize }): Promise<WaterListPage> => {
		const url = new URL(`${API_URL}water/${WATER_PATHS[kind]}/`);
		url.searchParams.set('project', projectId);
		if (search) url.searchParams.set('search', search);
		url.searchParams.set('page', String(page));
		url.searchParams.set('page_size', String(Math.min(pageSize, 100)));
		const response = await fetch(url, { headers: djangoHeaders() });
		if (!response.ok) await failFromResponse(response, 'Failed to fetch water features');
		const data = (await response.json()) as { results: WaterRecord[]; count: number };
		return { results: data.results, count: data.count, page, pageSize };
	}
);

/**
 * Create a water feature (geometry as EPSG:3857 GeoJSON).
 * @param input.kind - Feature kind.
 * @param input.fields - Attributes including `project` and `geometry`.
 * @returns The created feature.
 */
export const createWaterFeature = command(
	v.object({ kind: KindSchema, fields: FieldsSchema }),
	async ({ kind, fields }): Promise<WaterRecord> => {
		const response = await fetch(`${API_URL}water/${WATER_PATHS[kind]}/`, {
			method: 'POST',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to create water feature');
		return (await response.json()) as WaterRecord;
	}
);

/**
 * Change attributes and/or the geometry of a water feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @param input.fields - Changed attributes.
 * @returns The updated feature.
 */
export const updateWaterFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema, fields: FieldsSchema }),
	async ({ kind, uuid, fields }): Promise<WaterRecord> => {
		const response = await fetch(`${API_URL}water/${WATER_PATHS[kind]}/${uuid}/`, {
			method: 'PATCH',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to update water feature');
		const updated = (await response.json()) as WaterRecord;
		getWaterFeature({ kind, uuid }).set(updated);
		return updated;
	}
);

/**
 * Delete a water feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 */
export const deleteWaterFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<void> => {
		const response = await fetch(`${API_URL}water/${WATER_PATHS[kind]}/${uuid}/`, {
			method: 'DELETE',
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to delete water feature');
	}
);

/**
 * Shut-off simulation for a damaged pipe.
 * @param uuid - UUID of the damaged pipe.
 * @returns Valves to close and affected pipes and connections.
 */
export const runShutoff = command(UuidSchema, async (uuid): Promise<ShutoffResult> => {
	const response = await fetch(`${API_URL}water/shutoff/?pipe=${uuid}`, {
		headers: djangoHeaders()
	});
	if (!response.ok) await failFromResponse(response, 'Shut-off simulation failed');
	return (await response.json()) as ShutoffResult;
});
