/** Colores del modo Obsidian por jerarquía: el nodo central (raíz) tiene su
 * color, los jefes de área otro, y los conceptos chicos el general (mono),
 * con override opcional por área para los conceptos de esa área (como los
 * grupos de Obsidian). Persiste en localStorage; la carga migra estados
 * guardados viejos (sin root/boss) rellenando los defaults de jerarquía. */
import { useCallback, useEffect, useState } from 'react';

const KEY = 'ikm-obsidian-colors-v2';

export interface ObsidianColors {
  /** Conceptos (los nodos chicos), salvo override por área. */
  mono: string;
  /** Nodo central gigante (Mercado IT). */
  root: string;
  /** Jefes de área (nodos intermedios). */
  boss: string;
  areas: Record<string, string>;
}

const DEFAULT: ObsidianColors = { mono: '#94a3b8', root: '#f97316', boss: '#38bdf8', areas: {} };

/** Normaliza un valor crudo (localStorage viejo o corrupto) a colores válidos. */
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
