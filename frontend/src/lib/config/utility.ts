import { PROJECT_ROUTE_PREFIX } from './routes';

/** A utility (Sparte) documented in Qonnectra. */
export type Utility = 'fiber' | 'water' | 'sewer' | 'heat';

/** All utilities, in the order of the switch. */
export const UTILITIES: readonly Utility[] = ['fiber', 'water', 'sewer', 'heat'];

/** Route id prefix of the water network pages. */
export const WATER_ROUTE_PREFIX = `${PROJECT_ROUTE_PREFIX}/water`;
export const WATER_MAP_ROUTE_ID = `${WATER_ROUTE_PREFIX}/map`;
export const WATER_MANAGE_ROUTE_ID = `${WATER_ROUTE_PREFIX}/manage`;

/** Route id prefix of the sewer network pages. */
export const SEWER_ROUTE_PREFIX = `${PROJECT_ROUTE_PREFIX}/sewer`;
export const SEWER_MAP_ROUTE_ID = `${SEWER_ROUTE_PREFIX}/map`;

/** Route id prefix of the district heating pages. */
export const HEAT_ROUTE_PREFIX = `${PROJECT_ROUTE_PREFIX}/heat`;

/** Project pages that belong to both utilities and keep the current one. */
const SHARED_ROUTE_IDS: readonly string[] = [
	`${PROJECT_ROUTE_PREFIX}/address`,
	`${PROJECT_ROUTE_PREFIX}/address/[uuid]`,
	`${PROJECT_ROUTE_PREFIX}/netinfo`,
	PROJECT_ROUTE_PREFIX
];

/**
 * The utility a page belongs to: water and sewer pages to their utility, the other project
 * pages to fibre; shared and global pages to none (the switch keeps its state).
 * @param routeId - A `page.route.id`.
 * @returns The page's utility, or null when it serves both.
 */
export function utilityForRoute(routeId: string | null | undefined): Utility | null {
	if (!routeId) return null;
	if (routeId === WATER_ROUTE_PREFIX || routeId.startsWith(`${WATER_ROUTE_PREFIX}/`)) {
		return 'water';
	}
	if (routeId === SEWER_ROUTE_PREFIX || routeId.startsWith(`${SEWER_ROUTE_PREFIX}/`)) {
		return 'sewer';
	}
	if (routeId === HEAT_ROUTE_PREFIX || routeId.startsWith(`${HEAT_ROUTE_PREFIX}/`)) {
		return 'heat';
	}
	if (SHARED_ROUTE_IDS.includes(routeId)) return null;
	if (routeId.startsWith(`${PROJECT_ROUTE_PREFIX}/coordination/`)) return null;
	if (routeId.startsWith(`${PROJECT_ROUTE_PREFIX}/`)) return 'fiber';
	return null;
}
