import { getLocale } from '$lib/paraglide/runtime';

/** A text in German and English. */
export interface Text {
	de: string;
	en: string;
}

/**
 * Picks the text of the current language.
 * @param text - German and English text.
 * @returns The text for the current locale.
 */
export function t(text: Text): string {
	return getLocale() === 'en' ? text.en : text.de;
}

/** An input of an analysis. */
export interface ParamDef {
	key: string;
	label: Text;
	type: 'number' | 'boolean';
	default: number | boolean;
	step?: number;
	min?: number;
	max?: number;
}

/** One analysis of a utility. */
export interface AnalysisDef {
	id: string;
	label: Text;
	hint: Text;
	params: ParamDef[];
	/** The analysis can use a point clicked on the map (hint text). */
	pick?: Text;
	/** CSV upload (sewer CCTV import). */
	upload?: { label: Text; template: string };
}

export type AnalysisUtility = 'sewer' | 'heat' | 'water';

const num = (key: string, de: string, en: string, value: number, step = 1, min = 0): ParamDef => ({
	key,
	label: { de, en },
	type: 'number',
	default: value,
	step,
	min
});
const bool = (key: string, de: string, en: string, value: boolean): ParamDef => ({
	key,
	label: { de, en },
	type: 'boolean',
	default: value
});

export const SEWER_ANALYSES: AnalysisDef[] = [
	{
		id: 'profile',
		label: { de: 'Längsschnitt', en: 'Longitudinal section' },
		hint: {
			de: 'Schacht oder Haltung anklicken: der Fließweg bis zum Auslauf wird als Längsschnitt mit Deckel-, Sohl- und Scheitelhöhen gezeigt.',
			en: 'Click a manhole or sewer: the flow path to the outlet is shown as longitudinal section with cover, invert and crown levels.'
		},
		params: [],
		pick: { de: 'Startschacht in der Karte anklicken.', en: 'Click the start manhole on the map.' }
	},
	{
		id: 'slope',
		label: { de: 'Gefälleprüfung', en: 'Slope check' },
		hint: {
			de: 'Markiert Haltungen mit Gegengefälle und mit weniger als dem Mindestgefälle (Faustregel 1:DN, z. B. DN 300 → 3,3 ‰, oder fester Wert).',
			en: 'Marks sewers with reverse slope or less than the minimum slope (rule of thumb 1:DN, e.g. DN 300 → 3.3 ‰, or a fixed value).'
		},
		params: [
			num('fixed_min', 'Fester Mindestwert ‰ (0 = 1:DN)', 'Fixed minimum ‰ (0 = 1:DN)', 0, 0.5)
		]
	},
	{
		id: 'catchment',
		label: { de: 'Einzugsgebiete', en: 'Catchments' },
		hint: {
			de: 'Gebäude und Einwohner, die durch jede Haltung entwässern (aufsummiert in Fließrichtung). Klick auf eine Haltung zeigt ihr Einzugsgebiet mit Fläche.',
			en: 'Buildings and inhabitants draining through every sewer (summed up downstream). Click a sewer to show its catchment and area.'
		},
		params: [num('persons_per_unit', 'Einwohner je Wohneinheit', 'Inhabitants per unit', 2, 0.1)],
		pick: { de: 'Optional: Haltung anklicken.', en: 'Optional: click a sewer.' }
	},
	{
		id: 'inspection',
		label: { de: 'TV-Inspektion', en: 'CCTV inspection' },
		hint: {
			de: 'Zustandsklassen und Schäden aus der Kamerabefahrung. Neue Befunde als CSV importieren (Spalten: Haltung;Station;Code;Klasse;Datum;Bemerkung). Die Haltung erhält die schlechteste Klasse.',
			en: 'Condition classes and damages from the CCTV inspection. Import new findings as CSV (columns: Haltung;Station;Code;Klasse;Datum;Bemerkung). The sewer gets the worst class.'
		},
		params: [
			num('max_age_years', 'Wiederholungsprüfung nach Jahren', 'Re-inspection after years', 10)
		],
		upload: {
			label: { de: 'Befunde importieren (CSV)', en: 'Import findings (CSV)' },
			template:
				'Haltung;Station;Code;Klasse;Datum;Bemerkung\nH Beispielstraße 01;12,5;BAB;2;2027-04-15;Riss längs\n'
		}
	},
	{
		id: 'rehab',
		label: { de: 'Sanierungsplanung', en: 'Rehabilitation plan' },
		hint: {
			de: 'Maßnahme je Haltung aus Zustandsklasse und Schäden (Erneuerung, Inliner, Reparatur) mit Kostenschätzung, nach Dringlichkeit auf Jahre mit festem Budget verteilt.',
			en: 'Measure per sewer from condition class and damages (replacement, liner, repair) with cost estimate, scheduled by urgency over years with a fixed budget.'
		},
		params: [
			num('budget', 'Budget pro Jahr (€)', 'Budget per year (€)', 500000, 50000),
			num('start_year', 'Startjahr', 'Start year', new Date().getFullYear() + 1)
		]
	}
];

