/** Obsidian mode colors by hierarchy: the central node (root) has its color, the
 * area heads another, and the small concepts the general one (mono), with an
 * optional override per area for that area's concepts (like Obsidian's groups).
 * Persists in localStorage; loading migrates old saved states (without root/boss)
 * by filling in the hierarchy defaults. */
import { useCallback, useEffect, useState } from 'react';

const KEY = 'ikm-obsidian-colors-v2';

export interface ObsidianColors {
  /** Concepts (the small nodes), unless overridden per area. */
  mono: string;
  /** Giant central node (Mercado IT). */
  root: string;
  /** Area heads (intermediate nodes). */
  boss: string;
  areas: Record<string, string>;
}

const DEFAULT: ObsidianColors = { mono: '#94a3b8', root: '#f97316', boss: '#38bdf8', areas: {} };

/** Normalizes a raw value (old or corrupt localStorage) into valid colors. */
export function normalizeObsidianColors(p: unknown): ObsidianColors {
  const o = (p && typeof p === 'object' ? p : {}) as Record<string, unknown>;
  return {
    mono: typeof o.mono === 'string' ? o.mono : DEFAULT.mono,
    root: typeof o.root === 'string' ? o.root : DEFAULT.root,
    boss: typeof o.boss === 'string' ? o.boss : DEFAULT.boss,
    areas: o.areas && typeof o.areas === 'object' && !Array.isArray(o.areas) ? (o.areas as Record<string, string>) : {},
  };
}

function load(): ObsidianColors {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return normalizeObsidianColors(JSON.parse(raw));
  } catch { /* ignore */ }
  return { ...DEFAULT, areas: {} };
}

export function useObsidianColors() {
  const [colors, setColors] = useState<ObsidianColors>(load);
  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify(colors)); } catch { /* ignore */ }
  }, [colors]);
  const setMono = useCallback((c: string) => setColors((s) => ({ ...s, mono: c })), []);
  const setRoot = useCallback((c: string) => setColors((s) => ({ ...s, root: c })), []);
  const setBoss = useCallback((c: string) => setColors((s) => ({ ...s, boss: c })), []);
  const setArea = useCallback((uid: string, c: string | null) => setColors((s) => {
    const areas = { ...s.areas };
    if (c) areas[uid] = c; else delete areas[uid];
    return { ...s, areas };
  }), []);
  const reset = useCallback(() => setColors({ ...DEFAULT, areas: {} }), []);
  return { colors, setMono, setRoot, setBoss, setArea, reset };
}
