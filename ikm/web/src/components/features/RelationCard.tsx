/** Relación entre conceptos con su explicación (C4b).
 * Compacto (hover/lista): resumen o núcleo. Completo (panel): por qué,
 * cómo interactúan, cuándo aparecen juntos, aclaración si hay, y la vista
 * desde cada concepto. La procedencia es solo una nota al pie discreta:
 * nunca chips de estado como contenido (§10).
 */
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight } from 'lucide-react';
import type { RelationRecord } from '../../lib/types';
import { useRelease } from '../../lib/release';
import { cleanExplanationText } from '../../lib/wikilinks';
import { areaColor, relationTypeLabel } from '../../lib/format';

const clean = (text?: string | null): string => (text ? cleanExplanationText(text) : '');

function NotaProcedencia({ status }: { status?: string }) {
  if (status === 'derived') return <p className="text-[10px] text-faint mt-1.5">Explicación automática</p>;
  if (status === 'stale') return <p className="text-[10px] text-faint mt-1.5">Explicación posiblemente desactualizada</p>;
  return null;
}

function Bloque({ titulo, texto }: { titulo: string; texto: string }) {
  if (!texto) return null;
  return (
    <div>
      <h4 className="text-[11px] font-semibold uppercase tracking-wide text-faint">{titulo}</h4>
      <p className="mt-0.5 text-xs text-muted leading-relaxed">{texto}</p>
    </div>
  );
}

export default function RelationCard({ relation, perspectiveUid, compact = false }: {
  relation: RelationRecord;
  perspectiveUid?: string;
  compact?: boolean;
}) {
  const { byUid } = useRelease();
  const source = byUid.get(relation.source_uid);
  const target = byUid.get(relation.target_uid);
  const other = perspectiveUid === relation.source_uid ? target : source;
  const otherUid = perspectiveUid === relation.source_uid ? relation.target_uid : relation.source_uid;
  const explanation = relation.explanation;
  const summary = clean(explanation?.summary);
  const core = clean(explanation?.core);
  const how = clean(explanation?.how);
  const when = clean(explanation?.when);
  const clarify = clean(explanation?.clarify);
  const viewSource = clean(explanation?.views?.source?.text);
  const viewTarget = clean(explanation?.views?.target?.text);
  const fallback = explanation ? clean(explanation.text) : '';
  const viewPerspectiva = perspectiveUid === relation.source_uid ? viewTarget
    : perspectiveUid === relation.target_uid ? viewSource : '';

  if (!source || !target) return null;

  const textoCompacto = summary || viewPerspectiva || core || fallback;
  const hayCompleto = Boolean(core || how || when || clarify || viewSource || viewTarget);

  return (
    <div className={compact ? 'py-2' : 'panel p-3.5'} aria-live={compact ? undefined : 'polite'}>
      <div className="flex items-center gap-1.5 text-sm flex-wrap">
        {perspectiveUid ? (
          <span className="inline-flex items-center gap-1.5 min-w-0">
            <span aria-hidden className="h-1.5 w-1.5 rounded-full shrink-0" style={{ backgroundColor: areaColor(other?.area_uid) }} />
            <Link
              to={`/kb/c/${otherUid}/${other?.slug ?? ''}`}
              className="font-medium text-accent-ink hover:underline underline-offset-2 truncate"
            >
              {other?.title ?? otherUid}
            </Link>
          </span>
        ) : (
          <>
            <Link to={`/kb/c/${source.uid}/${source.slug}`} className="font-medium hover:text-accent-ink truncate">
              {source.title}
            </Link>
            <ArrowRight className="h-3.5 w-3.5 text-faint shrink-0" aria-hidden />
            <Link to={`/kb/c/${target.uid}/${target.slug}`} className="font-medium hover:text-accent-ink truncate">
              {target.title}
            </Link>
          </>
        )}
        <span className="chip bg-raised/80 text-muted border border-line/50 !text-[10px]">
          {relationTypeLabel(relation.type ?? 'untyped')}
        </span>
        {relation.cross_area && (
          <span className="chip bg-violet-400/10 text-violet-500 dark:text-violet-300 border border-violet-400/25 !text-[10px]">
            cross-área
          </span>
        )}
        <Link
          to={`/kb/r/${relation.uid}`}
          className="ml-auto inline-flex items-center gap-0.5 text-[10px] text-faint hover:text-accent-ink shrink-0"
          aria-label={`Ver la conexión entre ${source.title} y ${target.title}`}
        >
          Ver conexión <ArrowUpRight className="h-3 w-3" aria-hidden />
        </Link>
      </div>

      {compact ? (
        <>
          {textoCompacto && (
            <p className="mt-1.5 text-xs text-muted leading-relaxed line-clamp-3">{textoCompacto}</p>
          )}
          <NotaProcedencia status={explanation?.status} />
        </>
      ) : hayCompleto ? (
        <div className="mt-2.5 space-y-3">
          <Bloque titulo="Por qué se conectan" texto={core} />
          <Bloque titulo="Cómo interactúan" texto={how} />
          <Bloque titulo="Cuándo aparecen juntos" texto={when} />
          {clarify && (
            <p className="text-xs text-muted leading-relaxed border-l-2 border-line pl-2.5 italic">{clarify}</p>
          )}
          {(viewSource || viewTarget) && (
            <div className="space-y-2 pt-0.5">
              {viewSource && (
                <div>
                  <h4 className="text-[11px] font-semibold uppercase tracking-wide text-faint">Desde {source.title}</h4>
                  <p className="mt-0.5 text-xs text-muted leading-relaxed">{viewSource}</p>
                </div>
              )}
              {viewTarget && (
                <div>
                  <h4 className="text-[11px] font-semibold uppercase tracking-wide text-faint">Desde {target.title}</h4>
                  <p className="mt-0.5 text-xs text-muted leading-relaxed">{viewTarget}</p>
                </div>
              )}
            </div>
          )}
          <NotaProcedencia status={explanation?.status} />
        </div>
      ) : (
        <>
          {fallback && (
            <p className="mt-1.5 text-xs text-muted leading-relaxed">{fallback}</p>
          )}
          <NotaProcedencia status={explanation?.status} />
        </>
      )}
    </div>
  );
}
