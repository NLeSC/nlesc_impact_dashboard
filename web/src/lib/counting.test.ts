import { describe, expect, it } from 'vitest';
import { countItemTypes, totalCounts } from './counting';

const csv = (types: string[]) => 'id,title,item_type\n' + types.map((t, i) => `${i},"a, b",${t}`).join('\n') + '\n';

describe('data', () => {
  it('counts only the dashboard item types', () => {
    expect(countItemTypes(csv(['blogPost', 'presentation', 'presentation', 'dataset', 'report', 'unknown']))).toEqual({
      blogPost: 1,
      computerProgram: 0,
      presentation: 2,
      journalArticle: 0,
      report: 1,
      dataset: 1,
    });
  });

  it('sums counts over all years', () => {
    const byYear = { 2024: countItemTypes(csv(['blogPost'])), 2025: countItemTypes(csv(['blogPost', 'journalArticle'])) };
    expect(totalCounts(byYear)).toMatchObject({ blogPost: 2, journalArticle: 1 });
  });
});
