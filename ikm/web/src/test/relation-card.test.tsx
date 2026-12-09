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

function relation(status: string): RelationRecord {
  return {
    uid: 'r_' + 'a'.repeat(64),
    source_uid: 'c_1111111111',
    target_uid: 'c_2222222222',
    type: 'untyped',
    type_basis: 'none',
    cross_area: false,
    explanation: { text: 'HTTP usa TCP para entregar en orden.', status, evidence_chunk_ids: [] },
  } as unknown as RelationRecord;
}

describe('RelationCard: chips de procedencia (§4.5)', () => {
  afterEach(cleanup);

  it('derived muestra el chip Borrador IA y el texto', () => {
    render(<MemoryRouter><RelationCard relation={relation('derived')} /></MemoryRouter>);
    expect(screen.getByText('Borrador IA')).toBeInTheDocument();
    expect(screen.getByText('HTTP usa TCP para entregar en orden.')).toBeInTheDocument();
  });

  it('stale muestra el chip Desactualizado', () => {
    render(<MemoryRouter><RelationCard relation={relation('stale')} /></MemoryRouter>);
    expect(screen.getByText('Desactualizado')).toBeInTheDocument();
  });

  it('reviewed no muestra chip (confiable) y el texto sigue visible', () => {
    render(<MemoryRouter><RelationCard relation={relation('reviewed')} /></MemoryRouter>);
    expect(screen.queryByText('Borrador IA')).not.toBeInTheDocument();
    expect(screen.queryByText('Desactualizado')).not.toBeInTheDocument();
    expect(screen.getByText('HTTP usa TCP para entregar en orden.')).toBeInTheDocument();
  });
});
