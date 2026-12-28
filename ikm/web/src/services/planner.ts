/** Client of /api/plan. It only sends the goal: what the person already knows stays
 * in this browser. */
import type { DraftTask, PlanTrace } from '../lib/plan';
import type { ChatConcept } from './api';

const PLAN_URL = `${import.meta.env.VITE_API_BASE ?? ''}/api/plan`;
const TIMEOUT_MS = 60_000;

export interface PlanDraft { tasks: DraftTask[]; gaps: string[]; trace?: PlanTrace }

/** Something the person can read and act on, with the concepts found if there were any. */
export class PlannerError extends Error {
  constructor(message: string, public concepts: ChatConcept[] = []) {
    super(message);
    this.name = 'PlannerError';
  }
}

const FAILED = 'No se pudo crear el plan. Se puede probar de nuevo en un momento.';
const LIMIT = 'Se alcanzó el límite de uso. Se puede probar de nuevo en unos minutos.';

function degradedMessage(reason: unknown): string {
  if (reason === 'rate_limited') return LIMIT;
  if (reason === 'no_llm') return 'El asistente que arma planes no está disponible en este servidor.';
  return FAILED;
}

export async function requestPlan(goal: string, signal?: AbortSignal): Promise<PlanDraft> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  let res: Response;
  let data: any;
  try {
    res = await fetch(PLAN_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ goal }),
      signal: signal && 'any' in AbortSignal ? AbortSignal.any([signal, timeout]) : signal ?? timeout,
    });
    data = await res.json();
  } catch {
    throw new PlannerError(FAILED);
  }
  if (res.status === 429) throw new PlannerError(LIMIT);
  if (!res.ok) throw new PlannerError(FAILED);
  if (data?.status === 'out_of_scope') {
    throw new PlannerError('Esto no parece un proyecto de IT. El mapa cubre software, datos, IA, redes, UX/UI y producto.');
  }
  if (data?.status !== 'ok' || !Array.isArray(data.tasks)) throw new PlannerError(degradedMessage(data?.degraded_reason), data?.concepts ?? []);
  return { tasks: data.tasks, gaps: data.gaps ?? [], trace: data.trace };
}
