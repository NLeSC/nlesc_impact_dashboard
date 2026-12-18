<script lang="ts">
  import { Chart, PieController, ArcElement, Title, Tooltip, Legend } from 'chart.js';
  import { onMount } from 'svelte';

  Chart.register(PieController, ArcElement, Title, Tooltip, Legend);

  interface Props {
    title: string;
    labels: string[];
    values: number[];
    colors: string[];
  }
  let { title, labels, values, colors }: Props = $props();

  let canvas: HTMLCanvasElement;
  let chart: Chart<'pie'>;

  onMount(() => {
    chart = new Chart(canvas, {
      type: 'pie',
      data: { labels, datasets: [{ data: values, backgroundColor: colors }] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { title: { display: true, text: title }, legend: { position: 'bottom' } },
      },
    });
    return () => chart.destroy();
  });

  $effect(() => {
    if (!chart) return;
    chart.data.labels = labels;
    chart.data.datasets[0].data = values;
    chart.data.datasets[0].backgroundColor = colors;
    chart.options.plugins!.title!.text = title;
    chart.update();
  });
</script>

<div class="chart"><canvas bind:this={canvas}></canvas></div>

<style>
  .chart {
    position: relative;
    height: 320px;
    box-sizing: border-box;
    padding: 0.5rem;
    border: 1px solid #d3e4eb;
    border-radius: 0.5rem;
    background: #fff;
    box-shadow: 0 2px 8px rgb(29 48 59 / 8%);
  }
</style>
