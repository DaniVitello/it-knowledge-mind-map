/** /learn — qué aprender: repasos pendientes, próximos pasos y avance por área.
 *  /learn/:uid — la ruta de prerrequisitos hasta un concepto. */
import { useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Check, Network, Search } from 'lucide-react';
import { EmptyState } from '../components/ui';
import { useLearning } from '../hooks/useLearning';
import { areaColor } from '../lib/format';
import { ESSENTIAL_DEPTH, learningPath, nextSteps } from '../lib/learning';
import { useRelease } from '../lib/release';
import { matchesConcept } from '../lib/search';
import { setKnown, updateProgress } from '../state/progress';

function ConceptRow({ uid, to, note }: { uid: string; to?: string; note?: string }) {
  const { byUid, areaByUid } = useRelease();
  const c = byUid.get(uid);
  if (!c) return null;
  return (
    <Link to={to ?? `/kb/c/${c.uid}/${c.slug}`} className="panel flex items-center gap-3 px-4 py-3 hover:border-line transition-colors">
      <span aria-hidden className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: areaColor(c.area_uid) }} />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium truncate">{c.title}</span>
        <span className="block text-xs text-faint truncate">{note ?? areaByUid.get(c.area_uid ?? '')?.name}</span>
      </span>
    </Link>
  );
}

function Path({ uid }: { uid: string }) {
  const { byUid, areaByUid } = useRelease();
  const { prereqs, known } = useLearning();
  const target = byUid.get(uid);
  const [params] = useSearchParams();
  const full = params.get('full') === '1';
  const complete = useMemo(() => learningPath(prereqs, uid), [prereqs, uid]);
  const essential = useMemo(() => learningPath(prereqs, uid, ESSENTIAL_DEPTH), [prereqs, uid]);
  const path = full ? complete : essential;
  if (!target) {
    return (
      <EmptyState title="Concepto no encontrado" action={<Link className="btn-primary" to="/learn">Elegir otro objetivo</Link>}>
        El concepto no existe en este release.
      </EmptyState>
    );
  }
  const next = path.find((u) => !known.has(u));
  const done = path.filter((u) => known.has(u)).length;
  return (
    <>
      <Link to="/learn" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink mb-5">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Aprender
      </Link>
      <h1 className="text-2xl font-bold mb-1">Ruta hasta {target.title}</h1>
      <p className="text-sm text-muted mb-4">
        {path.length === 1 ? 'No tiene prerrequisitos documentados: se puede empezar directo.' : `${done} de ${path.length} conceptos sabidos. Cada paso prepara los que siguen.`}
      </p>
      <div className="flex flex-wrap gap-2 mb-5">
        <Link to={`/graph?learn=${uid}`} className="btn-ghost !py-1.5 text-xs">
          <Network className="h-3.5 w-3.5" aria-hidden /> Ver la ruta en el grafo
        </Link>
        {complete.length > essential.length && (
          <Link to={full ? `/learn/${uid}` : `/learn/${uid}?full=1`} replace className="btn-ghost !py-1.5 text-xs">
            {full ? `Solo lo esencial (${essential.length})` : `Desde los fundamentos (${complete.length})`}
          </Link>
        )}
      </div>
      <ol className="space-y-1.5" aria-label={`Pasos hasta ${target.title}`}>
        {path.map((u, i) => {
          const c = byUid.get(u)!;
          const isKnown = known.has(u);
          return (
            <li key={u} aria-current={u === next ? 'step' : undefined}
              className={`panel flex items-center gap-3 px-4 py-2.5 ${u === next ? '!border-accent/60' : ''}`}>
              <span className="text-xs text-faint tabular-nums w-6 shrink-0">{i + 1}</span>
              <span aria-hidden className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: areaColor(c.area_uid) }} />
              <Link to={`/kb/c/${c.uid}/${c.slug}`} className="min-w-0 flex-1 hover:text-accent-ink">
                <span className={`block text-sm font-medium truncate ${isKnown ? 'text-muted' : ''}`}>{c.title}</span>
                <span className="block text-xs text-faint truncate">{u === next ? 'Siguiente paso' : areaByUid.get(c.area_uid ?? '')?.name}</span>
              </Link>
              <button
                className={`btn-ghost !py-1 text-xs shrink-0 ${isKnown ? 'text-accent-ink' : ''}`}
                aria-pressed={isKnown}
                aria-label={`Ya sé ${c.title}`}
                onClick={() => updateProgress((p) => setKnown(p, u, !isKnown))}
              >
                <Check className="h-3.5 w-3.5" aria-hidden /> {isKnown ? 'Sabido' : 'Ya lo sé'}
              </button>
            </li>
          );
        })}
      </ol>
    </>
  );
}

