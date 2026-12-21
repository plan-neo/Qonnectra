import { get } from 'svelte/store';
import { PUBLIC_API_URL } from '$env/static/public';

import { m } from '$lib/paraglide/messages';

import {
	heatStyles,
	nodeTypeStyles,
	sewerStyles,
	trenchColor,
	waterStyles
} from '$lib/stores/store';
import { ensureFreshSession } from '$lib/utils/sessionKeepAlive';

/** Networks the Netzauskunft can export, in display order. */
export const EXPORT_NETWORKS = ['fiber', 'water', 'sewer', 'heat'] as const;
export type ExportNetwork = (typeof EXPORT_NETWORKS)[number];

/**
 * Translated name of a network.
 * @param network - Network id.
 * @returns The label in the current language.
 */
export function networkLabel(network: ExportNetwork): string {
	switch (network) {
		case 'fiber':
			return m.utility_fiber();
		case 'water':
			return m.utility_water();
		case 'sewer':
			return m.utility_sewer();
		case 'heat':
			return m.utility_heat();
	}
}

/**
 * Reads a comma-separated network list (URL parameter), ignoring unknown ids.
 * @param value - E.g. `fiber,water`.
 * @returns The valid networks; all of them when nothing valid is given.
 */
export function parseNetworks(value: string | null | undefined): ExportNetwork[] {
	const chosen = (value ?? '')
		.split(',')
		.map((part) => part.trim())
		.filter((part): part is ExportNetwork => (EXPORT_NETWORKS as readonly string[]).includes(part));
	return chosen.length ? EXPORT_NETWORKS.filter((n) => chosen.includes(n)) : [...EXPORT_NETWORKS];
}

/** The user's map layouts, so the QGIS files look like Qonnectra's map. */
export function currentStyles(): Record<string, unknown> {
	return {
		fiber: { trenchColor: get(trenchColor), nodeTypeStyles: get(nodeTypeStyles) },
		water: get(waterStyles),
		sewer: get(sewerStyles),
		heat: get(heatStyles)
	};
}

/**
 * Builds the export request. It is sent as POST with a JSON body: polygon and
 * layouts can be long, and a long URL is refused by the server.
 * @param input.projectId - Project id.
 * @param input.networks - Networks to export.
 * @param input.polygon - GeoJSON polygon in EPSG:3857, or null for the whole network.
 * @returns URL and JSON body of the ZIP download.
 */
export function exportRequest({
	projectId,
	networks,
	polygon
}: {
	projectId: string;
	networks: readonly ExportNetwork[];
	polygon: Record<string, unknown> | null;
}): { url: string; body: Record<string, unknown> } {
	return {
		url: `${PUBLIC_API_URL}netinfo/export/`,
		body: {
			project: Number(projectId),
			networks: networks.join(','),
			polygon,
			styles: currentStyles()
		}
	};
}

/**
 * Requests the Netzauskunft and saves the ZIP in the browser's downloads.
 * @param input - Project, networks and optional polygon (see {@link exportRequest}).
 * @returns The file name of the download.
 */
export async function downloadNetworkExport(input: {
	projectId: string;
	networks: readonly ExportNetwork[];
	polygon: Record<string, unknown> | null;
}): Promise<string> {
	const { url, body } = exportRequest(input);
	const load = () =>
		fetch(url, {
			method: 'POST',
			credentials: 'include',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body)
		});
	let response = await load();
	if (response.status === 401) {
		await ensureFreshSession(true);
		response = await load();
	}
	if (!response.ok) {
		let detail = response.statusText;
		try {
			detail = ((await response.json()) as { error?: string }).error ?? detail;
		} catch {
			/* not JSON */
		}
		throw new Error(detail);
	}
	const blob = await response.blob();
	const disposition = response.headers.get('Content-Disposition') ?? '';
	const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? 'Netzauskunft.zip';
	const link = document.createElement('a');
	link.href = URL.createObjectURL(blob);
	link.download = filename;
	document.body.appendChild(link);
	link.click();
	link.remove();
	setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
	return filename;
}
