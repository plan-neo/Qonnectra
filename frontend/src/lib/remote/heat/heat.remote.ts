import type {
	HeatListPage,
	HeatLoadResult,
	HeatLookups,
	HeatRecord,
	HeatShutoffResult
} from './heat-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

import { HEAT_KINDS, HEAT_PATHS } from './heat-data';

const KindSchema = v.picklist(HEAT_KINDS);
const UuidSchema = v.pipe(v.string(), v.uuid());

/** Editable attributes; unknown keys are dropped by the backend serializer. */
const FieldsSchema = v.record(
	v.string(),
	v.union([v.string(), v.number(), v.boolean(), v.null(), v.record(v.string(), v.unknown())])
);

/**
 * Choice lists for the heating forms (pipe systems, fitting and structure types, levels).
 * @returns The lookups.
 */
export const getHeatLookups = query(async (): Promise<HeatLookups> => {
	const response = await fetch(`${API_URL}heat/lookups/`, { headers: djangoHeaders() });
	if (!response.ok) await failFromResponse(response, 'Failed to fetch heating lookups');
	return (await response.json()) as HeatLookups;
});

/**
 * One heating feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @returns The feature.
 */
export const getHeatFeature = query(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<HeatRecord> => {
		const response = await fetch(`${API_URL}heat/${HEAT_PATHS[kind]}/${uuid}/`, {
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to fetch heating feature');
		return (await response.json()) as HeatRecord;
	}
);

/**
 * One page of heating features of a kind in a project.
 * @param input.kind - Feature kind.
 * @param input.projectId - Project id.
 * @param input.search - Free-text search.
 * @param input.page - 1-based page.
 * @param input.pageSize - Rows per page (max 100).
 * @returns The rows and the total count.
 */
export const getHeatList = query(
	v.object({
		kind: KindSchema,
		projectId: v.string(),
		search: v.optional(v.string(), ''),
		page: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 1),
		pageSize: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 50)
	}),
	async ({ kind, projectId, search, page, pageSize }): Promise<HeatListPage> => {
		const url = new URL(`${API_URL}heat/${HEAT_PATHS[kind]}/`);
		url.searchParams.set('project', projectId);
		if (search) url.searchParams.set('search', search);
		url.searchParams.set('page', String(page));
		url.searchParams.set('page_size', String(Math.min(pageSize, 100)));
		const response = await fetch(url, { headers: djangoHeaders() });
		if (!response.ok) await failFromResponse(response, 'Failed to fetch heating features');
		const data = (await response.json()) as { results: HeatRecord[]; count: number };
		return { results: data.results, count: data.count, page, pageSize };
	}
);

/**
 * Create a heating feature (geometry as EPSG:3857 GeoJSON).
 * @param input.kind - Feature kind.
 * @param input.fields - Attributes including `project` and `geometry`.
 * @returns The created feature.
 */
export const createHeatFeature = command(
	v.object({ kind: KindSchema, fields: FieldsSchema }),
	async ({ kind, fields }): Promise<HeatRecord> => {
		const response = await fetch(`${API_URL}heat/${HEAT_PATHS[kind]}/`, {
			method: 'POST',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to create heating feature');
		return (await response.json()) as HeatRecord;
	}
);

/**
 * Change attributes and/or the geometry of a heating feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @param input.fields - Changed attributes.
 * @returns The updated feature.
 */
export const updateHeatFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema, fields: FieldsSchema }),
	async ({ kind, uuid, fields }): Promise<HeatRecord> => {
		const response = await fetch(`${API_URL}heat/${HEAT_PATHS[kind]}/${uuid}/`, {
			method: 'PATCH',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to update heating feature');
		const updated = (await response.json()) as HeatRecord;
		getHeatFeature({ kind, uuid }).set(updated);
		return updated;
	}
);

/**
 * Delete a heating feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 */
export const deleteHeatFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<void> => {
		const response = await fetch(`${API_URL}heat/${HEAT_PATHS[kind]}/${uuid}/`, {
			method: 'DELETE',
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to delete heating feature');
	}
);

/**
 * Shut-off simulation for a damaged pipe.
 * @param uuid - UUID of the damaged pipe.
 * @returns Valves to close and affected pipes and connections.
 */
export const runHeatShutoff = command(UuidSchema, async (uuid): Promise<HeatShutoffResult> => {
	const response = await fetch(`${API_URL}heat/shutoff/?pipe=${uuid}`, {
		headers: djangoHeaders()
	});
	if (!response.ok) await failFromResponse(response, 'Shut-off simulation failed');
	return (await response.json()) as HeatShutoffResult;
});

/**
 * Load balance of a project: connected load carried by every pipe.
 * @param projectId - Project id.
 * @returns Load per pipe, per source and the totals.
 */
export const getHeatLoad = command(v.string(), async (projectId): Promise<HeatLoadResult> => {
	const response = await fetch(`${API_URL}heat/load/?project=${encodeURIComponent(projectId)}`, {
		headers: djangoHeaders()
	});
	if (!response.ok) await failFromResponse(response, 'Load balance failed');
	return (await response.json()) as HeatLoadResult;
});
