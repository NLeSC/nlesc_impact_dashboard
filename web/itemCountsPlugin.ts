import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Plugin } from 'vite';
import { countItemTypes } from './src/lib/counting';

const VIRTUAL_ID = 'virtual:item-counts';
const FILE_NAME = 'retrieved_outputs_reviewed.csv';

// Aggregates data/csv/<YEAR>/retrieved_outputs_reviewed.csv at build time so the bundle only ships counts.
export function itemCounts(dataDir = resolve(__dirname, '../data/csv')): Plugin {
  return {
    name: 'item-counts',
    resolveId: (id) => (id === VIRTUAL_ID ? '\0' + VIRTUAL_ID : undefined),
    load(id) {
      if (id !== '\0' + VIRTUAL_ID) return;
      const result: Record<number, unknown> = {};
      for (const year of readdirSync(dataDir).filter((d) => /^\d{4}$/.test(d))) {
        const file = resolve(dataDir, year, FILE_NAME);
        if (!existsSync(file)) continue;
        this.addWatchFile(file);
        result[Number(year)] = countItemTypes(readFileSync(file, 'utf-8'));
      }
      return `export default ${JSON.stringify(result)};`;
    },
  };
}
