/** Saved project plans: they live in this browser's localStorage, without an account.
 * Adding a plan never replaces a saved one. */
import type { Plan, PlanTask } from '../lib/plan';

const KEY = 'ikm-plans';

const isText = (x: unknown): x is string => typeof x === 'string';
const areTexts = (x: unknown): x is string[] => Array.isArray(x) && x.every(isText);

function isTask(x: unknown): x is PlanTask {
  const t = x as PlanTask | null;
  return Boolean(t) && [t!.id, t!.title, t!.doneWhen, t!.why].every(isText)
    && areTexts(t!.concepts) && areTexts(t!.needs) && ['todo', 'doing', 'done'].includes(t!.status);
}

function isPlan(x: unknown): x is Plan {
  const p = x as Plan | null;
  return Boolean(p) && isText(p!.id) && isText(p!.goal) && Number.isFinite(p!.createdAt)
    && areTexts(p!.gaps) && Array.isArray(p!.tasks) && p!.tasks.every(isTask);
}

function parse(text: string | null): Plan[] {
  try {
    const data = JSON.parse(text ?? 'null');
    return data?.version === 1 && Array.isArray(data.plans) ? data.plans.filter(isPlan) : [];
  } catch {
    return [];
  }
}

let memory: Plan[] = [];
let raw: string | null = null;
const listeners = new Set<() => void>();

/** Returns the same reference while what is saved does not change (useSyncExternalStore). */
export function loadPlans(): Plan[] {
  try {
    const stored = localStorage.getItem(KEY);
    if (stored !== raw) {
      raw = stored;
      memory = parse(stored);
    }
  } catch { /* no storage: plans last as long as the tab */ }
  return memory;
}

function save(plans: Plan[]): void {
  const text = JSON.stringify({ version: 1, plans });
  try {
    localStorage.setItem(KEY, text);
    raw = text;
  } catch { /* no storage: plans last as long as the tab */ }
  memory = plans;
  listeners.forEach((l) => l());
}

export function addPlan(plan: Plan): void {
  const plans = loadPlans();
  if (!plans.some((p) => p.id === plan.id)) save([plan, ...plans]);
}

export function updatePlan(id: string, change: (p: Plan) => Plan): void {
  save(loadPlans().map((p) => (p.id === id ? change(p) : p)));
}

export function removePlan(id: string): void {
  save(loadPlans().filter((p) => p.id !== id));
}

export function subscribePlans(listener: () => void): () => void {
  const onStorage = (e: StorageEvent) => { if (e.key === KEY || e.key === null) listener(); };
  listeners.add(listener);
  window.addEventListener('storage', onStorage);
  return () => { listeners.delete(listener); window.removeEventListener('storage', onStorage); };
}