export const HEAT_ANALYSES: AnalysisDef[] = [
	{
		id: 'densification',
		label: { de: 'Nachverdichtung', en: 'Densification' },
		hint: {
			de: 'Gebäude in der Nähe des Wärmenetzes ohne Hausübergabestation, mit geschätzter Anschlussleistung aus den Wohneinheiten.',
			en: 'Buildings near the heat network without a substation, with estimated load from the residential units.'
		},
		params: [
			num('distance', 'Max. Abstand zum Netz (m)', 'Max. distance to network (m)', 30, 5),
			num('kw_per_unit', 'Leistung je Wohneinheit (kW)', 'Load per unit (kW)', 8, 0.5)
		]
	},
	{
		id: 'density',
		label: { de: 'Wärmedichte', en: 'Heat density' },
		hint: {
			de: 'Wärmebedarf je Rasterzelle in MWh/(ha·a), eingeteilt in die üblichen Klassen der kommunalen Wärmeplanung. Optional mit noch nicht angeschlossenen Gebäuden.',
			en: 'Heat demand per grid cell in MWh/(ha·a), in the usual classes of municipal heat planning. Optionally including buildings not yet connected.'
		},
		params: [
			num('cell', 'Rasterweite (m)', 'Cell size (m)', 100, 25, 25),
			num('full_load_hours', 'Vollbenutzungsstunden (h/a)', 'Full load hours (h/a)', 1800, 100),
			num('kw_per_unit', 'Leistung je Wohneinheit (kW)', 'Load per unit (kW)', 8, 0.5),
			bool(
				'include_potential',
				'Nicht angeschlossene Gebäude einbeziehen',
				'Include unconnected buildings',
				true
			)
		]
	},
	{
		id: 'losses',
		label: { de: 'Wärmeverluste', en: 'Heat losses' },
		hint: {
			de: 'Wärmeverlust je Leitung aus Nennweite, Dämmserie und Vor-/Rücklauftemperatur (typische KMR-Werte) und Netzverlust pro Jahr.',
			en: 'Heat loss per pipe from diameter, insulation series and supply/return temperature (typical bonded pipe values) and annual network loss.'
		},
		params: [
			num('ground_temperature', 'Erdreichtemperatur (°C)', 'Ground temperature (°C)', 10),
			num('full_load_hours', 'Vollbenutzungsstunden (h/a)', 'Full load hours (h/a)', 1800, 100)
		]
	},
	{
		id: 'hydraulics',
		label: { de: 'Hydraulischer Abgleich', en: 'Hydraulic balancing' },
		hint: {
			de: 'Massenströme, Fließgeschwindigkeit und Druckverlust je Leitung aus den Anschlussleistungen; ermittelt den Schlechtpunkt und die nötige Pumpenförderhöhe.',
			en: 'Mass flows, velocity and pressure loss per pipe from the connected loads; finds the worst point and the required pump head.'
		},
		params: [
			num('delta_t', 'Spreizung (K)', 'Temperature difference (K)', 30),
			num('simultaneity', 'Gleichzeitigkeitsfaktor', 'Simultaneity factor', 0.8, 0.05),
			num('max_r', 'Max. Druckverlust (Pa/m)', 'Max. pressure loss (Pa/m)', 200, 10),
			num('max_v', 'Max. Geschwindigkeit (m/s)', 'Max. velocity (m/s)', 2, 0.1),
			num(
				'station_dp_bar',
				'Differenzdruck Station (bar)',
				'Station differential pressure (bar)',
				1,
				0.1
			)
		]
	}
];

