import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

const { release } = vi.hoisted(() => {
  const concept = (uid: string, title: string) => ({
    uid, title, slug: uid, area_uid: 'backend', numero: null, marks_count: 0, sections_missing: [], aliases: [],
  });
  const concepts = [concept('c_net', 'Redes'), concept('c_api', 'APIs'), concept('c_ml', 'ML')];
  const area = { uid: 'backend', name: 'Backend', order: 1, color_token: 'x', count: 3, professional_roles: [] };
  const edge = (source: string, target: string) => ({ uid: source + target, source, target, type: 'prerequisite', cross_area: false, has_explanation: true });
  return { release: {
    bootstrap: { concepts }, areas: [area], areaByUid: new Map([['backend', area]]), byArea: new Map([['backend', concepts]]),
    byUid: new Map(concepts.map((c) => [c.uid, c])),
    graph: { nodes: concepts.map((c) => ({ ...c, grado: 1, x: 0, y: 0 })), edges: [edge('c_net', 'c_api')] },
  } };
});
vi.mock('../lib/release', () => ({ useRelease: () => release }));

import Plans from '../routes/Plans';
import PlanView from '../routes/PlanView';
import Today from '../routes/Today';
import { loadPlans } from '../state/plans';
import { loadProgress } from '../state/progress';

const task = (title: string, ...concepts: string[]) => ({ title, doneWhen: `${title} responde`, why: `${title} hace falta`, concepts });
const OK = {
  status: 'ok', concepts: [], gaps: ['Ruteo de vehículos'],
  // Out of order on purpose: "Redes" is a prerequisite of "APIs".
  tasks: [task('Publicar la API', 'c_api'), task('Configurar la red', 'c_net'), task('Predecir la demanda', 'c_ml')],
  trace: { needs: ['exponer una API'], method: 'embeddings', candidates: 12, dropped: 1 },
};
const reply = (body: unknown, status = 200) =>
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));

const open = (url: string | { pathname: string; state: unknown }) => render(
  <MemoryRouter initialEntries={[url]}>
    <Routes>
      <Route path="plan" element={<Plans />} />
      <Route path="plan/:id" element={<PlanView />} />
      <Route path="plan/:id/today" element={<Today />} />
    </Routes>
  </MemoryRouter>,
);
const ask = (goal = 'una app de logística con IA') => {
  fireEvent.change(screen.getByLabelText('Proyecto a construir'), { target: { value: goal } });
  fireEvent.click(screen.getByRole('button', { name: 'Crear plan' }));
};
const steps = () => within(screen.getByRole('list', { name: 'Tareas' })).getAllByRole('listitem').map((li) => within(li).getByRole('heading').textContent);
async function savedPlan() {
  reply(OK);
  open('/plan');
  ask();
  fireEvent.click(await screen.findByRole('button', { name: 'Guardar plan' }));
  await screen.findByRole('link', { name: 'Ir a la tarea de hoy' });
  return loadPlans()[0].id;
}

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('goal', () => {
  it('shows a draft ordered by prerequisites, and nothing is saved until it is accepted', async () => {
    reply(OK);
    open('/plan');
    ask();
    await screen.findByRole('heading', { name: 'Revisar el plan' });
    expect(steps()).toEqual(['Configurar la red', 'Publicar la API', 'Predecir la demanda']);
    expect(screen.getByText('Ruteo de vehículos')).toBeInTheDocument();
    expect(loadPlans()).toEqual([]);
  });

  it('the draft accepts changes: removing a task and marking what is known', async () => {
    reply(OK);
    open('/plan');
    ask();
    fireEvent.click(await screen.findByRole('button', { name: 'Quitar Predecir la demanda' }));
    fireEvent.click(screen.getByRole('button', { name: 'Ya sé Redes' }));
    fireEvent.click(screen.getByRole('button', { name: 'Guardar plan' }));
    await waitFor(() => expect(loadPlans()).toHaveLength(1));
    expect(loadPlans()[0].tasks.map((t) => t.title)).toEqual(['Configurar la red', 'Publicar la API']);
    expect(loadPlans()[0].goal).toBe('una app de logística con IA');
    expect(loadProgress().concepts.c_net.status).toBe('known');
  });

  it('sends only the goal, not what the person knows', async () => {
    localStorage.setItem('ikm-progress', JSON.stringify({ version: 1, concepts: { c_net: { status: 'known', box: 1, due: Date.now() + 1e9, at: 1 } } }));
    reply(OK);
    open('/plan');
    ask();
    await screen.findByRole('heading', { name: 'Revisar el plan' });
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toMatch(/\/api\/plan$/);
    expect(JSON.parse(String(init!.body))).toEqual({ goal: 'una app de logística con IA' });
  });

  it.each([
    ['out of scope', { status: 'out_of_scope', tasks: [], gaps: [], concepts: [] }, 200, /no parece un proyecto de IT/],
    ['usage limit', { error: 'rate_limited' }, 429, /límite de uso/],
    ['server down', {}, 500, /No se pudo crear el plan/],
  ])('explains the problem and keeps the text: %s', async (_, body, status, message) => {
    reply(body, status);
    open('/plan');
    ask('una torta');
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.getByLabelText('Proyecto a construir')).toHaveValue('una torta');
  });

  it('without a model it offers the concepts that were found', async () => {
    reply({ status: 'degraded', degraded_reason: 'no_llm', tasks: [], gaps: [], concepts: [{ uid: 'c_api', title: 'APIs', slug: 'c_api' }] });
    open('/plan');
    ask();
    expect(await screen.findByRole('alert')).toHaveTextContent('no está disponible');
    expect(screen.getByRole('link', { name: /APIs/ })).toHaveAttribute('href', '/learn/c_api');
  });
});

