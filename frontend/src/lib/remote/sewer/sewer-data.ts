import { m } from '$lib/paraglide/messages';

/** Feature kinds of the sewer network, as the backend names them. */
export const SEWER_KINDS = ['pipe', 'manhole', 'connection', 'structure', 'damage'] as const;
export type SewerKind = (typeof SEWER_KINDS)[number];

/** Tool of the planning tab: select, or draw one kind. */
export type SewerMode = 'select' | SewerKind;

/** API collection path of each kind under `sewer/`. */
export const SEWER_PATHS: Record<SewerKind, string> = {
	pipe: 'pipes',
	manhole: 'manholes',
	connection: 'connections',
	structure: 'structures',
	damage: 'damages'
};

/** Kinds drawn as lines; the others are points. */
export const SEWER_LINE_KINDS: readonly SewerKind[] = ['pipe', 'connection'];

export interface SewerOption {
	id: number | string;
	label: string;
	is_outlet?: boolean;
}

export interface SewerLookups {
	materials: SewerOption[];
	structure_types: SewerOption[];
	systems: SewerOption[];
	pipe_types: SewerOption[];
	damage_codes: SewerOption[];
}

/** A sewer feature as the API returns it; fields depend on the kind. */
export interface SewerRecord {
	uuid: string;
	name: string | null;
	status: number | null;
	status_name: string | null;
	year: number | null;
	comment: string | null;
	project: number;
	flag: number;
	geometry: { type: string; coordinates: unknown };
	system?: string;
	material?: number | null;
	material_name?: string | null;
	diameter_dn?: number | null;
	length?: number;
	// pipe
	pipe_type?: string;
	invert_start?: number | null;
	invert_end?: number | null;
	slope?: number | null;
	condition_class?: number | null;
	inspection_date?: string | null;
	manhole_upstream?: string | null;
	manhole_upstream_name?: string | null;
	manhole_downstream?: string | null;
	manhole_downstream_name?: string | null;
	// manhole
	cover_level?: number | null;
	invert_level?: number | null;
	depth?: number | null;
	// connection
	address?: string | null;
	address_label?: string | null;
	inspection_chamber?: boolean;
	// structure
	structure_type?: number;
	structure_type_name?: string;
	is_outlet?: boolean;
	volume_m3?: number | null;
	// damage
	pipe?: string | null;
	pipe_name?: string | null;
	code?: string;
	position?: number | null;
}

export interface SewerListPage {
	results: SewerRecord[];
	count: number;
	page: number;
	pageSize: number;
}

export interface FlowFeature {
	uuid: string;
	name?: string | null;
	address?: string | null;
	structure_type?: string;
	is_outlet?: boolean;
	geometry: { type: string; coordinates: unknown };
}

export interface FlowResult {
	direction: 'down' | 'up';
	pipes: FlowFeature[];
	manholes: FlowFeature[];
	structures: FlowFeature[];
	connections: FlowFeature[];
	totals: {
		pipes: number;
		length: number;
		manholes: number;
		structures: number;
		connections: number;
		addresses: number;
		residential_units: number;
	};
}

/**
 * Translated label of a sewer system.
 * @param id - `foul`, `storm` or `combined`.
 * @returns The label in the current language.
 */
export function systemLabel(id: string | null | undefined): string {
	switch (id) {
		case 'foul':
			return m.sewer_system_foul();
		case 'storm':
			return m.sewer_system_storm();
		case 'combined':
			return m.sewer_system_combined();
		default:
			return id ?? '';
	}
}

/**
 * Translated label of a sewer type.
 * @param id - `gravity` or `pressure`.
 * @returns The label in the current language.
 */
export function pipeTypeLabel(id: string | null | undefined): string {
	switch (id) {
		case 'gravity':
			return m.sewer_pipe_type_gravity();
		case 'pressure':
			return m.sewer_pipe_type_pressure();
		default:
			return id ?? '';
	}
}

/** Damage main codes (DIN EN 13508-2) with their translated names. */
const DAMAGE_LABELS: Record<string, () => string> = {
	BAA: () => m.sewer_damage_BAA(),
	BAB: () => m.sewer_damage_BAB(),
	BAC: () => m.sewer_damage_BAC(),
	BAF: () => m.sewer_damage_BAF(),
	BAH: () => m.sewer_damage_BAH(),
	BAJ: () => m.sewer_damage_BAJ(),
	BBA: () => m.sewer_damage_BBA(),
	BBC: () => m.sewer_damage_BBC(),
	BBE: () => m.sewer_damage_BBE(),
	BBF: () => m.sewer_damage_BBF()
};

/**
 * Code and translated name of a damage, e.g. "BAB – Riss".
 * @param code - Main code.
 * @returns The label.
 */
export function damageLabel(code: string | null | undefined): string {
	if (!code) return '';
	const name = DAMAGE_LABELS[code]?.();
	return name ? `${code} – ${name}` : code;
}

/**
 * Translated description of a condition class (DWA-M 149-3).
 * @param value - 0 (immediate action) … 5 (no defects).
 * @returns E.g. "ZK 2 – mittelfristig".
 */
export function conditionLabel(value: number | null | undefined): string {
	if (value === null || value === undefined) return '';
	const texts = [
		m.sewer_condition_0(),
		m.sewer_condition_1(),
		m.sewer_condition_2(),
		m.sewer_condition_3(),
		m.sewer_condition_4(),
		m.sewer_condition_5()
	];
	return `ZK ${value} – ${texts[value] ?? ''}`.trim();
}

/**
 * Display name of a sewer feature: its name, else type and diameter.
 * @param kind - Feature kind.
 * @param record - The feature.
 * @returns A short label.
 */
export function sewerLabel(kind: SewerKind, record: Partial<SewerRecord>): string {
	if (record.name) return record.name;
	const dn = record.diameter_dn ? ` DN ${record.diameter_dn}` : '';
	switch (kind) {
		case 'pipe':
			return `${systemLabel(record.system)}${dn}`.trim();
		case 'manhole':
			return m.sewer_kind_manhole();
		case 'connection':
			return record.address_label ?? m.sewer_kind_connection();
		case 'structure':
			return record.structure_type_name ?? '';
		case 'damage':
			return damageLabel(record.code);
	}
}
