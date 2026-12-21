import { m } from '$lib/paraglide/messages';

/** Feature kinds of the district heating network, as the backend names them. */
export const HEAT_KINDS = ['pipe', 'fitting', 'structure', 'substation'] as const;
export type HeatKind = (typeof HEAT_KINDS)[number];

/** Tool of the planning tab: select, or draw one kind. */
export type HeatMode = 'select' | HeatKind;

/** API collection path of each kind under `heat/`. */
export const HEAT_PATHS: Record<HeatKind, string> = {
	pipe: 'pipes',
	fitting: 'fittings',
	structure: 'structures',
	substation: 'substations'
};

export interface HeatOption {
	id: number | string;
	label: string;
	is_valve?: boolean;
	is_source?: boolean;
}

export interface HeatLookups {
	pipe_systems: HeatOption[];
	fitting_types: HeatOption[];
	structure_types: HeatOption[];
	levels: HeatOption[];
	media: HeatOption[];
	station_types: HeatOption[];
}

/** A heating network feature as the API returns it; fields depend on the kind. */
export interface HeatRecord {
	uuid: string;
	name: string | null;
	status: number | null;
	status_name: string | null;
	year: number | null;
	comment: string | null;
	project: number;
	flag: number;
	geometry: { type: string; coordinates: unknown };
	diameter_dn?: number | null;
	// pipe
	level?: string;
	medium?: string;
	pipe_system?: number | null;
	pipe_system_name?: string | null;
	insulation_series?: number | null;
	supply_temperature?: number | null;
	return_temperature?: number | null;
	pressure_stage?: number | null;
	length?: number;
	// fitting
	fitting_type?: number;
	fitting_type_name?: string;
	is_valve?: boolean;
	normally_open?: boolean;
	// structure
	structure_type?: number;
	structure_type_name?: string;
	is_source?: boolean;
	capacity_kw?: number | null;
	volume_m3?: number | null;
	// substation
	address?: string | null;
	address_label?: string | null;
	station_type?: string;
	connected_load_kw?: number | null;
	meter_number?: string | null;
}

export interface HeatListPage {
	results: HeatRecord[];
	count: number;
	page: number;
	pageSize: number;
}

export interface HeatShutoffFeature {
	uuid: string;
	name?: string | null;
	fitting_type?: string;
	diameter_dn?: number | null;
	address?: string | null;
	connected_load_kw?: number | null;
	geometry: { type: string; coordinates: unknown };
}

export interface HeatShutoffResult {
	pipe: string;
	valves: HeatShutoffFeature[];
	pipes: HeatShutoffFeature[];
	connections: HeatShutoffFeature[];
	totals: {
		valves: number;
		pipes: number;
		length: number;
		connections: number;
		addresses: number;
		residential_units: number;
		connected_load_kw: number;
	};
}

export interface HeatLoadResult {
	pipes: Record<string, { load_kw: number; substations: number }>;
	sources: {
		uuid: string;
		name: string | null;
		capacity_kw: number | null;
		load_kw: number;
		geometry: { type: string; coordinates: unknown };
	}[];
	totals: {
		substations: number;
		attached: number;
		connected_load_kw: number;
		capacity_kw: number;
	};
}

/**
 * Translated label of a network level.
 * @param id - `main`, `distribution` or `service`.
 * @returns The label in the current language.
 */
export function levelLabel(id: string | null | undefined): string {
	switch (id) {
		case 'main':
			return m.heat_level_main();
		case 'distribution':
			return m.heat_level_distribution();
		case 'service':
			return m.heat_level_service();
		default:
			return id ?? '';
	}
}

/**
 * Translated label of the conductor (supply / return / pair).
 * @param id - `pair`, `supply` or `return`.
 * @returns The label in the current language.
 */
export function mediumLabel(id: string | null | undefined): string {
	switch (id) {
		case 'pair':
			return m.heat_medium_pair();
		case 'supply':
			return m.heat_medium_supply();
		case 'return':
			return m.heat_medium_return();
		default:
			return id ?? '';
	}
}

/**
 * Translated label of a substation type.
 * @param id - `indirect` or `direct`.
 * @returns The label in the current language.
 */
export function stationTypeLabel(id: string | null | undefined): string {
	switch (id) {
		case 'indirect':
			return m.heat_station_indirect();
		case 'direct':
			return m.heat_station_direct();
		default:
			return id ?? '';
	}
}

/**
 * Power in kW, switching to MW from 1000 kW.
 * @param kw - Power in kW.
 * @returns E.g. "850 kW" or "2,4 MW".
 */
export function formatPower(kw: number | null | undefined): string {
	if (kw === null || kw === undefined) return '';
	if (Math.abs(kw) >= 1000) {
		return `${(kw / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} MW`;
	}
	return `${Math.round(kw).toLocaleString('de-DE')} kW`;
}

/**
 * Display name of a heating feature: its name, else type and diameter.
 * @param kind - Feature kind.
 * @param record - The feature.
 * @returns A short label.
 */
export function heatLabel(kind: HeatKind, record: Partial<HeatRecord>): string {
	if (record.name) return record.name;
	const dn = record.diameter_dn ? ` DN ${record.diameter_dn}` : '';
	switch (kind) {
		case 'pipe':
			return `${levelLabel(record.level)}${dn}`.trim();
		case 'fitting':
			return `${record.fitting_type_name ?? ''}${dn}`.trim();
		case 'structure':
			return record.structure_type_name ?? '';
		case 'substation':
			return record.address_label ?? record.meter_number ?? m.heat_kind_substation();
	}
}
