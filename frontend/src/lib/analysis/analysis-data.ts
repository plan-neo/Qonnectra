/** Uniform result of the network analyses (see backend ``apps/analysis/common.py``). */
export interface AnalysisTable {
	title: string;
	columns: string[];
	rows: Record<string, unknown>[];
	action?: string;
	action_label?: string;
}

export interface ProfileStation {
	x: number;
	name: string | null;
	cover: number | null;
	invert: number | null;
}

export interface ProfileSegment {
	x0: number;
	x1: number;
	inv0: number | null;
	inv1: number | null;
	dn: number | null;
	name: string | null;
	slope: number | null;
}

export interface AnalysisResult {
	features: {
		type: 'Feature';
		geometry: Record<string, unknown> | null;
		properties: Record<string, unknown>;
	}[];
	legend: { color: string; label: string }[];
	stats: { label: string; value: string }[];
	tables: AnalysisTable[];
	profile?: { stations: ProfileStation[]; segments: ProfileSegment[] };
	download?: { label: string; path: string };
}
