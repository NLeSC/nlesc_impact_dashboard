import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { itemCounts } from './itemCountsPlugin';

// The base path must match the GitHub Pages project URL.
export default defineConfig({
  base: process.env.VITE_BASE ?? '/nlesc_impact_dashboard/',
  plugins: [svelte(), itemCounts()],
  server: { fs: { allow: ['..'] } },
  test: { include: ['src/**/*.test.ts'] },
});