function Overview() {
  const { bootstrap, areas, byArea } = useRelease();
  const { prereqs, known, due, progress } = useLearning();
  const [goal, setGoal] = useState('');
  const matches = useMemo(
    () => (goal.trim().length > 1 ? bootstrap.concepts.filter((c) => matchesConcept(c, goal)).slice(0, 6) : []),
    [goal, bootstrap],
  );
  const steps = useMemo(() => nextSteps(prereqs, known), [prereqs, known]);
  const learning = Object.keys(progress.concepts).filter((u) => progress.concepts[u].status === 'learning' && !due.includes(u));

  return (
    <>
      <h1 className="text-2xl font-bold mb-1">Aprender</h1>
      <p className="text-sm text-muted mb-6">
        Un objetivo se convierte en una ruta ordenada por prerrequisitos. El progreso queda en este navegador.
      </p>

      <section aria-label="Objetivo" className="mb-8">
        <label htmlFor="goal" className="block text-sm font-semibold mb-2">¿Qué hay que aprender?</label>
        <div className="relative max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-faint" aria-hidden />
          <input id="goal" className="input !pl-9" value={goal} onChange={(e) => setGoal(e.target.value)}
            placeholder="RAG, bases de datos, pruebas…" autoComplete="off" />
        </div>
        {goal.trim().length > 1 && (
          <ul className="mt-2 space-y-1.5 max-w-md" aria-label="Objetivos posibles">
            {matches.map((c) => (
              <li key={c.uid}>
                <ConceptRow uid={c.uid} to={`/learn/${c.uid}`} note={`${learningPath(prereqs, c.uid, ESSENTIAL_DEPTH).length} pasos`} />
              </li>
            ))}
            {matches.length === 0 && <li className="text-sm text-faint">Ningún concepto coincide con “{goal}”.</li>}
          </ul>
        )}
      </section>

      {due.length > 0 && (
        <section aria-label="Para repasar" className="mb-8">
          <h2 className="text-lg font-semibold mb-3">Para repasar ({due.length})</h2>
          <div className="grid gap-2 sm:grid-cols-2">
            {due.slice(0, 6).map((u) => <ConceptRow key={u} uid={u} note="Toca repasar las preguntas" />)}
          </div>
        </section>
      )}
      {learning.length > 0 && (
        <section aria-label="En curso" className="mb-8">
          <h2 className="text-lg font-semibold mb-3">En curso</h2>
          <div className="grid gap-2 sm:grid-cols-2">{learning.slice(0, 6).map((u) => <ConceptRow key={u} uid={u} />)}</div>
        </section>
      )}

      <section aria-label="Próximos pasos" className="mb-8">
        <h2 className="text-lg font-semibold mb-1">{known.size > 0 ? 'Próximos pasos' : 'Buenas bases para empezar'}</h2>
        <p className="text-xs text-faint mb-3">
          {known.size > 0 ? 'Sus prerrequisitos ya están sabidos.' : 'No piden nada previo y habilitan muchos otros conceptos.'}
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
          {steps.map((u) => {
            const n = prereqs.after.get(u)?.length ?? 0;
            return <ConceptRow key={u} uid={u} note={n ? `Prepara para ${n} concepto${n === 1 ? '' : 's'}` : undefined} />;
          })}
        </div>
      </section>

      <section aria-label="Avance por área">
        <div className="flex items-baseline justify-between mb-3">
          <h2 className="text-lg font-semibold">Avance por área</h2>
          {known.size > 0 && <Link to="/graph?known=1" className="text-sm text-accent-ink hover:underline underline-offset-2">Ver en el grafo</Link>}
        </div>
        <ul className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {areas.map((a) => {
            const list = byArea.get(a.uid) ?? [];
            const n = list.filter((c) => known.has(c.uid)).length;
            return (
              <li key={a.uid}>
                <div className="flex justify-between text-sm mb-1">
                  <Link to={`/kb/${a.uid}`} className="hover:text-accent-ink truncate">{a.name}</Link>
                  <span className="text-xs text-faint tabular-nums">{n}/{list.length}</span>
                </div>
                <div className="h-1.5 rounded-full bg-raised overflow-hidden" role="progressbar" aria-label={a.name}
                  aria-valuenow={n} aria-valuemin={0} aria-valuemax={list.length}>
                  <div className="h-full rounded-full" style={{ width: `${list.length ? (100 * n) / list.length : 0}%`, backgroundColor: areaColor(a.uid) }} />
                </div>
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}

export default function Learn() {
  const { uid } = useParams();
  return <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8">{uid ? <Path uid={uid} /> : <Overview />}</div>;
}
