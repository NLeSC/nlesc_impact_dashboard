import counts from 'virtual:item-counts';
import type { CountsByYear } from './counting';

export { ITEM_TYPES, totalCounts } from './counting';
export const dataByYear: CountsByYear = counts;
