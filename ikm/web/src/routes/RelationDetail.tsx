/** /kb/r/:uid — vista completa de una conexión (C4b).
 * Una relación es conocimiento de primera clase: tiene URL propia, se
 * entiende desde ambos lados y se puede compartir. Estados honestos: sin
 * explicación publicada, sin vista de un lado o con un uid inexistente no se
 * inventa contenido. Evidencia: solo ids (no hay visor de chunks).
 */
import { useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowRight, Check, Copy, Network } from 'lucide-react';
import { useRelations, useRelease } from '../lib/release';
import { AreaBadge, EmptyState, PageSkeleton } from '../components/ui';
import { cleanExplanationText } from '../lib/wikilinks';
import { relationTypeLabel } from '../lib/format';

const clean = (text?: string | null): string => (text ? cleanExplanationText(text) : '');

/** La procedencia es una nota al pie, nunca un chip de estado como contenido (§10). */
const PROVENANCE: Record<string, string> = {
  derived: 'Explicación automática',
  reviewed: 'Revisada',
  authored: 'Revisada',
  stale: 'Posiblemente desactualizada',
  quoted: 'Texto citado del vault',
};

function Seccion({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h2 className="text-[11px] font-semibold uppercase tracking-wide text-faint">{titulo}</h2>
      {children}
    </section>
  );
}

function Evidencia({ ids }: { ids?: string[] }) {
  const list = (ids ?? []).filter(Boolean);
  if (!list.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Evidencia">
      {list.map((id) => (
        <li key={id} className="chip bg-raised/80 text-muted border border-line/50 font-mono !text-[10px] max-w-full">
          <span className="truncate" title={id}>{id}</span>
        </li>
      ))}
    </ul>
  );
}

