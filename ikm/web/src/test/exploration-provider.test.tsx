/** A view recorded before loading finishes must not overwrite the saved history. */
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ExplorationState } from '../state/exploration';

const io = vi.hoisted(() => ({ load: null as any, saved: [] as any[] }));
vi.mock('../state/exploration', async (orig) => ({
  ...(await orig<typeof import('../state/exploration')>()),
  loadExploration: () => new Promise((r) => { io.load = r; }),
  saveExploration: async (s: unknown) => { io.saved.push(s); },
  clearExploration: async () => { io.saved.push({ version: 1, history: [] }); },
}));
vi.mock('../lib/release', () => {
  const data = { bootstrap: { concepts: [] }, areas: [{ uid: 'backend' }, { uid: 'frontend' }] };
  return { useRelease: () => data };
});
import { ExplorationProvider, useExploration, useRecordView } from '../hooks/useExploration';

function Page() {
  useRecordView({ type: 'area', area: 'backend', origin: 'manual' }, 'Backend');
  const { state, clear } = useExploration();
  return <button onClick={clear}>{state.history.map((h) => h.label).join(',')}</button>;
}
const saved: ExplorationState = { version: 1, history: [{ id: 'e1', view: { type: 'area', area: 'frontend', origin: 'manual' }, label: 'Frontend', at: 1 }] };

describe('ExplorationProvider', () => {
  afterEach(cleanup);
  beforeEach(() => { io.saved.length = 0; });

  it('on reload it keeps what is saved and adds the current view', async () => {
    render(<ExplorationProvider><Page /></ExplorationProvider>);
    expect(io.saved).toHaveLength(0);
    await act(async () => { io.load(saved); });
    expect(screen.getByRole('button')).toHaveTextContent('Frontend,Backend');
    expect(io.saved[io.saved.length - 1].history.map((h: any) => h.label)).toEqual(['Frontend', 'Backend']);
  });

  it('clearing before loading finishes does not bring the history back', async () => {
    render(<ExplorationProvider><Page /></ExplorationProvider>);
    await act(async () => { screen.getByRole('button').click(); });
    await act(async () => { io.load(saved); });
    expect(screen.getByRole('button')).toHaveTextContent('');
  });
});
