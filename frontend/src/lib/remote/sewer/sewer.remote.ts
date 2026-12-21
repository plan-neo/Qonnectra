import type { FlowResult, SewerListPage, SewerLookups, SewerRecord } from './sewer-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

import { SEWER_KINDS, SEWER_PATHS } from './sewer-data';

const KindSchema = v.picklist(SEWER_KINDS);
const UuidSchema = v.pipe(v.string(), v.uuid());

/** Editable attributes; unknown keys are dropped by the backend serializer. */
const FieldsSchema = v.record(
	v.string(),
	v.union([v.string(), v.number(), v.boolean(), v.null(), v.record(v.string(), v.unknown())])
);

/**
 * Choice lists for the sewer forms (materials, structure types, systems, sewer types, damage codes).
 * @returns The lookups.
 */
export const getSewerLookups = query(async (): Promise<SewerLookups> => {
	const response = await fetch(`${API_URL}sewer/lookups/`, { headers: djangoHeaders() });
	if (!response.ok) await failFromResponse(response, 'Failed to fetch sewer lookups');
	return (await response.json()) as SewerLookups;
});

/**
 * One sewer feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @returns The feature.
 */
export const getSewerFeature = query(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<SewerRecord> => {
		const response = await fetch(`${API_URL}sewer/${SEWER_PATHS[kind]}/${uuid}/`, {
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to fetch sewer feature');
		return (await response.json()) as SewerRecord;
	}
);

/**
 * One page of sewer features of a kind in a project.
 * @param input.kind - Feature kind.
 * @param input.projectId - Project id.
 * @param input.search - Free-text search.
 * @param input.page - 1-based page.
 * @param input.pageSize - Rows per page (max 100).
 * @returns The rows and the total count.
 */
export const getSewerList = query(
	v.object({
		kind: KindSchema,
		projectId: v.string(),
		search: v.optional(v.string(), ''),
		page: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 1),
		pageSize: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1)), 50)
	}),
	async ({ kind, projectId, search, page, pageSize }): Promise<SewerListPage> => {
		const url = new URL(`${API_URL}sewer/${SEWER_PATHS[kind]}/`);
		url.searchParams.set('project', projectId);
		if (search) url.searchParams.set('search', search);
		url.searchParams.set('page', String(page));
		url.searchParams.set('page_size', String(Math.min(pageSize, 100)));
		const response = await fetch(url, { headers: djangoHeaders() });
		if (!response.ok) await failFromResponse(response, 'Failed to fetch sewer features');
		const data = (await response.json()) as { results: SewerRecord[]; count: number };
		return { results: data.results, count: data.count, page, pageSize };
	}
);

/**
 * Create a sewer feature (geometry as EPSG:3857 GeoJSON).
 * @param input.kind - Feature kind.
 * @param input.fields - Attributes including `project` and `geometry`.
 * @returns The created feature.
 */
export const createSewerFeature = command(
	v.object({ kind: KindSchema, fields: FieldsSchema }),
	async ({ kind, fields }): Promise<SewerRecord> => {
		const response = await fetch(`${API_URL}sewer/${SEWER_PATHS[kind]}/`, {
			method: 'POST',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to create sewer feature');
		return (await response.json()) as SewerRecord;
	}
);

/**
 * Change attributes and/or the geometry of a sewer feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 * @param input.fields - Changed attributes.
 * @returns The updated feature.
 */
export const updateSewerFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema, fields: FieldsSchema }),
	async ({ kind, uuid, fields }): Promise<SewerRecord> => {
		const response = await fetch(`${API_URL}sewer/${SEWER_PATHS[kind]}/${uuid}/`, {
			method: 'PATCH',
			headers: djangoHeaders(true),
			body: JSON.stringify(fields)
		});
		if (!response.ok) await failFromResponse(response, 'Failed to update sewer feature');
		const updated = (await response.json()) as SewerRecord;
		getSewerFeature({ kind, uuid }).set(updated);
		return updated;
	}
);

/**
 * Delete a sewer feature.
 * @param input.kind - Feature kind.
 * @param input.uuid - Feature UUID.
 */
export const deleteSewerFeature = command(
	v.object({ kind: KindSchema, uuid: UuidSchema }),
	async ({ kind, uuid }): Promise<void> => {
		const response = await fetch(`${API_URL}sewer/${SEWER_PATHS[kind]}/${uuid}/`, {
			method: 'DELETE',
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Failed to delete sewer feature');
	}
);

/**
 * Flow path analysis from a sewer or manhole.
 * @param input.kind - `pipe` or `manhole`.
 * @param input.uuid - UUID of the start feature.
 * @param input.direction - `down` (flow path) or `up` (catchment).
 * @returns Sewers, manholes, structures and connections on the path.
 */
export const runFlowTrace = command(
	v.object({
		kind: v.picklist(['pipe', 'manhole']),
		uuid: UuidSchema,
		direction: v.picklist(['down', 'up'])
	}),
	async ({ kind, uuid, direction }): Promise<FlowResult> => {
		const response = await fetch(`${API_URL}sewer/flow/?${kind}=${uuid}&direction=${direction}`, {
			headers: djangoHeaders()
		});
		if (!response.ok) await failFromResponse(response, 'Flow path analysis failed');
		return (await response.json()) as FlowResult;
	}
);