describe('plan', () => {
  it('shows what is locked and why, and how the plan was made', async () => {
    const id = await savedPlan();
    cleanup();
    open(`/plan/${id}`);
    const locked = screen.getByRole('heading', { name: 'Publicar la API' }).closest('li')!;
    expect(locked).toHaveTextContent('Primero: Configurar la red');
    expect(within(locked).queryByRole('button', { name: /Empezar/ })).toBeNull();
    expect(screen.getByText('Cómo se armó este plan')).toBeInTheDocument();
    expect(screen.getByText(/exponer una API/)).toBeInTheDocument();
  });

  it('a plan that does not exist offers a way out', () => {
    open('/plan/nope');
    expect(screen.getByRole('link', { name: 'Ver mis planes' })).toHaveAttribute('href', '/plan');
  });

  it('deleting asks first', async () => {
    const id = await savedPlan();
    fireEvent.click(screen.getByRole('button', { name: 'Eliminar plan' }));
    expect(loadPlans().map((p) => p.id)).toEqual([id]);
    fireEvent.click(screen.getByRole('button', { name: 'Sí, eliminar' }));
    expect(loadPlans()).toEqual([]);
  });
});

describe('today', () => {
  it('one task at a time: start, prove, and the next one is unlocked', async () => {
    const id = await savedPlan();
    cleanup();
    open(`/plan/${id}/today`);
    fireEvent.click(screen.getByRole('button', { name: 'Empezar: Configurar la red' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Configurar la red');
    const finish = screen.getByRole('button', { name: 'Terminar tarea' });
    fireEvent.change(screen.getByLabelText('¿Qué lo demuestra?'), { target: { value: 'ok' } });
    expect(finish).toBeDisabled();
    fireEvent.change(screen.getByLabelText('¿Qué lo demuestra?'), { target: { value: 'https://ejemplo.dev/captura' } });
    fireEvent.click(finish);
    expect(loadPlans()[0].tasks[0]).toMatchObject({ status: 'done', evidence: 'https://ejemplo.dev/captura' });
    expect(screen.getByRole('button', { name: 'Empezar: Publicar la API' })).toBeInTheDocument();
  });

  it('when stuck, it creates a smaller task about a missing concept', async () => {
    const id = await savedPlan();
    cleanup();
    open(`/plan/${id}/today`);
    fireEvent.click(screen.getByRole('button', { name: 'Empezar: Predecir la demanda' }));
    fireEvent.click(screen.getByRole('button', { name: 'No puedo avanzar' }));
    fireEvent.click(screen.getByRole('button', { name: 'Primero entender ML' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Entender ML');
    expect(loadPlans()[0].tasks.map((t) => t.title)).toEqual(['Configurar la red', 'Publicar la API', 'Entender ML', 'Predecir la demanda']);
  });
});

describe('arriving from the landing', () => {
  it('one click there is enough: the plan is made, reviewed, and leads to the first task', async () => {
    reply(OK);
    open({ pathname: '/plan', state: { goal: 'una app de logística', start: true } });
    expect(within(screen.getByRole('list', { name: 'Primeros pasos' })).getByText('Describir el proyecto').closest('li')).toHaveAttribute('aria-current', 'step');
    const save = await screen.findByRole('button', { name: 'Guardar y ver la primera tarea' });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Revisar el plan', { selector: 'li' })).toHaveAttribute('aria-current', 'step');
    fireEvent.click(save);
    expect(await screen.findByRole('heading', { level: 1, name: loadPlans()[0].tasks[0].title })).toBeInTheDocument();
  });

  it('without a written project it waits, and the text that comes from the chat too', () => {
    reply(OK);
    open({ pathname: '/plan', state: { goal: '', start: true } });
    cleanup();
    open({ pathname: '/plan', state: { goal: 'una app de logística' } });
    expect(screen.getByLabelText('Proyecto a construir')).toHaveValue('una app de logística');
    expect(fetch).not.toHaveBeenCalled();
  });
});
