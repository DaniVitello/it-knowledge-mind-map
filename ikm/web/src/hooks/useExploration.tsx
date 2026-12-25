/** Exploration context: versioned history in IndexedDB (§15.4).
 * record() is idempotent for identical consecutive views.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  appendView, emptyState, loadExploration, pruneUnknown, saveExploration, clearExploration,
  type ExplorationState, type ExplorationView, type ExplorationEntry,
} from '../state/exploration';
import { useRelease } from '../lib/release';

interface ExplorationCtx {
  state: ExplorationState;
  recent: ExplorationEntry[];
  record: (view: ExplorationView, label: string) => void;
  clear: () => void;
  prunedNotice: number;
}

const Ctx = createContext<ExplorationCtx | null>(null);

export function ExplorationProvider({ children }: { children: ReactNode }) {
  const { bootstrap, areas } = useRelease();
  const [state, setState] = useState<ExplorationState>(emptyState);
  const [prunedNotice, setPrunedNotice] = useState(0);
  const loaded = useRef(false);
  const current = useRef(state);
  // Views recorded before IndexedDB is read: they are added to what is saved, they do not overwrite it.
  const pending = useRef<Array<{ view: ExplorationView; label: string; at: number }>>([]);

  const commit = useCallback((next: ExplorationState, persist = true) => {
    current.current = next;
    setState(next);
    if (persist) void saveExploration(next);
  }, []);

  useEffect(() => {
    let alive = true;
    loadExploration().then((raw) => {
      if (!alive || loaded.current) return;
      const knownUids = new Set(bootstrap.concepts.map((c) => c.uid));
      const knownAreas = new Set(areas.map((a) => a.uid));
      const { state: pruned, removed } = pruneUnknown(raw, knownUids, knownAreas);
      loaded.current = true;
      const next = pending.current.reduce((s, p) => appendView(s, p.view, p.label, p.at), pruned);
      pending.current = [];
      if (removed > 0) setPrunedNotice(removed);
      commit(next, next !== raw && (removed > 0 || next !== pruned));
    });
    return () => { alive = false; };
  }, [bootstrap, areas, commit]);

  const record = useCallback((view: ExplorationView, label: string) => {
    if (!loaded.current) {
      pending.current.push({ view, label, at: Date.now() });
      return;
    }
    const next = appendView(current.current, view, label);
    if (next !== current.current) commit(next);
  }, [commit]);

  const clear = useCallback(() => {
    loaded.current = true;
    pending.current = [];
    commit(emptyState(), false);
    void clearExploration();
  }, [commit]);

  const value = useMemo<ExplorationCtx>(() => ({
    state,
    recent: [...state.history].reverse().slice(0, 8),
    record,
    clear,
    prunedNotice,
  }), [state, record, clear, prunedNotice]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useExploration(): ExplorationCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useExploration requiere <ExplorationProvider>');
  return ctx;
}

/** Records a view on mount or focus change (once per combination). */
export function useRecordView(view: ExplorationView | null, label: string) {
  const { record } = useExploration();
  const key = view ? JSON.stringify(view) : '';
  useEffect(() => {
    if (view && label) record(view, label);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, label]);
}
