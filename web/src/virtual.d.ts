declare module 'virtual:item-counts' {
  import type { CountsByYear } from './lib/counting';
  const counts: CountsByYear;
  export default counts;
}
