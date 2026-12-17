<script lang="ts">
  import BarChart from './lib/BarChart.svelte';
  import PieChart from './lib/PieChart.svelte';
  import { ITEM_TYPES, dataByYear, totalCounts } from './lib/data';

  const years = Object.keys(dataByYear).map(Number).sort((a, b) => a - b);
  const colors: Record<(typeof ITEM_TYPES)[number], string> = {
    blogPost: '#ffb213',
    computerProgram: '#009ddd',
    presentation: '#2b6cb0',
    journalArticle: '#380339',
    report: '#e74c3c',
    dataset: '#667b8a',
  };
  const itemTypeLabels: Record<(typeof ITEM_TYPES)[number], string> = {
    blogPost: 'blog posts',
    computerProgram: 'software releases',
    presentation: 'presentations',
    journalArticle: 'papers',
    report: 'reports',
    dataset: 'datasets',
  };

  // null means "all years".
  let selectedYear = $state<number | null>(years.at(-1) ?? null);

  const pieCounts = $derived(selectedYear === null ? totalCounts(dataByYear) : dataByYear[selectedYear]);
  const pieTitle = $derived(`Outputs per type (${selectedYear ?? 'all years'})`);
</script>

<header class="masthead">
  <div class="masthead-inner">
    <a class="brand" href="https://www.esciencecenter.nl/" aria-label="Netherlands eScience Center home">
      <span class="brand-country">Netherlands</span>
      <span class="brand-name">eScience Center</span>
    </a>
    <h1>Impact Dashboard</h1>
  </div>
</header>

<main>
  <div class="year-picker" aria-label="Year">
    <span>Year</span>
    <div class="year-buttons" role="group" aria-label="Select year">
      <button type="button" aria-pressed={selectedYear === null} onclick={() => (selectedYear = null)}>All years</button>
      {#each years as year}
        <button type="button" aria-pressed={selectedYear === year} onclick={() => (selectedYear = year)}>{year}</button>
      {/each}
    </div>
  </div>

  <section class="grid">
    {#each ITEM_TYPES as type}
      <BarChart
        title={itemTypeLabels[type]}
        {years}
        values={years.map((y) => dataByYear[y][type])}
        color={colors[type]}
        {selectedYear}
        onselect={(year) => (selectedYear = year)}
      />
    {/each}
  </section>

  <section class="pie">
    <PieChart
      title={pieTitle}
      labels={ITEM_TYPES.map((type) => itemTypeLabels[type])}
      values={ITEM_TYPES.map((t) => pieCounts[t])}
      colors={ITEM_TYPES.map((t) => colors[t])}
    />
  </section>
</main>

<style>
  :global(:root) {
    --brand-blue: #009ddd;
    --brand-blue-dark: #006f9b;
    --brand-blue-light: #e5f5fb;
    --brand-orange: #ffb213;
    --ink: #1d303b;
    --muted: #526773;
    --line: #d3e4eb;
    --surface: #fff;
  }

  :global(body) {
    font-family: system-ui, sans-serif;
    margin: 0;
    background: #f5fbfd;
    color: var(--ink);
  }
  .masthead {
    border-top: 5px solid var(--brand-blue);
    border-bottom: 1px solid var(--line);
    background: var(--surface);
  }
  .masthead-inner {
    max-width: 1100px;
    margin: 0 auto;
    padding: 1rem 1.5rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
  }
  .brand {
    display: flex;
    flex-direction: column;
    border-left: 4px solid var(--brand-orange);
    padding-left: 0.75rem;
    line-height: 1.1;
    text-decoration: none;
  }
  .brand-country {
    color: var(--muted);
    font-size: 0.75rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }
  .brand-name {
    color: var(--brand-blue-dark);
    font-size: 1.3rem;
    font-weight: 750;
  }
  h1 {
    margin: 0;
    font-size: clamp(1.3rem, 3vw, 1.75rem);
  }
  main {
    max-width: 1100px;
    margin: 0 auto;
    padding: 1rem 1.5rem 3rem;
  }
  .year-picker {
    display: flex;
    align-items: center;
    gap: 0.75rem;
  }
  .year-buttons {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  button {
    border: 1px solid var(--line);
    border-radius: 999px;
    padding: 0.4rem 0.75rem;
    background: var(--surface);
    color: inherit;
    font: inherit;
    cursor: pointer;
  }
  button:hover {
    border-color: var(--brand-blue);
    background: var(--brand-blue-light);
  }
  button[aria-pressed='true'] {
    border-color: var(--brand-blue-dark);
    background: var(--brand-blue-dark);
    color: white;
  }
  button:focus-visible {
    outline: 2px solid var(--brand-blue);
    outline-offset: 2px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
    gap: 1rem;
    margin: 1rem 0;
  }
  .pie {
    max-width: 420px;
    margin: 0 auto;
  }

  @media (max-width: 480px) {
    .masthead-inner {
      align-items: flex-start;
      flex-direction: column;
    }
    .year-picker {
      align-items: flex-start;
      flex-direction: column;
      gap: 0.5rem;
    }
  }
</style>