export default function RelationDetail() {
  const { uid } = useParams<{ uid: string }>();
  const { data: relations, isPending, isError, refetch } = useRelations(true);
  const { byUid } = useRelease();
  const [copied, setCopied] = useState(false);

  const relation = useMemo(() => relations?.find((r) => r.uid === uid) ?? null, [relations, uid]);

  if (isPending) return <PageSkeleton />;

  if (isError) {
    return (
      <div className="p-6">
        <EmptyState
          title="No se pudo cargar la conexión"
          action={<button className="btn-primary" onClick={() => refetch()}>Reintentar</button>}
        >
          Revisá tu conexión y volvé a intentar.
        </EmptyState>
      </div>
    );
  }

  if (!relation) {
    return (
      <div className="p-6">
        <EmptyState
          title="Conexión no encontrada"
          action={<Link to="/graph" className="btn-primary">Explorar el grafo</Link>}
        >
          No existe una conexión publicada con ese identificador. Puede haber cambiado de release.
        </EmptyState>
      </div>
    );
  }

  const source = byUid.get(relation.source_uid);
  const target = byUid.get(relation.target_uid);
  const sourceTitle = source?.title ?? relation.source_uid;
  const targetTitle = target?.title ?? relation.target_uid;
  const sourceHref = `/kb/c/${relation.source_uid}/${source?.slug ?? ''}`;
  const targetHref = `/kb/c/${relation.target_uid}/${target?.slug ?? ''}`;

  const explanation = relation.explanation;
  const summary = clean(explanation?.summary);
  const core = clean(explanation?.core);
  const how = clean(explanation?.how);
  const when = clean(explanation?.when);
  const clarify = clean(explanation?.clarify);
  const fallback = explanation ? clean(explanation.text) : '';
  const lead = summary || core || fallback;
  const sourceView = explanation?.views?.source;
  const targetView = explanation?.views?.target;
  const sourceViewText = clean(sourceView?.text);
  const targetViewText = clean(targetView?.text);
  const provenance = explanation ? PROVENANCE[explanation.status] : undefined;

  const copyLink = async () => {
    if (!navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <article className="max-w-3xl mx-auto p-4 sm:p-6 space-y-6">
      <header className="space-y-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="chip bg-raised/80 text-muted border border-line/50 !text-[10px]">Conexión</span>
          <span className="chip bg-raised/80 text-muted border border-line/50 !text-[10px]">
            {relationTypeLabel(relation.type ?? 'untyped')}
          </span>
          {relation.cross_area && (
            <span className="chip bg-violet-400/10 text-violet-500 dark:text-violet-300 border border-violet-400/25 !text-[10px]">
              cross-área
            </span>
          )}
        </div>

        <h1 className="text-xl sm:text-2xl font-bold leading-tight flex flex-wrap items-center gap-x-2 gap-y-1">
          <Link to={sourceHref} className="hover:text-accent-ink underline-offset-2 hover:underline">
            {sourceTitle}
          </Link>
          <ArrowRight className="h-4 w-4 text-faint shrink-0" aria-hidden />
          <span className="sr-only">se conecta con</span>
          <Link to={targetHref} className="hover:text-accent-ink underline-offset-2 hover:underline">
            {targetTitle}
          </Link>
        </h1>

        <div className="flex flex-wrap items-center gap-1.5">
          <AreaBadge areaUid={source?.area_uid} />
          <span className="text-faint text-xs" aria-hidden>↔</span>
          <AreaBadge areaUid={target?.area_uid} />
        </div>
      </header>

      {!explanation ? (
        <div className="panel p-4">
          <p className="text-sm text-muted leading-relaxed">
            Esta conexión no tiene explicación publicada.
          </p>
        </div>
      ) : (
        <>
          {lead && <p className="text-sm text-muted leading-relaxed">{lead}</p>}

          {(core || how || when || clarify) && (
            <div className="space-y-4">
              {core && (
                <Seccion titulo="Por qué se conectan">
                  <p className="text-sm text-muted leading-relaxed">{core}</p>
                </Seccion>
              )}
              {how && (
                <Seccion titulo="Cómo interactúan">
                  <p className="text-sm text-muted leading-relaxed">{how}</p>
                </Seccion>
              )}
              {when && (
                <Seccion titulo="Cuándo aparecen juntos">
                  <p className="text-sm text-muted leading-relaxed">{when}</p>
                </Seccion>
              )}
              {clarify && (
                <p className="text-sm text-muted leading-relaxed border-l-2 border-line pl-3 italic">{clarify}</p>
              )}
            </div>
          )}

          {(sourceViewText || targetViewText) && (
            <div className="grid gap-3 sm:grid-cols-2">
              {sourceViewText && (
                <section className="panel p-3.5 space-y-2">
                  <h2 className="text-[11px] font-semibold uppercase tracking-wide text-faint">Desde {sourceTitle}</h2>
                  <p className="text-sm text-muted leading-relaxed">{sourceViewText}</p>
                  <Evidencia ids={sourceView?.evidence} />
                </section>
              )}
              {targetViewText && (
                <section className="panel p-3.5 space-y-2">
                  <h2 className="text-[11px] font-semibold uppercase tracking-wide text-faint">Desde {targetTitle}</h2>
                  <p className="text-sm text-muted leading-relaxed">{targetViewText}</p>
                  <Evidencia ids={targetView?.evidence} />
                </section>
              )}
            </div>
          )}

          {explanation.evidence_chunk_ids && explanation.evidence_chunk_ids.length > 0 && (
            <Seccion titulo="Evidencia">
              <Evidencia ids={explanation.evidence_chunk_ids} />
            </Seccion>
          )}

          {provenance && <p className="text-[10px] text-faint">{provenance}</p>}
        </>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-line/50">
        <Link to={sourceHref} className="btn-ghost !py-1.5 !text-xs">Abrir {sourceTitle}</Link>
        <Link to={targetHref} className="btn-ghost !py-1.5 !text-xs">Abrir {targetTitle}</Link>
        <Link
          to={`/graph?from=${encodeURIComponent(relation.source_uid)}&to=${encodeURIComponent(relation.target_uid)}`}
          className="btn-ghost !py-1.5 !text-xs inline-flex items-center gap-1.5"
        >
          <Network className="h-3.5 w-3.5" aria-hidden /> Ver en el grafo
        </Link>
        <button type="button" className="btn-ghost !py-1.5 !text-xs inline-flex items-center gap-1.5" onClick={copyLink}>
          {copied ? <Check className="h-3.5 w-3.5" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />}
          {copied ? 'Enlace copiado' : 'Copiar enlace'}
        </button>
        <span role="status" aria-live="polite" className="sr-only">
          {copied ? 'Enlace copiado al portapapeles' : ''}
        </span>
      </div>
    </article>
  );
}
