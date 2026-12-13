import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

const entry = (uid: string, title: string, area_uid = 'backend') => ({
  uid, title, slug: title.toLowerCase(), area_uid,
  numero: null, marks_count: 0, sections_missing: [],
});

const area = (uid: string, name: string, order: number) => ({
  uid, name, order, color_token: '', count: 1, professional_roles: [],
});

const CONCEPTS = [entry('c_1111111111', 'HTTP'), entry('c_2222222222', 'TCP')];
const AREAS = [area('backend', 'Backend', 1), area('networking', 'Networking', 2)];

const COMPLETA = {
  uid: 'r_' + 'a'.repeat(64),
  source_uid: 'c_1111111111',
  target_uid: 'c_2222222222',
  type: 'depends_on',
  type_basis: 'none',
  cross_area: true,
  explanation: {
    text: 'HTTP necesita el transporte confiable de TCP.',
    status: 'derived',
    evidence_chunk_ids: ['chk_global_001'],
    summary: 'HTTP se apoya en TCP para entregar en orden.',
    core: 'HTTP define el formato; TCP garantiza la entrega.',
    how: 'Cada petición viaja en segmentos ordenados.',
    when: 'Cuando una app web transfiere páginas.',
    clarify: 'TCP no interpreta el contenido.',
    views: {
      source: { text: 'Desde HTTP todo son peticiones.', evidence: ['chk_source_001'] },
      target: { text: 'Desde TCP todo son segmentos.', evidence: ['chk_target_001'] },
    },
  },
};

const SIN_EXPLICACION = {
  ...COMPLETA,
  uid: 'r_' + 'b'.repeat(64),
  explanation: null,
};

const RELATIONS = [COMPLETA, SIN_EXPLICACION];

vi.mock('../lib/release', () => ({
  useRelease: () => ({
    byUid: new Map(CONCEPTS.map((c) => [c.uid, c])),
    areaByUid: new Map(AREAS.map((a) => [a.uid, a])),
  }),
  useRelations: () => ({ data: RELATIONS, isPending: false, isError: false, refetch: () => {} }),
}));

import RelationDetail from '../routes/RelationDetail';

function renderAt(uid: string) {
  return render(
    <MemoryRouter initialEntries={[`/kb/r/${uid}`]}>
      <Routes>
        <Route path="/kb/r/:uid" element={<RelationDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('RelationDetail: vista completa de una conexión', () => {
  afterEach(cleanup);

  it('explicación completa: h1 con ambos conceptos, bloques, perspectivas y evidencia', () => {
    renderAt(COMPLETA.uid);

    const h1 = screen.getByRole('heading', { level: 1 });
    expect(h1).toHaveTextContent('HTTP');
    expect(h1).toHaveTextContent('TCP');

    expect(screen.getByText('Por qué se conectan')).toBeInTheDocument();
    expect(screen.getByText('Cómo interactúan')).toBeInTheDocument();
    expect(screen.getByText('Cuándo aparecen juntos')).toBeInTheDocument();
    expect(screen.getByText('TCP no interpreta el contenido.')).toBeInTheDocument();

    expect(screen.getByText('Desde HTTP')).toBeInTheDocument();
    expect(screen.getByText('Desde TCP')).toBeInTheDocument();
    expect(screen.getByText('Desde HTTP todo son peticiones.')).toBeInTheDocument();
    expect(screen.getByText('Desde TCP todo son segmentos.')).toBeInTheDocument();

    expect(screen.getByText('chk_global_001')).toBeInTheDocument();
    expect(screen.getByText('chk_source_001')).toBeInTheDocument();
    expect(screen.getByText('chk_target_001')).toBeInTheDocument();

    expect(screen.getByText('Explicación automática')).toBeInTheDocument();
    expect(screen.getByText('cross-área')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Ver en el grafo/ }))
      .toHaveAttribute('href', '/graph?from=c_1111111111&to=c_2222222222');
  });

  it('sin explicación publicada muestra el estado honesto, no bloques vacíos', () => {
    renderAt(SIN_EXPLICACION.uid);

    expect(screen.getByText('Esta conexión no tiene explicación publicada.')).toBeInTheDocument();
    expect(screen.queryByText('Por qué se conectan')).not.toBeInTheDocument();
    expect(screen.queryByText('Evidencia')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Abrir HTTP' })).toBeInTheDocument();
  });

  it('uid inexistente cae en EmptyState', () => {
    renderAt('r_' + 'f'.repeat(64));

    expect(screen.getByText('Conexión no encontrada')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Explorar el grafo' })).toBeInTheDocument();
  });
});
