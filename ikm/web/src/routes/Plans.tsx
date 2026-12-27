/** /plan — from a goal to a draft that the person reviews before saving. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Trash2 } from 'lucide-react';
import { ConceptCheck, Gaps, HowItWasMade } from '../components/features/PlanParts';
import { Spinner } from '../components/ui';
import { useLearning } from '../hooks/useLearning';
import { usePlans } from '../hooks/usePlans';
import { buildPlan, type Plan } from '../lib/plan';
import { PlannerError, requestPlan, type PlanDraft } from '../services/planner';
import { addPlan } from '../state/plans';

const EXAMPLES = [
  'Una app que ordene las entregas de una empresa de logística con IA',
  'Un chat que responda preguntas sobre mis apuntes',
  'Una tienda online con pagos y panel de administración',
];

function Draft({ plan, onRemove, onSave, onDiscard }: {
  plan: Plan; onRemove: (id: string) => void; onSave: () => void; onDiscard: () => void;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  const concepts = [...new Set(plan.tasks.flatMap((t) => t.concepts))];
  return (
    <>
      <h1 ref={title} tabIndex={-1} className="text-2xl font-bold mb-1 outline-none">Revisar el plan</h1>
      <p className="text-sm text-muted mb-6">Es un borrador para: «{plan.goal}». Todavía no se guardó.</p>

      <ol className="space-y-2 mb-8" aria-label="Tareas">
        {plan.tasks.map((t, i) => (
          <li key={t.id} className="panel p-4 flex gap-3">
            <span className="text-xs text-faint tabular-nums w-5 pt-0.5 shrink-0">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-semibold">{t.title}</h2>
              <p className="text-sm text-muted mt-1">{t.why}</p>
              <p className="text-xs text-faint mt-1.5">Lista cuando: {t.doneWhen}</p>
            </div>
            <button type="button" className="btn-ghost !p-2 self-start shrink-0" aria-label={`Quitar ${t.title}`}
              disabled={plan.tasks.length === 1} onClick={() => onRemove(t.id)}>
              <Trash2 className="h-4 w-4" aria-hidden />
            </button>
          </li>
        ))}
      </ol>

      <section aria-labelledby="known" className="mb-8">
        <h2 id="known" className="text-lg font-semibold mb-1">Conceptos ya conocidos</h2>
        <p className="text-xs text-faint mb-3">Lo marcado no vuelve a aparecer como pendiente. Queda solo en este navegador.</p>
        <div className="grid gap-2 sm:grid-cols-2">{concepts.map((u) => <ConceptCheck key={u} uid={u} linked={false} />)}</div>
      </section>

      <div className="space-y-3 mb-8"><Gaps gaps={plan.gaps} /><HowItWasMade trace={plan.trace} /></div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-primary" onClick={onSave}>Guardar plan</button>
        <button type="button" className="btn-ghost" onClick={onDiscard}>Descartar</button>
      </div>
    </>
  );
}

function PlanList({ plans }: { plans: Plan[] }) {
  if (!plans.length) return null;
  return (
    <section aria-labelledby="saved" className="mt-10">
      <h2 id="saved" className="text-lg font-semibold mb-3">Mis planes</h2>
      <ul className="space-y-2">
        {plans.map((p) => (
          <li key={p.id}>
            <Link to={`/plan/${p.id}`} className="panel flex items-center gap-3 px-4 py-3 hover:border-line transition-colors">
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium truncate">{p.goal}</span>
                <span className="block text-xs text-faint">{p.tasks.filter((t) => t.status === 'done').length} de {p.tasks.length} tareas terminadas</span>
              </span>
              <ArrowRight className="h-4 w-4 text-faint shrink-0" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Plans() {
  const plans = usePlans();
  const { prereqs } = useLearning();
  const navigate = useNavigate();
  // The chat and the landing can bring the text already written; it is never sent on its own.
  const { state } = useLocation();
  const [goal, setGoal] = useState<string>(typeof state?.goal === 'string' ? state.goal : '');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<PlannerError | null>(null);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  const plan = useMemo(() => {
    if (!draft) return null;
    const now = Date.now();
    return { ...buildPlan({ id: now.toString(36), goal: goal.trim(), drafts: draft.tasks, gaps: draft.gaps, prereqs, now }), trace: draft.trace };
  }, [draft, goal, prereqs]);

  const submit = async () => {
    if (!goal.trim() || loading) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError(null);
    try {
      setDraft(await requestPlan(goal.trim(), controller.signal));
    } catch (e) {
      if (!controller.signal.aborted) setError(e as PlannerError);
    } finally {
      setLoading(false);
    }
  };

  if (plan) {
    return (
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8">
        <Draft
          plan={plan}
          onRemove={(id) => {
            const removed = plan.tasks.find((t) => t.id === id)!;
            setDraft((d) => d && { ...d, tasks: d.tasks.filter((t) => t.title !== removed.title) });
          }}
          onSave={() => { addPlan(plan); navigate(`/plan/${plan.id}`); }}
          onDiscard={() => setDraft(null)}
        />
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8">
      <h1 className="text-2xl font-bold mb-1">De un proyecto a un plan</h1>
      <p className="text-sm text-muted mb-6">
        Se describe el proyecto y el mapa responde con tareas en orden y los conceptos que pide cada una.
      </p>
      <form onSubmit={(e) => { e.preventDefault(); void submit(); }}>
        <label htmlFor="project" className="block text-sm font-semibold mb-2">Proyecto a construir</label>
        <textarea id="project" className="input min-h-28 resize-y" maxLength={800} value={goal} disabled={loading}
          onChange={(e) => setGoal(e.target.value)} placeholder={EXAMPLES[0]} aria-describedby="project-privacy" />
        <p id="project-privacy" className="text-xs text-faint mt-2">
          Este texto se envía a servicios de IA para armar el plan. <Link to="/privacy" className="underline underline-offset-2 hover:text-ink">Privacidad</Link>
        </p>
        <div className="flex flex-wrap items-center gap-2 mt-4">
          <button type="submit" className="btn-primary disabled:opacity-40" disabled={!goal.trim() || loading}>
            {loading ? <><Spinner className="h-4 w-4" /> Armando el plan…</> : 'Crear plan'}
          </button>
          {loading && <button type="button" className="btn-ghost" onClick={() => request.current?.abort()}>Cancelar</button>}
        </div>
        <p role="status" className="text-xs text-faint mt-2 min-h-4">{loading ? 'Puede tardar hasta un minuto.' : ''}</p>
      </form>

      {error && (
        <div role="alert" className="panel p-4 mt-2 text-sm">
          <p>{error.message}</p>
          {error.concepts.length > 0 && (
            <>
              <p className="text-muted mt-3 mb-2">Estos conceptos del mapa están cerca de la idea:</p>
              <ul className="flex flex-wrap gap-2">
                {error.concepts.map((c) => (
                  <li key={c.uid}><Link to={`/learn/${c.uid}`} className="chip bg-raised/80 text-accent-ink border border-line/50">{c.title}</Link></li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {!goal && (
        <section aria-label="Ejemplos" className="mt-4">
          <p className="text-xs text-faint mb-2">Ejemplos</p>
          <div className="grid gap-2">
            {EXAMPLES.map((x) => (
              <button key={x} type="button" className="panel text-left px-4 py-3 text-sm text-muted hover:text-ink" onClick={() => setGoal(x)}>{x}</button>
            ))}
          </div>
        </section>
      )}
      <PlanList plans={plans} />
    </div>
  );
}
