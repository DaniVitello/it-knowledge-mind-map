import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const entry = (uid: string, title: string) => ({
  uid, title, slug: title.toLowerCase(), area_uid: 'backend',
  numero: null, marks_count: 0, sections_missing: [],
});

vi.mock('../lib/release', () => ({
  useRelease: () => ({
    byUid: new Map([
      ['c_1111111111', entry('c_1111111111', 'HTTP')],
      ['c_2222222222', entry('c_2222222222', 'TCP')],
    ]),
  }),
}));

import RelationCard from '../components/features/RelationCard';
import type { RelationRecord } from '../lib/types';

function relation(explanation: Record<string, unknown>): RelationRecord {
  return {
    uid: 'r_' + 'a'.repeat(64),
    source_uid: 'c_1111111111',
    target_uid: 'c_2222222222',
    type: 'untyped',
    type_basis: 'none',
    cross_area: false,
    explanation,
  } as unknown as RelationRecord;
}

const COMPLETA = relation({
  text: 'HTTP necesita el transporte confiable de TCP.',
  status: 'derived',
  evidence_chunk_ids: [],
  summary: 'HTTP necesita el transporte confiable de TCP.',
  core: 'HTTP garantiza formato y petición, pero no la entrega ordenada.',
  how: 'El cliente envía peticiones y cada segmento se entrega en orden.',
  when: 'Cuando una aplicación web transfiere páginas con sesión confiable.',
  clarify: 'TCP no interpreta el contenido: solo transporta los segmentos.',
  views: {
    source: { text: 'Desde HTTP todo son peticiones y respuestas.', evidence: [] },
    target: { text: 'Desde TCP todo son segmentos con confirmación.', evidence: [] },
  },
});

describe('RelationCard C4b: panel completo, compacto y fallback', () => {
  afterEach(cleanup);

  it('panel completo muestra por qué, cómo, cuándo, aclaración y ambas vistas', () => {
    render(<MemoryRouter><RelationCard relation={COMPLETA} /></MemoryRouter>);
    expect(screen.getByText('Por qué se conectan')).toBeInTheDocument();
    expect(screen.getByText('HTTP garantiza formato y petición, pero no la entrega ordenada.')).toBeInTheDocument();
    expect(screen.getByText('Cómo interactúan')).toBeInTheDocument();
    expect(screen.getByText('Cuándo aparecen juntos')).toBeInTheDocument();
    expect(screen.getByText('TCP no interpreta el contenido: solo transporta los segmentos.')).toBeInTheDocument();
    expect(screen.getByText('Desde HTTP')).toBeInTheDocument();
    expect(screen.getByText('Desde TCP')).toBeInTheDocument();
    expect(screen.getByText('Desde HTTP todo son peticiones y respuestas.')).toBeInTheDocument();
  });

  it('derived es solo una nota al pie, nunca un chip de contenido', () => {
    render(<MemoryRouter><RelationCard relation={COMPLETA} /></MemoryRouter>);
    expect(screen.queryByText('Borrador IA')).not.toBeInTheDocument();
    expect(screen.getByText('Explicación automática')).toBeInTheDocument();
  });

  it('compacto muestra el resumen', () => {
    render(<MemoryRouter><RelationCard relation={COMPLETA} compact /></MemoryRouter>);
    expect(screen.getByText('HTTP necesita el transporte confiable de TCP.')).toBeInTheDocument();
    expect(screen.queryByText('Por qué se conectan')).not.toBeInTheDocument();
  });

  it('sin campos nuevos cae al texto viejo y no rompe sin views', () => {
    const vieja = relation({
      text: 'HTTP usa TCP para entregar en orden.',
      status: 'stale',
      evidence_chunk_ids: [],
    });
    render(<MemoryRouter><RelationCard relation={vieja} /></MemoryRouter>);
    expect(screen.getByText('HTTP usa TCP para entregar en orden.')).toBeInTheDocument();
    expect(screen.getByText('Explicación posiblemente desactualizada')).toBeInTheDocument();
  });

  it('reviewed no muestra nota de procedencia', () => {
    const revisada = relation({
      text: 'Texto revisado.', status: 'reviewed', evidence_chunk_ids: [],
    });
    render(<MemoryRouter><RelationCard relation={revisada} /></MemoryRouter>);
    expect(screen.queryByText('Explicación automática')).not.toBeInTheDocument();
    expect(screen.getByText('Texto revisado.')).toBeInTheDocument();
  });
});
