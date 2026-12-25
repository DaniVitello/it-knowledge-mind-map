/** Progreso de aprendizaje: vive en localStorage de este navegador, sin cuenta.
 * Repaso espaciado estilo Leitner: cada acierto aleja el próximo repaso. */

export interface ConceptProgress {
  status: 'learning' | 'known';
  /** Nivel de repaso: índice en INTERVALS. */
  box: number;
  /** Cuándo conviene repasarlo (epoch ms). */
  due: number;
  at: number;
}

export interface ProgressState {
  version: 1;
  concepts: Record<string, ConceptProgress>;
}

const KEY = 'ikm-progress';
const DAY = 86_400_000;
const INTERVALS = [1, 3, 7, 21, 60];
export const PASS = 0.8;

export const emptyProgress = (): ProgressState => ({ version: 1, concepts: {} });

const withConcept = (p: ProgressState, uid: string, c: ConceptProgress): ProgressState =>
  ({ version: 1, concepts: { ...p.concepts, [uid]: c } });

/** `score` 0..1 es la autoevaluación promedio del repaso. */
export function applyReview(p: ProgressState, uid: string, score: number, now = Date.now()): ProgressState {
  const pass = score >= PASS;
  const box = pass ? Math.min((p.concepts[uid]?.box ?? 0) + 1, INTERVALS.length - 1) : 0;
  return withConcept(p, uid, { status: pass ? 'known' : 'learning', box, due: now + INTERVALS[box] * DAY, at: now });
}

export function setKnown(p: ProgressState, uid: string, known: boolean, now = Date.now()): ProgressState {
  if (known) return withConcept(p, uid, { status: 'known', box: 1, due: now + INTERVALS[1] * DAY, at: now });
  const concepts = { ...p.concepts };
  delete concepts[uid];
  return { version: 1, concepts };
}

export function knownUids(p: ProgressState): Set<string> {
  return new Set(Object.keys(p.concepts).filter((u) => p.concepts[u].status === 'known'));
}

export function dueUids(p: ProgressState, now = Date.now()): string[] {
  return Object.keys(p.concepts).filter((u) => p.concepts[u].due <= now)
    .sort((a, b) => p.concepts[a].due - p.concepts[b].due || a.localeCompare(b));
}

function isConcept(c: unknown): c is ConceptProgress {
  const x = c as ConceptProgress | null;
  return Boolean(x) && (x!.status === 'known' || x!.status === 'learning')
    && [x!.box, x!.due, x!.at].every(Number.isFinite);
}

// --- Persistencia: una copia en memoria que comparten todos los componentes ---

let memory: ProgressState | null = null;
let raw: string | null = null;
const listeners = new Set<() => void>();

/** Devuelve la misma referencia mientras no cambie lo guardado (useSyncExternalStore). */
export function loadProgress(): ProgressState {
  let stored: string | null;
  try {
    stored = localStorage.getItem(KEY);
  } catch {
    return (memory ??= emptyProgress());
  }
  if (memory && stored === raw) return memory;
  raw = stored;
  try {
    const data = JSON.parse(stored ?? 'null');
    memory = data?.version === 1 && data.concepts && typeof data.concepts === 'object'
      ? { version: 1, concepts: Object.fromEntries(Object.entries(data.concepts).filter(([, c]) => isConcept(c))) as ProgressState['concepts'] }
      : emptyProgress();
  } catch {
    memory = emptyProgress();
  }
  return memory;
}

export function updateProgress(change: (p: ProgressState) => ProgressState): void {
  const next = change(loadProgress());
  const text = JSON.stringify(next);
  try {
    localStorage.setItem(KEY, text);
    raw = text;
  } catch { /* sin storage: el progreso dura lo que la pestaña */ }
  memory = next;
  listeners.forEach((l) => l());
}

export function subscribeProgress(listener: () => void): () => void {
  const onStorage = (e: StorageEvent) => { if (e.key === KEY || e.key === null) listener(); };
  listeners.add(listener);
  window.addEventListener('storage', onStorage);
  return () => { listeners.delete(listener); window.removeEventListener('storage', onStorage); };
}
