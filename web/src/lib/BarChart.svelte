<script lang="ts">
  import { Chart, BarController, BarElement, CategoryScale, LinearScale, Title, Tooltip } from 'chart.js';
  import { onMount } from 'svelte';

  Chart.register(BarController, BarElement, CategoryScale, LinearScale, Title, Tooltip);

  interface Props {
    title: string;
    years: number[];
    values: number[];
    color: string;
    selectedYear: number | null;
    onselect: (year: number) => void;
  }
  let { title, years, values, color, selectedYear, onselect }: Props = $props();

  let canvas: HTMLCanvasElement;
  let chart: Chart<'bar'>;

  // Non-selected bars are dimmed only while a year is selected.
  const barColors = () => years.map((y) => (selectedYear === null || y === selectedYear ? color : color + '55'));

  onMount(() => {
    chart = new Chart(canvas, {
      type: 'bar',
      data: { labels: years.map(String), datasets: [{ data: values, backgroundColor: barColors() }] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, title: { display: true, text: title } },
        scales: {
          x: { grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: 'rgba(29, 48, 59, 0.08)' },
          },
        },
        onClick: (_event, elements) => {
          if (elements.length) onselect(years[elements[0].index]);
        },
        onHover: (event, elements) => {
          (event.native?.target as HTMLElement).style.cursor = elements.length ? 'pointer' : 'default';
        },
      },
    });
    return () => chart.destroy();
  });

  $effect(() => {
    if (!chart) return;
    chart.data.labels = years.map(String);
    chart.data.datasets[0].data = values;
    chart.data.datasets[0].backgroundColor = barColors();
    chart.update();
  });
</script>

<div class="chart"><canvas bind:this={canvas}></canvas></div>

<style>
  .chart {
    position: relative;
    height: clamp(180px, 26vh, 220px);
    box-sizing: border-box;
    padding: 0.5rem;
    border: 1px solid #d3e4eb;
    border-radius: 0.5rem;
    background: #fff;
    box-shadow: 0 2px 8px rgb(29 48 59 / 8%);
  }
</style>
