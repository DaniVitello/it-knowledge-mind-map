import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import map from '../data/landing-map.json';
import { ONBOARDING_KEY } from '../hooks/useOnboarding';
import { EXAMPLES } from '../lib/examplePlan';
import { buildPrereqs } from '../lib/learning';
import { buildPlan } from '../lib/plan';
import Landing from '../routes/Landing';

const readJson = (name: string) => JSON.parse(readFileSync(`public/release/${name}`, 'utf-8'));
const PlanStub = () => { const { state } = useLocation(); return <p>{state.start ? 'starts' : 'waits'}: {state.goal}</p>; };
const open = () => render(
  <MemoryRouter><Routes><Route path="/" element={<Landing />} /><Route path="/plan" element={<PlanStub />} /></Routes></MemoryRouter>,
);
const goalField = () => screen.getByRole('textbox', { name: '¿Qué quieres construir?' });
const start = () => fireEvent.click(screen.getByRole('button', { name: 'Empezar mi plan' }));

describe('Landing', () => {
  afterEach(() => { cleanup(); localStorage.clear(); });

  it('takes the written project to the planner, which starts without a welcome dialog on top', () => {
    open();
    fireEvent.change(goalField(), { target: { value: ' una app de turnos ' } });
    start();
    expect(screen.getByText('starts: una app de turnos')).toBeInTheDocument();
    expect(localStorage.getItem(ONBOARDING_KEY)).toBe('dismissed');
  });

  it('an example fills the field and changes the plan that is drawn', () => {
    open();
    const [first, second] = EXAMPLES;
    expect(goalField()).toHaveValue('');
    expect(screen.getByRole('list', { name: 'Ejemplo de plan' })).toHaveTextContent(first.tasks[0].title);

    fireEvent.click(screen.getByRole('button', { name: second.name }));
    expect(goalField()).toHaveValue(second.goal);
    expect(screen.getByRole('button', { name: second.name })).toHaveAttribute('aria-pressed', 'true');
    const route = screen.getByRole('list', { name: 'Ejemplo de plan' });
    for (const t of second.tasks) expect(route).toHaveTextContent(t.title);
    expect(route).not.toHaveTextContent(first.tasks[0].title);
    start();
    expect(screen.getByText(`starts: ${second.goal}`)).toBeInTheDocument();
  });

  it('the closing repeats the same action, and every part of the site is one click away', () => {
    open();
    expect(screen.getByRole('link', { name: 'Empezar mi plan' })).toHaveAttribute('href', '/plan');
    for (const [name, href] of [['Explorar el mapa', '/concepts'], ['Grafo', '/graph'], ['Aprender', '/learn'], ['Chat', '/chat'], ['Privacidad', '/privacy']]) {
      expect(screen.getByRole('link', { name })).toHaveAttribute('href', href);
    }
  });

  it('the numbers, the areas and the drawn map match the published release', () => {
    open();
    const { counts } = readJson('manifest.json');
    expect(document.body).toHaveTextContent(`mapa de ${counts.concepts} conceptos`);
    expect(document.body).toHaveTextContent(`${counts.relations} relaciones`);
    const areas = within(screen.getByRole('list', { name: 'Áreas del mapa' }));
    for (const a of readJson('areas.json')) expect(areas.getByRole('link', { name: `${a.name} ${a.count}` })).toBeInTheDocument();

    const graph = readJson('graph.json');
    expect(map.nodes.map(([uid, title]) => [uid, title])).toEqual(graph.nodes.map((n: any) => [n.uid, n.title]));
    expect(map.edges).toHaveLength(graph.edges.length);
  });

  it.each(EXAMPLES)('the example is true: $name', ({ tasks }) => {
    const { concepts } = readJson('release.json');
    const used = tasks.flatMap((t) => t.concepts);
    // Each concept has one place in the drawing.
    expect(new Set(used.map((c) => c.uid)).size).toBe(used.length);
    for (const c of used) {
      expect(concepts).toContainEqual(expect.objectContaining({ uid: c.uid, title: c.title, slug: c.slug, area_uid: c.area }));
    }
    const prereqs = buildPrereqs(readJson('graph.json'), new Map(concepts.map((c: any, i: number) => [c.uid, i])));
    const drafts = tasks.map((t) => ({ ...t, why: '', concepts: t.concepts.map((c) => c.uid) }));
    const plan = buildPlan({ id: 'x', goal: '', drafts, gaps: [], prereqs, now: 0 });
    expect(plan.tasks.map((t) => t.title)).toEqual(tasks.map((t) => t.title));
  });
});
