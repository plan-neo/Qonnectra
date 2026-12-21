import { m } from '$lib/paraglide/messages';

/** Feature kinds of the water network, as the backend names them. */
export const WATER_KINDS = ['pipe', 'fitting', 'structure', 'connection'] as const;
export type WaterKind = (typeof WATER_KINDS)[number];

/** Tool of the planning tab: select, or draw one kind. */
export type WaterMode = 'select' | WaterKind;

/** API collection path of each kind under `water/`. */
export const WATER_PATHS: Record<WaterKind, string> = {
	pipe: 'pipes',
	fitting: 'fittings',
	structure: 'structures',
	connection: 'connections'
};

export interface WaterOption {
	id: number | string;
	label: string;
	is_valve?: boolean;
}

export interface WaterLookups {
	materials: WaterOption[];
	fitting_types: WaterOption[];
	structure_types: WaterOption[];
	functions: WaterOption[];
}

/** A water feature as the API returns it; fields depend on the kind. */
export interface WaterRecord {
	uuid: string;
	name: string | null;
	status: number | null;
	status_name: string | null;
	year: number | null;
	comment: string | null;
	project: number;
	flag: number;
	geometry: { type: string; coordinates: unknown };
	// pipe
	function?: string;
	function_label?: string;
	material?: number | null;
	material_name?: string | null;
	diameter_dn?: number | null;
	pressure_zone?: string | null;
	length?: number;
	// fitting
	fitting_type?: number;
	fitting_type_name?: string;
	is_valve?: boolean;
	normally_open?: boolean;
	// structure
	structure_type?: number;
	structure_type_name?: string;
	// connection
	address?: string | null;
	address_label?: string | null;
	meter_number?: string | null;
	meter_location?: string | null;
}

export interface WaterListPage {
	results: WaterRecord[];
	count: number;
	page: number;
	pageSize: number;
}

export interface ShutoffFeature {
	uuid: string;
	name?: string | null;
	fitting_type?: string;
	diameter_dn?: number | null;
	address?: string | null;
	geometry: { type: string; coordinates: unknown };
}

export interface ShutoffResult {
	pipe: string;
	valves: ShutoffFeature[];
	pipes: ShutoffFeature[];
	connections: ShutoffFeature[];
	totals: {
		valves: number;
		pipes: number;
		length: number;
		connections: number;
		addresses: number;
		residential_units: number;
	};
}

/**
 * Translated label of a pipe function.
 * @param id - Function id (`transport`, `distribution`, `service`).
 * @returns The label in the current language.
 */
export function pipeFunctionLabel(id: string | null | undefined): string {
	switch (id) {
		case 'transport':
			return m.water_function_transport();
		case 'distribution':
			return m.water_function_distribution();
		case 'service':
			return m.water_function_service();
		default:
			return id ?? '';
	}
}

/**
 * Display name of a water feature: its name, else type and diameter.
 * @param kind - Feature kind.
 * @param record - The feature.
 * @returns A short label.
 */
export function waterLabel(kind: WaterKind, record: Partial<WaterRecord>): string {
	if (record.name) return record.name;
	const dn = record.diameter_dn ? ` DN ${record.diameter_dn}` : '';
	switch (kind) {
		case 'pipe':
			return `${pipeFunctionLabel(record.function)}${dn}`.trim();
		case 'fitting':
			return `${record.fitting_type_name ?? ''}${dn}`.trim();
		case 'structure':
			return record.structure_type_name ?? '';
		case 'connection':
			return record.address_label ?? record.meter_number ?? '';
	}
}
