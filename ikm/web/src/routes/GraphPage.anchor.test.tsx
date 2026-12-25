/**
 * Mobile UX regression: closing the panel (✕, background or back) must NOT lose the
 * anchor node. The renderer keeps receiving selectedUid and the anchor chip allows
 * reopening the detail or removing it explicitly.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';

const NODES = [
  { uid: 'tcp', title: 'TCP', slug: 'tcp', area_uid: 'networking', grado: 1, x: 0, y: 0 },
  { uid: 'ip', title: 'IP', slug: 'ip', area_uid: 'networking', grado: 1, x: 10, y: 10 },
];
const EDGES = [{ uid: 'e1', source: 'tcp', target: 'ip', type: 'untyped', cross_area: false, has_explanation: false }];
const ENTRIES = NODES.map((n) => ({ uid: n.uid, title: n.title, slug: n.slug, area_uid: n.area_uid, area_name: 'Networking' }));
const AREAS = [{ uid: 'networking', name: 'Networking', order: 1, count: 2 }];

vi.mock('../lib/release', () => ({
  useRelease: () => ({
    graph: { nodes: NODES, edges: EDGES },
    byUid: new Map(ENTRIES.map((e) => [e.uid, e])),
    areaByUid: new Map(AREAS.map((a) => [a.uid, a])),
    areas: AREAS,
    bootstrap: { concepts: ENTRIES, manifest: { counts: { concepts: 2, relations: 1, areas: 1 } } },
  }),
  useRelations: () => ({ data: [] }),
}));

vi.mock('../hooks/useExploration', () => ({ useRecordView: () => {} }));

async function mockCanvasFactory() {
  const React = await import('react');
  const Mock = React.forwardRef((props: Record<string, unknown>) => {
    const p = props as { selectedUid?: string | null; onSelect?: (u: string | null) => void; onEdgeSelect?: (e: string) => void };
    return React.createElement('div', null,
      React.createElement('span', { 'data-testid': 'selected-uid' }, p.selectedUid ?? ''),
      React.createElement('button', { onClick: () => p.onSelect?.('tcp') }, 'tocar-tcp'),
      React.createElement('button', { onClick: () => p.onSelect?.(null) }, 'tocar-fondo'),
      React.createElement('button', { onClick: () => p.onEdgeSelect?.('e1') }, 'tocar-arista'),
    );
  });
  Mock.displayName = 'MockCanvas';
  return { default: Mock };
}

vi.mock('../components/GraphCanvas', mockCanvasFactory);
vi.mock('../components/features/Graph3D', mockCanvasFactory);

import GraphPage from './GraphPage';

function Url() {
  return <span data-testid="url">{useLocation().search}</span>;
}

function renderGraph(url = '/graph?view=2d') {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/graph" element={<><GraphPage /><Url /></>} />
        <Route path="/graph/view/:uid" element={<GraphPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('GraphPage: persistent anchor', () => {
  afterEach(cleanup);

  it('closing the panel keeps the anchor in the renderer and the chip allows reopening or removing it', () => {
    renderGraph();
    expect(screen.queryByLabelText('Detalle de la selección')).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('tocar-tcp'));
    expect(screen.getByLabelText('Detalle de la selección')).toBeInTheDocument();
    expect(screen.getByTestId('selected-uid')).toHaveTextContent('tcp');

    // Close with ✕: the panel goes away, the anchor stays.
    fireEvent.click(screen.getByLabelText('Cerrar panel conservando el ancla'));
    expect(screen.queryByLabelText('Detalle de la selección')).not.toBeInTheDocument();
    expect(screen.getByTestId('selected-uid')).toHaveTextContent('tcp');
    expect(screen.getByLabelText('Reabrir el detalle de TCP')).toBeInTheDocument();

    // Reopen from the chip.
    fireEvent.click(screen.getByLabelText('Reabrir el detalle de TCP'));
    expect(screen.getByLabelText('Detalle de la selección')).toBeInTheDocument();

    // Tapping the background closes without losing the anchor.
    fireEvent.click(screen.getByText('tocar-fondo'));
    expect(screen.queryByLabelText('Detalle de la selección')).not.toBeInTheDocument();
    expect(screen.getByTestId('selected-uid')).toHaveTextContent('tcp');

    // Removing the anchor is explicit.
    fireEvent.click(screen.getByLabelText('Quitar el ancla'));
    expect(screen.getByTestId('selected-uid')).toHaveTextContent('');
    expect(screen.queryByLabelText('Reabrir el detalle de TCP')).not.toBeInTheDocument();
  });

  it('removing the anchor of a path clears source and target from the URL', () => {
    renderGraph('/graph?view=2d&from=tcp&to=ip');
    fireEvent.click(screen.getByLabelText('Cerrar panel conservando el ancla'));
    fireEvent.click(screen.getByLabelText('Quitar el ancla'));
    expect(screen.getByTestId('url')).toHaveTextContent('?view=2d');
    expect(screen.getByTestId('url').textContent).not.toMatch(/from|to=/);
  });

  it('turning off "Camino más corto" also clears both ends', () => {
    renderGraph('/graph?view=2d&from=tcp&to=ip&path=1');
    fireEvent.click(screen.getByRole('button', { name: /Camino más corto/ }));
    expect(screen.getByTestId('url').textContent).not.toMatch(/from|to=/);
  });
});
