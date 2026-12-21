import type { AnalysisResult } from '$lib/analysis/analysis-data';
import { command, query } from '$app/server';
import { API_URL } from '$env/static/private';
import * as v from 'valibot';

import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

const UtilitySchema = v.picklist(['sewer', 'heat', 'water']);
const ParamsSchema = v.record(v.string(), v.union([v.string(), v.number(), v.boolean()]));

/**
 * Runs a network analysis.
 * @returns Features, legend, key figures and tables.
 */
export const runAnalysis = query(
	v.object({
		utility: UtilitySchema,
		name: v.pipe(v.string(), v.regex(/^[a-z_-]+$/)),
		projectId: v.string(),
		params: ParamsSchema
	}),
	async ({ utility, name, projectId, params }): Promise<AnalysisResult> => {
		const url = new URL(`${API_URL}analysis/${utility}/${name}/`);
		url.searchParams.set('project', projectId);
		for (const [key, value] of Object.entries(params)) url.searchParams.set(key, String(value));
		const response = await fetch(url, { headers: djangoHeaders() });
		if (!response.ok) await failFromResponse(response, 'Analysis failed');
		return (await response.json()) as AnalysisResult;
	}
);

/** The water network as EPANET .inp text. */
export const getEpanetExport = query(
	v.object({ projectId: v.string(), params: ParamsSchema }),
	async ({ projectId, params }): Promise<string> => {
		const url = new URL(`${API_URL}analysis/water/epanet/`);
		url.searchParams.set('project', projectId);
		for (const [key, value] of Object.entries(params)) url.searchParams.set(key, String(value));
		const response = await fetch(url, { headers: djangoHeaders() });
		if (!response.ok) await failFromResponse(response, 'EPANET export failed');
		return response.text();
	}
);

/** Imports CCTV findings (CSV text) into the sewers of a project. */
export const importInspection = command(
	v.object({ projectId: v.string(), content: v.pipe(v.string(), v.maxLength(5_000_000)) }),
	async ({ projectId, content }): Promise<{ created: number; pipes: number; errors: string[] }> => {
		const body = new FormData();
		body.set('project', projectId);
		body.set('file', new Blob([content], { type: 'text/csv' }), 'befunde.csv');
		const headers = { ...djangoHeaders() } as Record<string, string>;
		delete headers['Content-Type'];
		const response = await fetch(`${API_URL}analysis/sewer/inspection-import/`, {
			method: 'POST',
			headers,
			body
		});
		if (!response.ok) await failFromResponse(response, 'Import failed');
		return response.json();
	}
);

/** Marks a water fitting as operated today. */
export const markValveOperated = command(
	v.object({ projectId: v.string(), uuid: v.pipe(v.string(), v.uuid()) }),
	async ({ projectId, uuid }): Promise<void> => {
		const response = await fetch(`${API_URL}analysis/water/valves/operated/`, {
			method: 'POST',
			headers: djangoHeaders(true),
			body: JSON.stringify({ project: Number(projectId), uuid })
		});
		if (!response.ok) await failFromResponse(response, 'Saving failed');
	}
);