export const WATER_ANALYSES: AnalysisDef[] = [
	{
		id: 'fire',
		label: { de: 'Löschwasser', en: 'Fire water' },
		hint: {
			de: 'Abdeckung der Gebäude durch Hydranten im Umkreis und grobe Löschwassermenge je Hydrant aus der Nennweite der Leitung (DN < 100: 24, DN 100–150: 48, ab DN 150: 96 m³/h).',
			en: 'Coverage of the buildings by hydrants within the radius and rough fire water flow per hydrant from the pipe diameter.'
		},
		params: [
			num('radius', 'Umkreis (m)', 'Radius (m)', 150, 10),
			num('demand', 'Löschwasserbedarf (m³/h)', 'Fire water demand (m³/h)', 48, 6)
		]
	},
	{
		id: 'stagnation',
		label: { de: 'Spülpläne / Stagnation', en: 'Flushing / stagnation' },
		hint: {
			de: 'Verweilzeit des Wassers je Leitung aus Volumen und Verbrauch der versorgten Häuser; Endstränge als Spülplan nach Dringlichkeit mit nächstem Hydranten.',
			en: 'Residence time per pipe from volume and consumption of the supplied houses; dead ends as flushing plan by urgency with the nearest hydrant.'
		},
		params: [
			num('persons_per_unit', 'Einwohner je Wohneinheit', 'Inhabitants per unit', 2, 0.1),
			num('litres_per_day', 'Verbrauch (l/Einwohner·Tag)', 'Consumption (l/person·day)', 130, 5),
			num('warn_hours', 'Grenzwert Verweilzeit (h)', 'Residence time limit (h)', 24, 1)
		]
	},
	{
		id: 'breaks',
		label: { de: 'Schadensstatistik', en: 'Break statistics' },
		hint: {
			de: 'Rohrbrüche und Leckagen aus den Störungsmeldungen je Werkstoff und Baujahrzehnt (Schäden je km und Jahr) und daraus eine Erneuerungspriorität je Leitung.',
			en: 'Pipe breaks and leaks from the fault reports per material and decade (breaks per km and year) and a renewal priority per pipe.'
		},
		params: [num('match_distance', 'Zuordnung zur Leitung bis (m)', 'Match to pipe within (m)', 15)]
	},
	{
		id: 'valves',
		label: { de: 'Armaturenwartung', en: 'Valve maintenance' },
		hint: {
			de: 'Wann Schieber und Hydranten zuletzt betätigt wurden und wann sie fällig sind. In der Liste „Betätigt“ setzt das Datum auf heute.',
			en: 'When valves and hydrants were last operated and when they are due. “Operated” in the list sets the date to today.'
		},
		params: [
			num('valve_years', 'Intervall Schieber (Jahre)', 'Valve interval (years)', 2, 0.5),
			num('hydrant_years', 'Intervall Hydranten (Jahre)', 'Hydrant interval (years)', 1, 0.5),
			bool(
				'include_house',
				'Hausanschlussschieber einbeziehen',
				'Include house connection valves',
				false
			)
		]
	},
	{
		id: 'hydraulics',
		label: { de: 'Hydraulik', en: 'Hydraulics' },
		hint: {
			de: 'Vereinfachte Berechnung (Hazen-Williams, Baumnäherung, ebenes Gelände) für Spitzenverbrauch: Durchfluss, Geschwindigkeit und Druck je Leitung. Für eine genaue Rechnung mit Maschen und Höhen das Netz als EPANET-Datei exportieren.',
			en: 'Simplified calculation (Hazen-Williams, tree approximation, flat terrain) for peak demand: flow, velocity and pressure per pipe. Export to EPANET for an exact calculation with loops and elevations.'
		},
		params: [
			num('source_head', 'Druckhöhe Einspeisung (m)', 'Source head (m)', 50, 1),
			num('peak_factor', 'Spitzenfaktor', 'Peak factor', 3, 0.1),
			num('persons_per_unit', 'Einwohner je Wohneinheit', 'Inhabitants per unit', 2, 0.1),
			num('litres_per_day', 'Verbrauch (l/Einwohner·Tag)', 'Consumption (l/person·day)', 130, 5),
			num('min_pressure_bar', 'Mindestdruck (bar)', 'Minimum pressure (bar)', 2, 0.1)
		]
	}
];

export const ANALYSES: Record<AnalysisUtility, AnalysisDef[]> = {
	sewer: SEWER_ANALYSES,
	heat: HEAT_ANALYSES,
	water: WATER_ANALYSES
};

/** Rows of a result table as CSV (semicolon, German Excel). */
export function tableCsv(columns: string[], rows: Record<string, unknown>[]): string {
	const cell = (value: unknown) => {
		if (value === null || value === undefined) return '';
		const text = typeof value === 'number' ? String(value).replace('.', ',') : String(value);
		return /[;"\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
	};
	return [columns.join(';'), ...rows.map((row) => columns.map((c) => cell(row[c])).join(';'))].join(
		'\n'
	);
}
