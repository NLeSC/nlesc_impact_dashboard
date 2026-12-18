import Papa from 'papaparse';

export const ITEM_TYPES = ['blogPost', 'computerProgram', 'presentation', 'journalArticle', 'report', 'dataset'] as const;
export type ItemType = (typeof ITEM_TYPES)[number];
export type Counts = Record<ItemType, number>;
export type CountsByYear = Record<number, Counts>;

export function emptyCounts(): Counts {
  return { blogPost: 0, computerProgram: 0, presentation: 0, journalArticle: 0, report: 0, dataset: 0 };
}

export function countItemTypes(csv: string): Counts {
  const counts = emptyCounts();
  const { data } = Papa.parse<Record<string, string>>(csv, { header: true, skipEmptyLines: true });
  for (const row of data) {
    const type = row.item_type as ItemType;
    if (type in counts) counts[type] += 1;
  }
  return counts;
}

export function totalCounts(byYear: CountsByYear): Counts {
  const total = emptyCounts();
  for (const counts of Object.values(byYear)) {
    for (const type of ITEM_TYPES) total[type] += counts[type];
  }
  return total;
}
