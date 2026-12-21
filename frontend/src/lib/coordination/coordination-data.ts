import type { Utility } from '$lib/config/utility';

import { m } from '$lib/paraglide/messages';

/** The utilities in the order used by the coordination pages. */
export const COORD_UTILITIES: readonly Utility[] = ['fiber', 'water', 'sewer', 'heat'];

/** Signal colour per utility (close to the usual colours of utility plans). */
export const UTILITY_COLORS: Record<Utility, string> = {
	fiber: '#ea580c',
	water: '#2563eb',
	sewer: '#92400e',
	heat: '#dc2626'
};

/**
 * Display name of a utility.
 * @param utility - The utility.
 * @returns Its translated name.
 */
export function utilityLabel(utility: string): string {
	switch (utility) {
		case 'fiber':
			return m.utility_fiber();
		case 'water':
			return m.utility_water();
		case 'sewer':
			return m.utility_sewer();
		case 'heat':
			return m.utility_heat();
		default:
			return utility;
	}
}

/** A GeoJSON feature as returned by the coordination API (EPSG:3857). */
export interface CoordFeature<P = Record<string, unknown>> {
	type: 'Feature';
	geometry: Record<string, unknown> | null;
	properties: P;
}

export interface CoLocationProps {
	uuid: string;
	label: string | null;
	planned: boolean;
	partner: Utility;
	length: number;
}

export interface CoLocationResult {
	features: CoordFeature<CoLocationProps>[];
	summary: {
		reference: Utility;
		reference_length: number;
		partners: Partial<Record<Utility, { length: number; lines: number }>>;
		any: number;
	};
	truncated?: boolean;
}

export interface DistanceRule {
	id: number;
	utility_a: Utility;
	utility_b: Utility;
	min_distance: number;
	note: string;
}

export interface CollisionProps {
	kind: 'parallel' | 'crossing';
	utility_a: Utility;
	utility_b: Utility;
	uuid_a: string;
	uuid_b: string;
	label_a: string | null;
	label_b: string | null;
	distance: number;
	min_distance: number;
	length: number;
}

export interface CollisionResult {
	features: CoordFeature<CollisionProps>[];
	summary: {
		utility_a: Utility;
		utility_b: Utility;
		min_distance: number;
		parallel: number;
		crossing: number;
		length: number;
	}[];
	rules: DistanceRule[];
}

export type SiteStatus = 'planned' | 'active' | 'done';

export interface ConstructionSite {
	uuid: string;
	project: number;
	name: string;
	description: string;
	utilities: Utility[];
	status: SiteStatus;
	start_date: string;
	end_date: string;
	company: string;
	geometry: Record<string, unknown>;
}

export interface SiteOverview {
	uuid: string;
	/** Metres of asbestos cement water pipes inside the site. */
	asbestos_length?: number;
	lengths: Record<Utility, number>;
	open_incidents: number;
	conflicts: {
		uuid: string;
		name: string;
		utilities: Utility[];
		start_date: string;
		end_date: string;
	}[];
}

export type IncidentStatus = 'new' | 'in_progress' | 'resolved' | 'closed';
export type IncidentPriority = 'low' | 'medium' | 'high' | 'critical';

export interface IncidentEvent {
	uuid: string;
	created_at: string;
	user: string | null;
	status: IncidentStatus | '';
	text: string;
}

export interface Incident {
	uuid: string;
	project: number;
	utility: Utility;
	category: string;
	priority: IncidentPriority;
	status: IncidentStatus;
	title: string;
	description: string;
	address: string;
	reported_by: string | null;
	reported_at: string;
	resolved_at: string | null;
	geometry: Record<string, unknown>;
	events: IncidentEvent[];
}

export const SITE_STATUSES: readonly SiteStatus[] = ['planned', 'active', 'done'];
export const INCIDENT_STATUSES: readonly IncidentStatus[] = [
	'new',
	'in_progress',
	'resolved',
	'closed'
];
export const INCIDENT_PRIORITIES: readonly IncidentPriority[] = [
	'low',
	'medium',
	'high',
	'critical'
];

export const PRIORITY_COLORS: Record<IncidentPriority, string> = {
	low: '#16a34a',
	medium: '#eab308',
	high: '#ea580c',
	critical: '#dc2626'
};

export function siteStatusLabel(status: SiteStatus): string {
	return {
		planned: m.coord_status_planned(),
		active: m.coord_status_active(),
		done: m.coord_status_done()
	}[status];
}

export function incidentStatusLabel(status: IncidentStatus | ''): string {
	if (!status) return '';
	return {
		new: m.coord_incident_new(),
		in_progress: m.coord_incident_in_progress(),
		resolved: m.coord_incident_resolved(),
		closed: m.coord_incident_closed()
	}[status];
}

export function priorityLabel(priority: IncidentPriority): string {
	return {
		low: m.coord_priority_low(),
		medium: m.coord_priority_medium(),
		high: m.coord_priority_high(),
		critical: m.coord_priority_critical()
	}[priority];
}

/**
 * Formats metres with German grouping.
 * @param value - Length in metres.
 * @returns E.g. "1.234 m".
 */
export function formatMeters(value: number): string {
	return `${Math.round(value).toLocaleString('de-DE')} m`;
}

/**
 * Possible saving of joint construction.
 * @param length - Shared length in metres.
 * @param costPerMeter - Civil works cost in €/m.
 * @param savingPercent - Share of the civil works cost saved.
 * @returns The saving in euros.
 */
export function jointSaving(length: number, costPerMeter: number, savingPercent: number): number {
	return Math.max(0, length) * Math.max(0, costPerMeter) * (Math.max(0, savingPercent) / 100);
}

/**
 * Whether two date ranges (ISO dates) overlap.
 * @returns True when they share at least one day.
 */
export function rangesOverlap(aStart: string, aEnd: string, bStart: string, bEnd: string): boolean {
	return aStart <= bEnd && bStart <= aEnd;
}
