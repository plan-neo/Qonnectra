import { query } from '$app/server';
import { API_URL } from '$env/static/private';

import { fetchOptions } from '$lib/remote/shared/attribute-options';
import { failFromResponse } from '$lib/remote/shared/backend-error';
import { djangoHeaders } from '$lib/remote/shared/remote-auth';

/**
 * Conduit type options for the conduit forms.
 * @returns The conduit type combobox options.
 * @throws When the backend request fails.
 */
export const getConduitTypeOptions = query(async () =>
	fetchOptions('attributes_conduit_type/', 'conduit_type', djangoHeaders())
);

/**
 * Construction status options for the conduit forms.
 * @returns The status combobox options.
 * @throws When the backend request fails.
 */
export const getStatusOptions = query(async () =>
	fetchOptions('attributes_status/', 'status', djangoHeaders())
);

/**
 * Network level options for the conduit forms.
 * @returns The network level combobox options.
 * @throws When the backend request fails.
 */
export const getNetworkLevelOptions = query(async () =>
	fetchOptions('attributes_network_level/', 'network_level', djangoHeaders())
);

/**
 * Company options, used for owner, constructor and manufacturer.
 * @returns The company combobox options.
 * @throws When the backend request fails.
 */
export const getCompanyOptions = query(async () =>
	fetchOptions('attributes_company/', 'company', djangoHeaders())
);

/**
 * Flag options for the conduit forms.
 * @returns The flag combobox options.
 * @throws When the backend request fails.
 */
export const getFlagOptions = query(async () => fetchOptions('flags/', 'flag', djangoHeaders()));

/** A sheath colour (Mantelfarbe) option with its swatch colours. */
export interface SheathColorOption {
	id: number;
	name: string;
	hex: string;
	hex2: string | null;
}

/**
 * Sheath colour options (the active microduct colours) for the conduit forms.
 * @returns The colours in display order.
 * @throws When the backend request fails.
 */
export const getSheathColorOptions = query(async (): Promise<SheathColorOption[]> => {
	const response = await fetch(`${API_URL}attributes_microduct_color/`, {
		headers: djangoHeaders()
	});
	if (!response.ok) await failFromResponse(response, 'Failed to fetch sheath colours');
	const data = await response.json();
	const rows = (Array.isArray(data) ? data : (data.results ?? [])) as Record<string, unknown>[];
	return rows
		.filter((row) => row.is_active !== false)
		.map((row) => ({
			id: Number(row.id),
			name: String(row.name_de ?? ''),
			hex: String(row.hex_code ?? '#000000'),
			hex2: typeof row.hex_code_secondary === 'string' ? row.hex_code_secondary : null
		}));
});
