import type {
	CollisionResult,
	CoLocationResult,
	ConstructionSite,
	DistanceRule,
	Incident,
	SiteOverview
} from '$lib/coordination/coordination-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

const BASE = `${API_URL}coordination/`;
const UtilitySchema = v.picklist(['fiber', 'water', 'sewer', 'heat']);
const UuidSchema = v.pipe(v.string(), v.uuid());
const GeometrySchema = v.record(v.string(), v.unknown());

async function getJson<T>(url: string | URL, message: string): Promise<T> {
	const response = await fetch(url, { headers: djangoHeaders() });
	if (!response.ok) await failFromResponse(response, message);
	return (await response.json()) as T;
}

async function sendJson<T>(
	url: string,
	method: string,
	body: unknown,
	message: string
): Promise<T> {
	const response = await fetch(url, {
		method,
		headers: djangoHeaders(true),
		body: body === undefined ? undefined : JSON.stringify(body)
	});
	if (!response.ok) await failFromResponse(response, message);
	return (response.status === 204 ? null : await response.json()) as T;
}

/**
 * Shared sections of a reference network with the other networks (Mitverlegung).
 * @returns Sections and summary.
 */
export const getCoLocation = query(
	v.object({
		projectId: v.string(),
		reference: UtilitySchema,
		partners: v.array(UtilitySchema),
		distance: v.number(),
		plannedOnly: v.boolean(),
		includeService: v.boolean()
	}),
	async (input): Promise<CoLocationResult> => {
		const url = new URL(`${BASE}co-location/`);
		url.searchParams.set('project', input.projectId);
		url.searchParams.set('reference', input.reference);
		url.searchParams.set('partners', input.partners.join(','));
		url.searchParams.set('distance', String(input.distance));
		if (input.plannedOnly) url.searchParams.set('planned_only', '1');
		if (input.includeService) url.searchParams.set('include_service', '1');
		return getJson(url, 'Failed to analyse joint construction');
	}
);

/**
 * Lines closer than the minimum distance of their utilities.
 * @returns Conflicts, summary and rules.
 */
export const getCollisions = query(
	v.object({ projectId: v.string(), minParallel: v.number(), includeService: v.boolean() }),
	async (input): Promise<CollisionResult> => {
		const url = new URL(`${BASE}collisions/`);
		url.searchParams.set('project', input.projectId);
		url.searchParams.set('min_parallel', String(input.minParallel));
		if (input.includeService) url.searchParams.set('include_service', '1');
		return getJson(url, 'Failed to check clearances');
	}
);

/** Changes the minimum distance of a rule. */
export const updateDistanceRule = command(
	v.object({ id: v.number(), minDistance: v.pipe(v.number(), v.minValue(0)) }),
	async ({ id, minDistance }): Promise<DistanceRule> =>
		sendJson(`${BASE}rules/${id}/`, 'PATCH', { min_distance: minDistance }, 'Failed to save rule')
);

/** Construction sites of a project. */
export const getSites = query(
	v.string(),
	async (projectId): Promise<ConstructionSite[]> =>
		getJson(`${BASE}sites/?project=${encodeURIComponent(projectId)}`, 'Failed to load sites')
);

/** Affected lines, open incidents and conflicting sites per site. */
export const getSiteOverview = query(
	v.string(),
	async (projectId): Promise<SiteOverview[]> =>
		getJson(
			`${BASE}sites/overview/?project=${encodeURIComponent(projectId)}`,
			'Failed to load site overview'
		)
);

const SiteSchema = v.object({
	uuid: v.optional(UuidSchema),
	project: v.number(),
	name: v.pipe(v.string(), v.nonEmpty()),
	description: v.optional(v.string(), ''),
	utilities: v.pipe(v.array(UtilitySchema), v.minLength(1)),
	status: v.picklist(['planned', 'active', 'done']),
	start_date: v.string(),
	end_date: v.string(),
	company: v.optional(v.string(), ''),
	geometry: GeometrySchema
});

/** Creates or updates a construction site. */
export const saveSite = command(
	SiteSchema,
	async ({ uuid, ...body }): Promise<ConstructionSite> =>
		uuid
			? sendJson(`${BASE}sites/${uuid}/`, 'PATCH', body, 'Failed to save site')
			: sendJson(`${BASE}sites/`, 'POST', body, 'Failed to save site')
);

/** Deletes a construction site. */
export const deleteSite = command(
	UuidSchema,
	async (uuid): Promise<null> =>
		sendJson(`${BASE}sites/${uuid}/`, 'DELETE', undefined, 'Failed to delete site')
);

/** Fault reports of a project. */
export const getIncidents = query(
	v.string(),
	async (projectId): Promise<Incident[]> =>
		getJson(
			`${BASE}incidents/?project=${encodeURIComponent(projectId)}`,
			'Failed to load incidents'
		)
);

/** Categories per utility. */
export const getIncidentCategories = query(
	async (): Promise<Record<string, string[]>> =>
		getJson(`${BASE}incidents/categories/`, 'Failed to load categories')
);

const IncidentSchema = v.object({
	uuid: v.optional(UuidSchema),
	project: v.number(),
	utility: UtilitySchema,
	category: v.pipe(v.string(), v.nonEmpty()),
	priority: v.picklist(['low', 'medium', 'high', 'critical']),
	title: v.pipe(v.string(), v.nonEmpty()),
	description: v.optional(v.string(), ''),
	address: v.optional(v.string(), ''),
	geometry: GeometrySchema
});

/** Creates or updates a fault report. */
export const saveIncident = command(
	IncidentSchema,
	async ({ uuid, ...body }): Promise<Incident> =>
		uuid
			? sendJson(`${BASE}incidents/${uuid}/`, 'PATCH', body, 'Failed to save incident')
			: sendJson(`${BASE}incidents/`, 'POST', body, 'Failed to save incident')
);

/** Adds a comment and/or status change to a fault report. */
export const addIncidentEvent = command(
	v.object({
		uuid: UuidSchema,
		text: v.optional(v.string(), ''),
		status: v.optional(v.picklist(['new', 'in_progress', 'resolved', 'closed']))
	}),
	async ({ uuid, text, status }): Promise<Incident> =>
		sendJson(
			`${BASE}incidents/${uuid}/events/`,
			'POST',
			{ text, status: status ?? '' },
			'Failed to save entry'
		)
);
