import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { EXAMPLE_TASKS } from '../lib/examplePlan';
import { buildPrereqs } from '../lib/learning';
import { buildPlan } from '../lib/plan';
import Landing from '../routes/Landing';

const readJson = (name: string) => JSON.parse(readFileSync(`public/release/${name}`, 'utf-8'));
const PlanStub = () => <p>plan: {useLocation().state?.goal}</p>;
const open = () => render(
  <MemoryRouter><Routes><Route path="/" element={<Landing />} /><Route path="/plan" element={<PlanStub />} /></Routes></MemoryRouter>,
);

describe('Landing', () => {
  afterEach(cleanup);

  it('takes the written project to the planner', () => {
    open();
    fireEvent.change(screen.getByLabelText('¿Qué quieres construir?'), { target: { value: ' una tienda online ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Empezar mi plan' }));
    expect(screen.getByText('plan: una tienda online')).toBeInTheDocument();
  });

  it('the closing repeats the same action, and the map is one click away', () => {
    open();
    expect(screen.getByRole('link', { name: 'Empezar mi plan' })).toHaveAttribute('href', '/plan');
    expect(screen.getByRole('link', { name: 'Explorar el mapa' })).toHaveAttribute('href', '/concepts');
    for (const [name, href] of [['Grafo', '/graph'], ['Aprender', '/learn'], ['Chat', '/chat'], ['Privacidad', '/privacy']]) {
      expect(screen.getByRole('link', { name })).toHaveAttribute('href', href);
    }
  });

  it('the numbers match the published release', () => {
    open();
    const { counts } = readJson('manifest.json');
    expect(document.body).toHaveTextContent(`mapa de ${counts.concepts} conceptos`);
    expect(document.body).toHaveTextContent(`${counts.areas} áreas y con ${counts.relations} relaciones`);
  });

  it('the example is true: its concepts exist and its order is the one of the planner', () => {
    const { concepts } = readJson('release.json');
    for (const c of EXAMPLE_TASKS.flatMap((t) => t.concepts)) {
      expect(concepts).toContainEqual(expect.objectContaining({ uid: c.uid, title: c.title, slug: c.slug, area_uid: c.area }));
    }
    const prereqs = buildPrereqs(readJson('graph.json'), new Map(concepts.map((c: any, i: number) => [c.uid, i])));
    const drafts = EXAMPLE_TASKS.map((t) => ({ ...t, why: '', concepts: t.concepts.map((c) => c.uid) }));
    const plan = buildPlan({ id: 'x', goal: '', drafts, gaps: [], prereqs, now: 0 });
    expect(plan.tasks.map((t) => t.title)).toEqual(EXAMPLE_TASKS.map((t) => t.title));

    open();
    const route = within(screen.getByRole('list', { name: 'Ejemplo de plan' }));
    expect(route.getByRole('link', { name: 'Data Modeling' })).toHaveAttribute('href', expect.stringMatching(/^\/kb\/c\//));
  });
});
