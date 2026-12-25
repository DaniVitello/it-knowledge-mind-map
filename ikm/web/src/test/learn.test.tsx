import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

const { release } = vi.hoisted(() => {
  const concept = (uid: string, title: string, aliases: string[] = []) => ({
    uid, title, slug: uid, area_uid: 'networking', numero: null, marks_count: 0, sections_missing: [], aliases,
  });
  const concepts = [concept('c_ip', 'IP'), concept('c_tcp', 'TCP'), concept('c_http', 'HTTP', ['protocolo de la web'])];
  const area = { uid: 'networking', name: 'Networking', order: 1, color_token: 'x', count: 3, professional_roles: [] };
  const edge = (source: string, target: string) => ({ uid: source + target, source, target, type: 'prerequisite', cross_area: false, has_explanation: true });
  return { release: {
    bootstrap: { concepts }, areas: [area], areaByUid: new Map([['networking', area]]), byArea: new Map([['networking', concepts]]),
    byUid: new Map(concepts.map((c) => [c.uid, c])),
    graph: { nodes: concepts.map((c) => ({ ...c, grado: 1, x: 0, y: 0 })), edges: [edge('c_ip', 'c_tcp'), edge('c_tcp', 'c_http')] },
  } };
});
vi.mock('../lib/release', () => ({ useRelease: () => release }));

import Quiz from '../components/features/Quiz';
import Learn from '../routes/Learn';
import { loadProgress } from '../state/progress';

const open = (url: string) => render(
  <MemoryRouter initialEntries={[url]}>
    <Routes><Route path="learn" element={<Learn />} /><Route path="learn/:uid" element={<Learn />} /></Routes>
  </MemoryRouter>,
);

describe('Aprender', () => {
  beforeEach(() => localStorage.clear());
  afterEach(cleanup);

  it('busca un objetivo por su alias y lleva a su ruta', () => {
    open('/learn');
    fireEvent.change(screen.getByLabelText('¿Qué hay que aprender?'), { target: { value: 'la web' } });
    fireEvent.click(within(screen.getByRole('list', { name: 'Objetivos posibles' })).getByRole('link', { name: /HTTP/ }));
    const steps = within(screen.getByRole('list', { name: 'Pasos hasta HTTP' })).getAllByRole('listitem');
    expect(steps.map((li) => within(li).getByRole('link').textContent)).toEqual([
      expect.stringContaining('IP'), expect.stringContaining('TCP'), expect.stringContaining('HTTP'),
    ]);
  });

  it('marcar un paso avanza el siguiente y queda guardado', () => {
    open('/learn/c_http');
    fireEvent.click(screen.getByRole('button', { name: 'Ya sé IP' }));
    expect(screen.getByText('Siguiente paso').closest('li')).toHaveTextContent('TCP');
    expect(screen.getByText(/1 de 3 conceptos sabidos/)).toBeInTheDocument();
    expect(loadProgress().concepts.c_ip.status).toBe('known');
  });

  it('los próximos pasos dependen de lo sabido', () => {
    localStorage.setItem('ikm-progress', JSON.stringify({ version: 1, concepts: { c_ip: { status: 'known', box: 1, due: Date.now() + 1e9, at: 1 } } }));
    open('/learn');
    const region = screen.getByRole('region', { name: 'Próximos pasos' });
    expect(within(region).getByRole('link', { name: /TCP/ })).toBeInTheDocument();
    expect(within(region).queryByRole('link', { name: /HTTP/ })).toBeNull();
    expect(screen.getByRole('progressbar', { name: 'Networking' })).toHaveAttribute('aria-valuenow', '1');
  });
});

describe('Quiz', () => {
  beforeEach(() => localStorage.clear());
  afterEach(cleanup);

  it('muestra la pista de la ficha y guarda el resultado al terminar', () => {
    render(<MemoryRouter><Quiz uid="c_tcp" questions={['¿Qué ordena TCP?', '¿Qué es un puerto?']} sections={{ detalles: 'TCP ordena los segmentos.' }} /></MemoryRouter>);
    fireEvent.click(screen.getByRole('button', { name: 'Ver pista en la ficha' }));
    expect(screen.getByText('TCP ordena los segmentos.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'La sabía' }));
    expect(loadProgress().concepts).toEqual({});
    fireEvent.click(screen.getByRole('button', { name: 'No la sabía' }));
    expect(screen.getByRole('status')).toHaveTextContent('¿Qué es un puerto?');
    expect(loadProgress().concepts.c_tcp.status).toBe('learning');
  });
});
