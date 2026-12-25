import { defineConfig, devices } from '@playwright/test';

/** E2E minimo del sitio navegable: build real servido por `vite preview`,
 * sin backend. Verifica routing SPA, carga del release estatico y render. */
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
    // Otro proyecto puede ocupar el puerto: reutilizarlo probaría el sitio equivocado.
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
