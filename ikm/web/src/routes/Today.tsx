/** /plan/:id/today — one task at a time, with what it needs and a way out when stuck. */
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { ConceptCheck, PlanNotFound } from '../components/features/PlanParts';
import { useLearning } from '../hooks/useLearning';
import { usePlans } from '../hooks/usePlans';
import { activeTask, addHelpTask, conceptsToLearn, finishTask, MIN_EVIDENCE, nextTasks, startTask, type Plan, type PlanTask } from '../lib/plan';
import { useRelease } from '../lib/release';
import { updatePlan } from '../state/plans';

function Stuck({ plan, task }: { plan: Plan; task: PlanTask }) {
  const { byUid } = useRelease();
  const { prereqs, known } = useLearning();
  // A task that is already about one concept can only go one step further back.
  const own = task.concepts.length === 1 && task.id.includes('-h') ? task.concepts[0] : '';
  const missing = conceptsToLearn(task, prereqs, known).filter((u) => u !== own && byUid.has(u));
  if (!missing.length) {
    return (
      <p className="text-sm text-muted">
        No quedan conceptos pendientes para esta tarea. <Link to="/chat" className="text-accent-ink underline underline-offset-2">Preguntar en el chat</Link>
      </p>
    );
  }
  return (
    <>
      <p className="text-sm text-muted mb-3">Conviene una tarea más chica sobre lo que falta. Esta queda en espera hasta terminarla.</p>
      <div className="flex flex-wrap gap-2">
        {missing.map((uid) => {
          const { title } = byUid.get(uid)!;
          return (
            <button key={uid} type="button" className="btn-ghost text-xs"
              onClick={() => updatePlan(plan.id, (p) => addHelpTask(p, task.id, {
                title: `Entender ${title}`, why: `Hace falta para: ${task.title}`, concepts: [uid],
                doneWhen: `Se puede explicar ${title} con palabras propias y decir dónde se usa en este proyecto.`,
              }))}>
              Primero entender {title}
            </button>
          );
        })}
      </div>
    </>
  );
}

function Active({ plan, task }: { plan: Plan; task: PlanTask }) {
  const { prereqs, known } = useLearning();
  const [evidence, setEvidence] = useState('');
  const [stuck, setStuck] = useState(false);
  // The list is fixed when the task opens: marking a concept does not make it disappear.
  const [concepts] = useState(() => [...new Set([...conceptsToLearn(task, prereqs, known), ...task.concepts])]);
  return (
    <>
      <p className="text-xs text-faint mb-1">Tarea en curso</p>
      <h1 className="text-2xl font-bold mb-2">{task.title}</h1>
      <p className="text-sm text-muted mb-6">{task.why}</p>

      <section className="panel p-5 mb-4" aria-labelledby="done-when">
        <h2 id="done-when" className="text-sm font-semibold mb-1">Lista cuando</h2>
        <p className="text-sm text-muted">{task.doneWhen}</p>
      </section>

      <section className="mb-6" aria-labelledby="concepts">
        <h2 id="concepts" className="text-sm font-semibold mb-2">Lo que hace falta saber</h2>
        <div className="grid gap-2">{concepts.map((u) => <ConceptCheck key={u} uid={u} />)}</div>
      </section>

      <form className="panel p-5 mb-4" onSubmit={(e) => { e.preventDefault(); updatePlan(plan.id, (p) => finishTask(p, task.id, evidence)); }}>
        <label htmlFor="evidence" className="block text-sm font-semibold mb-1">¿Qué lo demuestra?</label>
        <p id="evidence-help" className="text-xs text-faint mb-2">Un enlace, una captura guardada o una frase sobre lo que ahora funciona.</p>
        <textarea id="evidence" className="input min-h-20 resize-y" maxLength={500} value={evidence}
          onChange={(e) => setEvidence(e.target.value)} aria-describedby="evidence-help" />
        <button type="submit" className="btn-primary mt-3 disabled:opacity-40" disabled={evidence.trim().length < MIN_EVIDENCE}>Terminar tarea</button>
      </form>

      {stuck
        ? <section className="panel p-5" aria-label="Ayuda"><Stuck plan={plan} task={task} /></section>
        : <button type="button" className="btn-ghost" onClick={() => setStuck(true)}>No puedo avanzar</button>}
    </>
  );
}

function Choose({ plan }: { plan: Plan }) {
  const next = nextTasks(plan);
  if (!next.length) {
    return (
      <>
        <h1 className="text-2xl font-bold mb-2">Plan terminado</h1>
        <p className="text-sm text-muted">Las {plan.tasks.length} tareas están terminadas y cada una tiene su evidencia en el plan.</p>
      </>
    );
  }
  return (
    <>
      <h1 className="text-2xl font-bold mb-1">Elegir la próxima tarea</h1>
      <p className="text-sm text-muted mb-5">Una a la vez. Estas ya no dependen de nada pendiente.</p>
      <div className="grid gap-3">
        {next.map((t) => (
          <article key={t.id} className="panel p-5">
            <h2 className="font-semibold mb-1">{t.title}</h2>
            <p className="text-sm text-muted mb-4">{t.why}</p>
            <button type="button" className="btn-primary" aria-label={`Empezar: ${t.title}`}
              onClick={() => updatePlan(plan.id, (p) => startTask(p, t.id))}>Empezar</button>
          </article>
        ))}
      </div>
    </>
  );
}

export default function Today() {
  const { id } = useParams();
  const plan = usePlans().find((p) => p.id === id);
  if (!plan) return <div className="px-4 py-8"><PlanNotFound /></div>;
  const task = activeTask(plan);
  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8">
      <Link to={`/plan/${plan.id}`} className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink mb-5">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Ver el plan completo
      </Link>
      {task ? <Active key={task.id} plan={plan} task={task} /> : <Choose plan={plan} />}
    </div>
  );
}
