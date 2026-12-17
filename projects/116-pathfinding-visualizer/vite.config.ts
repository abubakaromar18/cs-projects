import { defineConfig } from 'vitest/config';

export default defineConfig({
  // Relative asset URLs, so dist/ works from any sub-path (e.g. GitHub Pages).
  base: './',
  test: { include: ['tests/**/*.test.ts'] },
});
