import { readFileSync } from 'node:fs';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Knowledge } from '../lib/knowledge';
import { GAP_LABELS } from '../lib/knowledge';

const { state } = vi.hoisted(() => ({ state: { query: {} as { data?: unknown; isError?: boolean } } }));
vi.mock('../lib/release', () => {
  const c = (uid: string, title: string, area_uid: string) => ({ uid, title, slug: uid, area_uid });
  const concepts = [c('c_a', 'HTTP', 'backend'), c('c_b', 'Caché', 'backend'), c('c_c', 'DNS', 'networking')];
  const areas = [{ uid: 'backend', name: 'Backend' }, { uid: 'networking', name: 'Redes' }];
  return {
    useKnowledge: () => state.query,
    useRelease: () => ({
      byUid: new Map(concepts.map((x) => [x.uid, x])),
      byArea: new Map(areas.map((a) => [a.uid, concepts.filter((x) => x.area_uid === a.uid)])),
      areaByUid: new Map(areas.map((a) => [a.uid, a])),
    }),
  };
});

import Status from '../routes/Status';

const DATA: Knowledge = {
  schema_version: 1,
  gaps: { c_a: ['fuentes'], c_c: ['sin_verificar', 'fuentes'] },
  missing: [{ title: 'SEO', area_uid: 'networking', ideas: [], mentioned_by: [] }],
  by_area: [{ uid: 'backend', concepts: 2, with_sources: 1, complete: 1 }, { uid: 'networking', concepts: 1, with_sources: 0, complete: 0 }],
};
const open = () => render(<MemoryRouter><Status /></MemoryRouter>);

describe('Map status', () => {
  afterEach(cleanup);

  it('says how many notes cite sources, what comes next and what is urgent', () => {
    state.query = { data: DATA };
    open();
    expect(screen.getByText(/1 de 3 notas citan fuentes/)).toBeInTheDocument();
    expect(screen.getByText('SEO')).toBeInTheDocument();
    const pendingItems = () => within(screen.getByRole('list', { name: 'Notas por completar' })).getAllByRole('listitem').map((x) => x.textContent);
    expect(pendingItems()).toEqual(['DNSafirmaciones sin verificar · sin fuentes']);
    fireEvent.change(screen.getByLabelText('Área'), { target: { value: 'backend' } });
    expect(pendingItems()).toEqual(['HTTPsin fuentes']);
  });

  it('does not make up a status if the release lacks the measurement', () => {
    state.query = { isError: true };
    open();
    expect(screen.getByText('Estado no disponible')).toBeInTheDocument();
  });

  it('the published release covers every note and only uses named gaps', () => {
    const read = (f: string) => JSON.parse(readFileSync(`public/release/${f}`, 'utf-8'));
    const k = read('knowledge.json') as Knowledge;
    expect(k.by_area.reduce((n, a) => n + a.concepts, 0)).toBe(read('release.json').concepts.length);
    expect(Object.values(k.gaps).flat().filter((g) => !GAP_LABELS[g])).toEqual([]);
  });
});
