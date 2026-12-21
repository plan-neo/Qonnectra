import type {
	CollisionResult,
	CoLocationResult,
	DistanceRule
} from '$lib/coordination/coordination-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

const BASE = `${API_URL}coordination/`;
const UtilitySchema = v.picklist(['fiber', 'water', 'sewer', 'heat']);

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
