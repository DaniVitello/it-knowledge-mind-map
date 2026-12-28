/** Client of the chat API (Layer 20b). The navigable site works without a backend;
 * the chat reports its state: available / degraded / unavailable.
 * It never makes up answers: if the backend is missing, it says so.
 */

export type ChatAvailability = 'disponible' | 'degradado' | 'no-disponible' | 'comprobando';

export type ProvenanceKind = 'documented' | 'general' | 'inferred';

export interface Provenance {
  kind: ProvenanceKind;
  chunkIds?: string[];
}

export interface ChatConcept { uid: string; title: string; slug: string }

/** How the answer was made. The fixed replies only carry the route. */
export interface ChatTrace {
  route: 'plan' | 'connections' | 'concept' | 'search' | 'out_of_scope';
  named?: string[];
  method?: string;
  passages?: number;
  relations?: number;
  cited?: number;
  downgraded?: number;
}

export interface ChatReply {
  text: string;
  /** Cited or related concept pages, to open them from the answer. */
  concepts: ChatConcept[];
  provenance: Provenance[];
  degraded: boolean;
  note?: string;
  /** The question is a project: this text opens the planner. */
  planGoal?: string;
  trace?: ChatTrace;
}

export interface ChatTurn {
  role: 'user' | 'assistant';
  text: string;
  provenance?: Provenance[];
  concepts?: ChatConcept[];
  degraded?: boolean;
  note?: string;
  planGoal?: string;
  trace?: ChatTrace;
}

const API_BASE = (import.meta.env.VITE_API_BASE ?? '') + '/api';
// The backend exposes /health at the root (without the /api prefix) and /api/chat with it.
const HEALTH_URL = (import.meta.env.VITE_API_BASE ?? '') + '/health';
const PROBE_TIMEOUT_MS = 2500;

