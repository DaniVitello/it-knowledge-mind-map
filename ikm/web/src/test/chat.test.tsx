import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

vi.mock('../lib/release', () => ({ useRelease: () => ({ graph: { nodes: [], edges: [] }, bootstrap: { concepts: [] }, areas: [] }) }));
vi.mock('../components/GraphCanvas', () => ({ default: () => null }));
vi.mock('../hooks/useExploration', () => ({ useRecordView: () => {} }));
vi.mock('../hooks/useLearning', () => ({ useLearning: () => ({ prereqs: { before: new Map(), after: new Map(), rank: new Map() }, known: new Set() }) }));

import Chat from '../routes/Chat';
import Plans from '../routes/Plans';

const serve = (body: unknown) => vi.stubGlobal('fetch', vi.fn(async (url: string) =>
  new Response(JSON.stringify(String(url).endsWith('/health') ? { status: 'ok', llm_disponible: true } : body), { status: 200 })));
const TRACE = { route: 'concept', named: ['TCP'], method: 'embeddings', passages: 7, relations: 3, cited: 2, downgraded: 1 };

async function send(text: string) {
  render(
    <MemoryRouter initialEntries={['/chat']}>
      <Routes><Route path="chat" element={<Chat />} /><Route path="plan" element={<Plans />} /></Routes>
    </MemoryRouter>,
  );
  await screen.findByText(/Chat disponible/);
  fireEvent.change(screen.getByLabelText('Mensaje para el chat'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Enviar mensaje' }));
}

describe('Chat', () => {
  beforeEach(() => { sessionStorage.clear(); localStorage.clear(); Element.prototype.scrollIntoView = vi.fn(); });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('shows the answer, its concept pages and how it was made', async () => {
    serve({ blocks: [{ text: 'TCP ordena los datos.', basis: 'documented', sources: ['c_tcp#objetivo#0'] }], concepts: [{ uid: 'c_tcp', title: 'TCP', slug: 'tcp' }], degraded: false, trace: TRACE });
    await send('¿Qué es TCP?');
    expect(await screen.findByText('TCP ordena los datos.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'TCP' })).toHaveAttribute('href', '/kb/c/c_tcp/tcp');
    const how = screen.getByText('Cómo se armó esta respuesta').closest('details')!;
    expect(how).toHaveTextContent('7 pasajes');
    expect(how).toHaveTextContent('por significado');
    expect(how).toHaveTextContent('1 afirmación');
  });

  it('takes a project to the planner with the text already written', async () => {
    serve({ blocks: [{ text: 'Eso es un proyecto.', basis: 'general', sources: [] }], concepts: [], degraded: false, plan_goal: 'una app de logística', trace: { ...TRACE, route: 'plan' } });
    await send('una app de logística');
    fireEvent.click(await screen.findByRole('link', { name: 'Armar un plan con esto' }));
    expect(screen.getByLabelText('Proyecto a construir')).toHaveValue('una app de logística');
  });

  it('a fixed reply is not presented as knowledge of the model', async () => {
    serve({ blocks: [{ text: 'Este chat responde sobre el mapa.', basis: 'general', sources: [] }], concepts: [], degraded: false, trace: { ...TRACE, route: 'out_of_scope' } });
    await send('una torta');
    await screen.findByText('Este chat responde sobre el mapa.');
    expect(screen.queryByText('Conocimiento general del modelo')).toBeNull();
    expect(screen.queryByText('degradado')).toBeNull();
  });

  it('without a model it says so and still offers the pages', async () => {
    serve({ blocks: [], concepts: [{ uid: 'c_tcp', title: 'TCP', slug: 'tcp' }], degraded: true, degraded_reason: 'no_llm' });
    await send('¿Qué es TCP?');
    expect(await screen.findByText(/El modelo no está configurado/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'TCP' })).toBeInTheDocument();
  });
});
