/** E2E of the navigable site with the backend OFF (Delivery 1 criterion).
 * A single spec, five journeys: home, area, concept page, 2D graph and honest chat.
 * The deep links exercise the hosting's SPA fallback.
 */
import { test, expect } from '@playwright/test';

test.describe('navigable site without a backend', () => {
  test('home loads', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1, name: 'De lo que quieres construir a la primera tarea' })).toBeVisible();
  });

  test('a KB area opens from a deep link', async ({ page }) => {
    await page.goto('/kb/backend');
    await expect(page.getByRole('heading', { level: 1, name: 'Backend' })).toBeVisible();
    await expect(page.getByRole('list', { name: /Conceptos de Backend/ })).toBeVisible();
  });

  test('a concept page shows its sections', async ({ page, request }) => {
    const res = await request.get('/release/release.json');
    expect(res.ok()).toBeTruthy();
    const bootstrap = await res.json();
    const concept = bootstrap.concepts[0] as { uid: string; slug: string; title: string };

    await page.goto(`/kb/c/${concept.uid}/${concept.slug}`);
    await expect(page.getByRole('heading', { level: 1, name: concept.title })).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Objetivo' })).toBeVisible();
  });

  test('the 2D graph renders the canvas', async ({ page }) => {
    await page.goto('/graph?view=2d');
    await expect(page.locator('canvas')).toBeVisible();
  });

  test('the map status leads from a gap to its note, which warns if it cites no sources', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ikm-onboarding-v1', 'dismissed'));
    await page.goto('/status');
    await expect(page.getByText(/de 255 notas citan fuentes/)).toBeVisible();
    await page.getByRole('list', { name: 'Notas por completar' }).getByRole('link').first().click();
    await expect(page.getByText(/todavía no cita fuentes|^Fuentes$/)).toBeVisible();
  });

  test('learn: from the goal to the path, and progress survives a reload', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ikm-onboarding-v1', 'dismissed'));
    await page.goto('/learn');
    await page.getByLabel('¿Qué hay que aprender?').fill('bases de datos vectoriales');
    await page.getByRole('list', { name: 'Objetivos posibles' }).getByRole('link').first().click();
    const steps = page.getByRole('list', { name: /Pasos hasta/ }).getByRole('listitem');
    await expect(steps.nth(1)).toBeVisible(); // count() does not wait for the page to render
    expect(await steps.count()).toBeGreaterThan(1);
    await steps.first().getByRole('button').click();
    await page.reload();
    await expect(steps.first().getByRole('button')).toHaveAttribute('aria-pressed', 'true');
  });

  test('plan: on a phone the planner is reachable, and without a backend it says so and keeps the text', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ikm-onboarding-v1', 'dismissed'));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/concepts');
    await page.getByRole('navigation', { name: 'Navegación móvil' }).getByRole('link', { name: 'Mi plan' }).click();
    await page.getByLabel('Proyecto a construir').fill('una app de logística');
    await page.getByRole('button', { name: 'Crear plan' }).click();
    await expect(page.getByRole('alert')).toContainText('No se pudo crear el plan');
    await expect(page.getByLabel('Proyecto a construir')).toHaveValue('una app de logística');
  });

  test('the chat reports it is unavailable without a backend', async ({ page }) => {
    await page.goto('/chat');
    await expect(page.getByText(/no disponible/i)).toBeVisible({ timeout: 15_000 });
  });
});