async function fetchWithTimeout(url: string, ms: number, init?: RequestInit): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  // External cancellation (§6.3): if the caller passes a signal, aborting also cancels.
  const onExternalAbort = () => ctrl.abort();
  if (init?.signal) {
    if (init.signal.aborted) ctrl.abort();
    else init.signal.addEventListener('abort', onExternalAbort, { once: true });
  }
  try {
    return await fetch(url, { ...init, signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
    init?.signal?.removeEventListener('abort', onExternalAbort);
  }
}

/** Probes /health. Tells down (unavailable) apart from a stub without an LLM (degraded). */
export async function probeChatAvailability(): Promise<ChatAvailability> {
  try {
    const res = await fetchWithTimeout(HEALTH_URL, PROBE_TIMEOUT_MS);
    if (!res.ok) return 'no-disponible';
    const data = (await res.json()) as Record<string, unknown>;
    // The current backend is a stub: /health responds but the chat has no real LLM.
    const status = String(data.status ?? data.state ?? '').toLowerCase();
    if (status === 'degraded' || data.llm_disponible === false || data.llm === false || data.stub === true) return 'degradado';
    return 'disponible';
  } catch {
    return 'no-disponible';
  }
}

interface RawChatBlock {
  text?: string;
  basis?: string;
  sources?: string[];
}

interface RawChatResponse {
  reply?: string;
  text?: string;
  message?: string;
  response?: string;
  blocks?: RawChatBlock[];
  provenance?: { kind?: string; chunk_ids?: string[] }[];
  degraded?: boolean;
  degraded_reason?: string;
  concepts?: ChatConcept[];
  plan_goal?: string;
  trace?: ChatTrace;
}

function degradedNote(reason = ''): string {
  if (/rate_limit|budget|tpm/.test(reason)) return 'El modelo alcanzó su límite de uso. Probá de nuevo en unos minutos.';
  if (/no_llm|no_keys/.test(reason)) return 'El modelo no está configurado en este servidor.';
  return 'El modelo no respondió. Probá de nuevo en un momento.';
}

function basisToKind(basis: string): ProvenanceKind {
  const b = (basis || '').toLowerCase();
  if (b === 'documented' || b === 'quoted' || b === 'documental') return 'documented';
  if (b === 'inferred' || b === 'inferencia') return 'inferred';
  return 'general';
}

/** Sends a message to the orchestrator. An answer without provenance => general + notice.
 * `signal` allows cancelling the request from the UI (§6.3). */
export async function sendChat(message: string, history: ChatTurn[], signal?: AbortSignal): Promise<ChatReply> {
  const res = await fetchWithTimeout(`${API_BASE}/chat`, 60000, {
    method: 'POST',
    credentials: 'include',
    signal,
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({
      message,
      history: history.slice(-10).map((t) => ({ role: t.role, content: t.text })),
    }),
  });
  if (res.status === 401 || res.status === 403) {
    throw new ChatApiError('requiere-login', 'El chat requiere iniciar sesión.');
  }
  if (res.status === 429) {
    throw new ChatApiError('limite', 'Límite de consumo alcanzado. Probá más tarde.');
  }
  if (res.status === 422) {
    throw new ChatApiError('http', 'La pregunta es demasiado larga. Acortala a menos de 800 caracteres.');
  }
  if (!res.ok) {
    throw new ChatApiError('http', `El backend respondió HTTP ${res.status}.`);
  }
  const data = (await res.json()) as RawChatResponse;
  const concepts = data.concepts ?? [];
  if (data.degraded) {
    const passages = (data.blocks ?? []).map((b) => b.text ?? '').filter(Boolean).join('\n\n');
    return {
      text: passages || (concepts.length
        ? 'No pude generar una respuesta ahora, pero estas fichas del mapa tratan el tema.'
        : 'No pude generar una respuesta ahora.'),
      concepts, provenance: passages ? [{ kind: 'documented' }] : [], degraded: true, note: degradedNote(data.degraded_reason),
    };
  }
  if (data.trace?.route === 'plan' || data.trace?.route === 'out_of_scope') {
    // Fixed text of the site: it is neither the notes nor the model speaking.
    return { text: data.blocks?.[0]?.text ?? '', concepts, provenance: [], degraded: false, planGoal: data.plan_goal, trace: data.trace };
  }
  let text: string;
  let provenance: Provenance[];

  if (Array.isArray(data.blocks)) {
    // Actual shape of the orchestrator: blocks with text + basis + sources.
    text = data.blocks.map((b) => b.text ?? '').filter(Boolean).join('\n\n');
    const kinds = new Set<ProvenanceKind>();
    const chunkIds: string[] = [];
    for (const b of data.blocks) {
      kinds.add(basisToKind(b.basis ?? ''));
      for (const s of b.sources ?? []) chunkIds.push(s);
    }
    provenance = [...kinds].map((kind) => ({
      kind,
      chunkIds: kind === 'documented' && chunkIds.length ? chunkIds : undefined,
    }));
  } else {
    text = data.reply ?? data.text ?? data.message ?? data.response ?? '';
    provenance = (data.provenance ?? [])
      .filter((p) => p.kind === 'documented' || p.kind === 'general' || p.kind === 'inferred')
      .map((p) => ({ kind: p.kind as ProvenanceKind, chunkIds: p.chunk_ids }));
  }

  if (provenance.length === 0) {
    return {
      text,
      concepts,
      provenance: [{ kind: 'general' }],
      degraded: true,
      note: 'Respuesta sin etiquetas de procedencia: el backend de chat aún está en desarrollo.',
    };
  }
  return { text, concepts, provenance, degraded: false, trace: data.trace };
}

export class ChatApiError extends Error {
  constructor(public code: 'requiere-login' | 'limite' | 'http' | 'red', message: string) {
    super(message);
    this.name = 'ChatApiError';
  }
}

export const PROVENANCE_LABELS: Record<ProvenanceKind, string> = {
  documented: 'Documentado en el mapa',
  general: 'Conocimiento general del modelo',
  inferred: 'Inferencia (no almacenada)',
};