/**
 * Whether a pipe material is asbestos cement (AZ), which needs special care
 * during any work on the pipe (TRGS 519).
 * @param material - Material name, e.g. "AZ (Asbestzement)".
 * @returns True for asbestos cement.
 */
export function isAsbestos(material: unknown): boolean {
	if (typeof material !== 'string') return false;
	const name = material.trim().toLowerCase();
	return name.includes('asbest') || /^az\b/.test(name);
}

/** Warning colour of asbestos cement pipes on the map and in the legend. */
export const ASBESTOS_COLOR = '#f59e0b';
