import { Chart } from 'chart.js';
import { mount } from 'svelte';
import App from './App.svelte';

Chart.defaults.color = '#1d303b';
Chart.defaults.borderColor = '#8a9ba4';
Chart.defaults.font.family = 'Assistant, system-ui, sans-serif';

export default mount(App, { target: document.getElementById('app')! });
