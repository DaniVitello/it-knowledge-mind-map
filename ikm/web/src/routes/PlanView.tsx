/** /plan/:id — the whole plan: order, locks and progress. */
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Check, Lock } from 'lucide-react';
import { Gaps, HowItWasMade, PlanNotFound } from '../components/features/PlanParts';
import { useLearning } from '../hooks/useLearning';
import { usePlans } from '../hooks/usePlans';
import { conceptsToLearn, taskState, type Plan, type PlanTask, type TaskState } from '../lib/plan';
import { useRelease } from '../lib/release';
import { removePlan } from '../state/plans';

const LABEL: Record<TaskState, string> = { done: 'Terminada', doing: 'En curso', ready: 'Se puede empezar', locked: 'Bloqueada' };

function Step({ plan, task, position }: { plan: Plan; task: PlanTask; position: number }) {
  const { byUid } = useRelease();
  const { prereqs, known } = useLearning();
  const state = taskState(plan, task);
  const waiting = plan.tasks.filter((t) => task.needs.includes(t.id) && t.status !== 'done');
  const pending = conceptsToLearn(task, prereqs, known);
  return (
    <li className={`panel p-4 flex gap-3 ${state === 'doing' ? '!border-accent/60' : ''}`}>
      <span className="w-5 pt-0.5 shrink-0 text-xs text-faint tabular-nums">
        {state === 'done' ? <Check className="h-4 w-4 text-accent-ink" aria-hidden />
          : state === 'locked' ? <Lock className="h-4 w-4" aria-hidden /> : position}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className={`text-sm font-semibold ${state === 'done' ? 'text-muted' : ''}`}>{task.title}</h2>
        <p className="text-xs text-faint mt-0.5">
          {state === 'locked' ? `Primero: ${waiting.map((t) => t.title).join(', ')}` : LABEL[state]}
        </p>
        <p className="text-sm text-muted mt-2">Lista cuando: {task.doneWhen}</p>
        {state === 'done' && task.evidence && <p className="text-sm text-muted mt-1 break-words">Evidencia: {task.evidence}</p>}
        {state !== 'done' && (
          <ul className="mt-3 flex flex-wrap gap-1.5" aria-label={`Conceptos de ${task.title}`}>
            {pending.map((u) => byUid.get(u)).map((c) => c && (
              <li key={c.uid}>
                <Link to={`/kb/c/${c.uid}/${c.slug}`} className="chip bg-raised/80 text-accent-ink border border-line/50 hover:border-accent/50">{c.title}</Link>
              </li>
            ))}
            {pending.length === 0 && <li className="text-xs text-faint">Todos sus conceptos ya se saben.</li>}
          </ul>
        )}
      </div>
    </li>
  );
}

export default function PlanView() {
  const { id } = useParams();
  const plan = usePlans().find((p) => p.id === id);
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  if (!plan) return <div className="px-4 py-8"><PlanNotFound /></div>;
  const done = plan.tasks.filter((t) => t.status === 'done').length;
  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8">
      <Link to="/plan" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink mb-5">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Mis planes
      </Link>
      <h1 className="text-2xl font-bold mb-1 break-words">{plan.goal}</h1>
      <p className="text-sm text-muted mb-4">{done} de {plan.tasks.length} tareas terminadas</p>
      <Link to={`/plan/${plan.id}/today`} className="btn-primary mb-6">Ir a la tarea de hoy</Link>
      <ol className="space-y-2 mb-8" aria-label="Tareas">
        {plan.tasks.map((t, i) => <Step key={t.id} plan={plan} task={t} position={i + 1} />)}
      </ol>
      <div className="space-y-3 mb-8"><Gaps gaps={plan.gaps} /><HowItWasMade trace={plan.trace} /></div>
      {confirming ? (
        <div className="panel p-4 text-sm" role="group" aria-label="Confirmar">
          <p className="mb-3">Se borran el plan y su avance. No se puede deshacer.</p>
          <button type="button" className="btn-ghost" onClick={() => { removePlan(plan.id); navigate('/plan'); }}>Sí, eliminar</button>
          <button type="button" className="btn-ghost ml-2" onClick={() => setConfirming(false)}>Conservar</button>
        </div>
      ) : (
        <button type="button" className="btn-ghost text-xs" onClick={() => setConfirming(true)}>Eliminar plan</button>
      )}
    </div>
  );
}
