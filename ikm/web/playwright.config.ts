import { defineConfig, devices } from '@playwright/test';

/** Minimal E2E of the navigable site: real build served by `vite preview`,
 * without a backend. Checks SPA routing, static release loading and rendering. */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4317',
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npx vite preview --host 127.0.0.1 --port 4317 --strictPort',
    url: 'http://127.0.0.1:4317',
    // Another project may be using the port: reusing it would test the wrong site.
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
