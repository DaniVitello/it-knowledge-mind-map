/** Pieces shared by the plan screens. */
import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import { EmptyState } from '../ui';
import { useLearning } from '../../hooks/useLearning';
import { areaColor } from '../../lib/format';
import type { Plan } from '../../lib/plan';
import { useRelease } from '../../lib/release';
import { setKnown, updateProgress } from '../../state/progress';

/** A concept with its page and the "already known" mark. Without `linked` it only marks. */
export function ConceptCheck({ uid, linked = true }: { uid: string; linked?: boolean }) {
  const { byUid, areaByUid } = useRelease();
  const { known } = useLearning();
  const c = byUid.get(uid);
  if (!c) return null;
  const isKnown = known.has(uid);
  const name = (
    <>
      <span className={`block text-sm font-medium ${isKnown ? 'text-muted' : ''}`}>{c.title}</span>
      <span className="block text-xs text-faint">{areaByUid.get(c.area_uid ?? '')?.name}</span>
    </>
  );
  return (
    <div className="flex items-center gap-3 rounded-lg border border-line/50 px-3 py-2">
      <span aria-hidden className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: areaColor(c.area_uid) }} />
      {linked
        ? <Link to={`/kb/c/${c.uid}/${c.slug}`} className="min-w-0 flex-1 hover:text-accent-ink">{name}</Link>
        : <span className="min-w-0 flex-1">{name}</span>}
      <button
        type="button"
        className={`btn-ghost !py-1 text-xs shrink-0 ${isKnown ? 'text-accent-ink' : ''}`}
        aria-pressed={isKnown}
        aria-label={`Ya sé ${c.title}`}
        onClick={() => updateProgress((p) => setKnown(p, uid, !isKnown))}
      >
        <Check className="h-3.5 w-3.5" aria-hidden /> {isKnown ? 'Sabido' : 'Ya lo sé'}
      </button>
    </div>
  );
}

const METHOD: Record<string, string> = {
  embeddings: 'por significado, con embeddings',
  questions: 'con las preguntas de ejemplo de cada ficha',
  none: 'por las palabras del objetivo',
};

export function Gaps({ gaps }: { gaps: string[] }) {
  if (!gaps.length) return null;
  return (
    <section className="panel p-5" aria-labelledby="gaps">
      <h2 id="gaps" className="text-sm font-semibold mb-1">Lo que el mapa no cubre</h2>
      <p className="text-xs text-muted mb-3">El proyecto también lo necesita. Hay que buscarlo en otra fuente.</p>
      <ul className="list-disc pl-5 text-sm text-muted space-y-1">{gaps.map((g) => <li key={g}>{g}</li>)}</ul>
    </section>
  );
}

export function HowItWasMade({ trace }: { trace: Plan['trace'] }) {
  if (!Array.isArray(trace?.needs)) return null;
  return (
    <details className="panel p-5 text-sm">
      <summary className="font-semibold cursor-pointer">Cómo se armó este plan</summary>
      <ol className="mt-3 list-decimal pl-5 space-y-2 text-muted leading-relaxed">
        <li>El modelo leyó el objetivo y lo separó en necesidades: {trace.needs.join('; ')}.</li>
        <li>La búsqueda encontró {trace.candidates} conceptos del mapa, {METHOD[trace.method] ?? METHOD.none}.</li>
        <li>El modelo escribió las tareas y solo pudo elegir conceptos de esa lista.</li>
        <li>
          El código revisó cada tarea.{' '}
          {trace.dropped === 0 ? 'No hubo que descartar ninguna.' : `Descartó ${trace.dropped} por incompletas, repetidas o sin conceptos reales.`}
        </li>
        <li>El orden sale de los prerrequisitos del mapa, no del modelo.</li>
      </ol>
    </details>
  );
}

export function PlanNotFound() {
  return (
    <EmptyState title="Plan no encontrado" action={<Link className="btn-primary" to="/plan">Ver mis planes</Link>}>
      Los planes se guardan en el navegador donde se crearon.
    </EmptyState>
  );
}
