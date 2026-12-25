/** E2E del sitio navegable con el backend APAGADO (criterio Entrega 1).
 * Un solo spec, cinco recorridos: home, area, ficha, grafo 2D y chat honesto.
 * Los deep links prueban el fallback SPA del hosting.
 */
import { test, expect } from '@playwright/test';

test.describe('sitio navegable sin backend', () => {
  test('home carga', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1, name: 'IT Knowledge Map' })).toBeVisible();
  });

  test('area de la KB abre por deep link', async ({ page }) => {
    await page.goto('/kb/backend');
    await expect(page.getByRole('heading', { level: 1, name: 'Backend' })).toBeVisible();
    await expect(page.getByRole('list', { name: /Conceptos de Backend/ })).toBeVisible();
  });

  test('ficha de concepto muestra secciones', async ({ page, request }) => {
    const res = await request.get('/release/release.json');
    expect(res.ok()).toBeTruthy();
    const bootstrap = await res.json();
    const concept = bootstrap.concepts[0] as { uid: string; slug: string; title: string };

    await page.goto(`/kb/c/${concept.uid}/${concept.slug}`);
    await expect(page.getByRole('heading', { level: 1, name: concept.title })).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Objetivo' })).toBeVisible();
  });

  test('grafo 2D renderiza el canvas', async ({ page }) => {
    await page.goto('/graph?view=2d');
    await expect(page.locator('canvas')).toBeVisible();
  });

  test('el estado del mapa lleva de un hueco a su nota, que avisa si no cita fuentes', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ikm-onboarding-v1', 'dismissed'));
    await page.goto('/status');
    await expect(page.getByText(/de 255 notas citan fuentes/)).toBeVisible();
    await page.getByRole('list', { name: 'Notas por completar' }).getByRole('link').first().click();
    await expect(page.getByText(/todavía no cita fuentes|^Fuentes$/)).toBeVisible();
  });

  test('aprender: del objetivo a la ruta, y el progreso sobrevive a recargar', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ikm-onboarding-v1', 'dismissed'));
    await page.goto('/learn');
    await page.getByLabel('¿Qué hay que aprender?').fill('bases de datos vectoriales');
    await page.getByRole('list', { name: 'Objetivos posibles' }).getByRole('link').first().click();
    const steps = page.getByRole('list', { name: /Pasos hasta/ }).getByRole('listitem');
    expect(await steps.count()).toBeGreaterThan(1);
    await steps.first().getByRole('button').click();
    await page.reload();
    await expect(steps.first().getByRole('button')).toHaveAttribute('aria-pressed', 'true');
  });

  test('chat informa no disponible sin backend', async ({ page }) => {
    await page.goto('/chat');
    await expect(page.getByText(/no disponible/i)).toBeVisible({ timeout: 15_000 });
  });
});
