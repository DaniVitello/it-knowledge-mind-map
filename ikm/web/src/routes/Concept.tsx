/** /kb/c/:uid/:slug — full concept page.
 * The 10 contract sections, visible integrity marks, quoted relations, sources,
 * prev/next navigation and view in the graph.
 */
import { useMemo } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, ArrowRight, Check, ExternalLink, GraduationCap, Hash, Network } from 'lucide-react';
import { useConcept, useRelease, useRelations } from '../lib/release';
import { SECTION_HINTS, SECTION_LABELS, SECTION_ORDER, canonicalSectionKey, type SectionKey } from '../lib/format';
import { AreaBadge, EmptyState, MarkBadge, PageSkeleton } from '../components/ui';
import Markdown from '../components/ui/Markdown';
import RelationCard from '../components/features/RelationCard';
import Quiz from '../components/features/Quiz';
import { useLearning } from '../hooks/useLearning';
import { parseQuestions } from '../lib/learning';
import { setKnown, updateProgress } from '../state/progress';
import { useRecordView } from '../hooks/useExploration';
import { useGsapEntrance } from '../hooks/useGsapEntrance';

export default function Concept() {
  const { uid, slug } = useParams();
  const { byUid, byArea, areaByUid } = useRelease();
  const { data: pageSections, isLoading, isError } = useConcept(uid);
  const { data: relations } = useRelations(Boolean(uid));
  const { prereqs, known } = useLearning();

  const entry = uid ? byUid.get(uid) : undefined;
  useRecordView(pageSections ? { type: 'concept', uid: pageSections.uid, origin: 'manual' } : null, pageSections?.title ?? '');

  const marksBySection = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const m of pageSections?.verification_marks ?? []) {
      const key = canonicalSectionKey(m.section) ?? m.section;
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(m.kind);
    }
    return map;
  }, [pageSections]);

  const conceptRelations = useMemo(() => {
    if (!relations || !uid) return [];
    return relations.filter((r) => r.source_uid === uid || r.target_uid === uid);
  }, [relations, uid]);

  const siblings = useMemo(() => {
    if (!entry?.area_uid) return { prev: undefined, next: undefined };
    const list = byArea.get(entry.area_uid) ?? [];
    const i = list.findIndex((c) => c.uid === uid);
    return { prev: i > 0 ? list[i - 1] : undefined, next: i >= 0 && i < list.length - 1 ? list[i + 1] : undefined };
  }, [entry, byArea, uid]);

  const headerRef = useGsapEntrance<HTMLElement>([pageSections?.uid], { y: 8, duration: 0.25, enabled: Boolean(pageSections) });

  if (!uid || !entry) {
    return (
      <div className="p-8">
        <EmptyState title="Concepto no encontrado" action={<Link className="btn-primary" to="/kb">Ir a la Knowledge Base</Link>}>
          El uid “{uid}” no existe en este release.
        </EmptyState>
      </div>
    );
  }
  if (isLoading) return <PageSkeleton />;
  if (isError || !pageSections) {
    return (
      <div className="p-8">
        <EmptyState title="No se pudo cargar la ficha">
          El archivo del concepto no está disponible.
        </EmptyState>
      </div>
    );
  }
  // Canonical URL: the correct slug is the one in the release.
  if (slug !== pageSections.slug) {
    return <Navigate to={`/kb/c/${pageSections.uid}/${pageSections.slug}`} replace />;
  }

  const area = pageSections.area_uid ? areaByUid.get(pageSections.area_uid) : undefined;
  const isKnown = known.has(pageSections.uid);
  const before = prereqs.before.get(pageSections.uid) ?? [];
  const questions = parseQuestions(pageSections.sections?.preguntas_repaso ?? '');

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
      {/* Breadcrumb */}
      <nav aria-label="Miga de pan" className="flex items-center gap-1.5 text-sm text-muted mb-5 flex-wrap">
        <Link to="/kb" className="hover:text-ink inline-flex items-center gap-1">
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> KB
        </Link>
        <span aria-hidden>/</span>
        {area && (
          <>
            <Link to={`/kb/${area.uid}`} className="hover:text-ink">{area.name}</Link>
            <span aria-hidden>/</span>
          </>
        )}
        <span className="text-ink font-medium truncate">{pageSections.title}</span>
      </nav>

      <div className="grid gap-8 lg:grid-cols-[1fr_300px]">
        <article className="min-w-0">
          {/* Header */}
          <header ref={headerRef} className="mb-6">
            <div className="flex items-start gap-3 flex-wrap mb-2">
              <h1 className="text-3xl font-bold tracking-tight">{pageSections.title}</h1>
              {pageSections.numero != null && (
                <span className="chip bg-raised/80 text-faint border border-line/50 mt-1.5">
                  <Hash className="h-3 w-3" aria-hidden />{String(pageSections.numero).padStart(2, '0')}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <AreaBadge areaUid={pageSections.area_uid} />
              {(pageSections.aliases ?? []).map((a) => (
                <span key={a} className="chip bg-raised/70 text-muted border border-line/50">alias: {a}</span>
              ))}
              {(pageSections.verification_marks ?? []).length > 0 && (
                <span className="chip bg-amber-400/15 text-amber-500 dark:text-amber-300 border border-amber-400/30">
                  <AlertTriangle className="h-3 w-3" aria-hidden />
                  {pageSections.verification_marks!.length} marca(s) de integridad
                </span>
              )}
            </div>
            {(pageSections.tags ?? []).length > 0 && (
              <p className="mt-2 text-xs text-faint font-mono truncate">{pageSections.tags!.join(' · ')}</p>
            )}
            <div className="flex flex-wrap gap-2 mt-4">
              <button
                className={`btn-ghost !py-1.5 text-xs ${isKnown ? 'text-accent-ink' : ''}`}
                aria-pressed={isKnown}
                onClick={() => updateProgress((p) => setKnown(p, pageSections.uid, !isKnown))}
              >
                <Check className="h-3.5 w-3.5" aria-hidden /> {isKnown ? 'Sabido' : 'Ya lo sé'}
              </button>
              <Link to={`/learn/${pageSections.uid}`} className="btn-ghost !py-1.5 text-xs">
                <GraduationCap className="h-3.5 w-3.5" aria-hidden /> Ruta para aprenderlo
              </Link>
              <Link to={`/graph/view/${pageSections.uid}`} className="btn-ghost !py-1.5 text-xs">
                <Network className="h-3.5 w-3.5" aria-hidden /> Ver en el grafo
              </Link>
              <Link to={`/graph?from=${pageSections.uid}&path=1`} className="btn-ghost !py-1.5 text-xs">
                ¿Cómo se conecta con…?
              </Link>
            </div>
          </header>

          {/* Section navigation */}
          <nav aria-label="Secciones de la ficha" className="flex flex-wrap gap-1.5 pb-2 mb-6 sticky top-14 z-20 bg-canvas/90 backdrop-blur-sm -mx-1 px-1">
            {SECTION_ORDER.map((key) => {
              const has = Boolean(pageSections.sections?.[key]);
              return (
                <a
                  key={key}
                  href={`#sec-${key}`}
                  className={`chip whitespace-nowrap border transition-colors ${
                    has
                      ? 'bg-raised/70 border-line/60 text-muted hover:text-accent-ink hover:border-accent/40'
                      : 'bg-transparent border-line/30 text-faint/60'
                  }`}
                >
                  {SECTION_LABELS[key]}
                </a>
              );
            })}
          </nav>

          {/* Sections */}
          <div className="space-y-8">
            {SECTION_ORDER.map((key: SectionKey) => {
              const body = pageSections.sections?.[key];
              const marks = marksBySection.get(key) ?? [];
              const isReview = key === 'preguntas_repaso';
              const sectionEl = (
                <section id={`sec-${key}`} aria-label={SECTION_LABELS[key]} className="scroll-mt-28">
                  <div className="flex items-center gap-2 mb-1 flex-wrap">
                    <h2 className="text-lg font-semibold">{SECTION_LABELS[key]}</h2>
                    {marks.map((kind, i) => <MarkBadge key={`${kind}-${i}`} kind={kind} />)}
                    {!body && <span className="text-[11px] text-faint chip bg-raised/50 border border-line/40">sin contenido</span>}
                  </div>
                  <p className="text-xs text-faint mb-2.5">{SECTION_HINTS[key]}</p>
                  {body ? (
                    isReview && questions.length > 0 ? (
                      <Quiz key={pageSections.uid} uid={pageSections.uid} questions={questions} sections={pageSections.sections ?? {}} />
                    ) : (
                      <Markdown text={body} />
                    )
                  ) : (
                    <p className="text-sm text-faint italic">Esta sección no tiene contenido en el vault.</p>
                  )}
                </section>
              );
              return <div key={key}>{sectionEl}</div>;
            })}
          </div>

          {/* Prev / Next */}
          <nav aria-label="Conceptos vecinos del área" className="grid sm:grid-cols-2 gap-3 mt-10 pt-6 border-t border-line/50">
            {siblings.prev ? (
              <Link to={`/kb/c/${siblings.prev.uid}/${siblings.prev.slug}`} className="panel p-3.5 hover:border-line group">
                <span className="text-[11px] text-faint inline-flex items-center gap-1"><ArrowLeft className="h-3 w-3" aria-hidden /> Anterior</span>
                <span className="block text-sm font-medium truncate group-hover:text-accent-ink">{siblings.prev.title}</span>
              </Link>
            ) : <span />}
            {siblings.next && (
              <Link to={`/kb/c/${siblings.next.uid}/${siblings.next.slug}`} className="panel p-3.5 hover:border-line group text-right">
                <span className="text-[11px] text-faint inline-flex items-center gap-1">Siguiente <ArrowRight className="h-3 w-3" aria-hidden /></span>
                <span className="block text-sm font-medium truncate group-hover:text-accent-ink">{siblings.next.title}</span>
              </Link>
            )}
          </nav>
        </article>

        {/* Sidebar */}
        <aside className="space-y-5 lg:sticky lg:top-20 self-start">
          {before.length > 0 && (
            <section aria-label="Conviene saber antes" className="panel p-4">
              <h2 className="text-sm font-semibold mb-2.5">Conviene saber antes</h2>
              <ul className="space-y-1.5">
                {before.map((u) => {
                  const c = byUid.get(u);
                  return c && (
                    <li key={u} className="text-sm flex items-center gap-2">
                      <Check className={`h-3.5 w-3.5 shrink-0 ${known.has(u) ? 'text-accent-ink' : 'text-faint/30'}`} aria-hidden />
                      <Link to={`/kb/c/${c.uid}/${c.slug}`} className="hover:text-accent-ink truncate">{c.title}</Link>
                      {known.has(u) && <span className="sr-only">(sabido)</span>}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
          <section aria-label="Relaciones" className="panel p-4">
            <h2 className="text-sm font-semibold mb-3">
              Relaciones <span className="text-faint font-normal">({conceptRelations.length})</span>
            </h2>
            <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
              {conceptRelations.map((r) => (
                <RelationCard key={r.uid} relation={r} perspectiveUid={pageSections.uid} compact />
              ))}
              {conceptRelations.length === 0 && (
                <p className="text-xs text-faint">Este concepto no tiene relaciones documentadas.</p>
              )}
            </div>
          </section>

          {(pageSections.sources_detail ?? pageSections.sources ?? []).length > 0 ? (
            <section aria-label="Fuentes" className="panel p-4">
              <h2 className="text-sm font-semibold mb-2.5">Fuentes</h2>
              <ul className="space-y-1.5">
                {(pageSections.sources_detail ?? []).map((s) => (
                  <li key={s.url}>
                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-xs text-accent-ink hover:underline inline-flex items-center gap-1 break-all">
                      <ExternalLink className="h-3 w-3 shrink-0" aria-hidden />{s.title || s.url}
                    </a>
                  </li>
                ))}
                {(pageSections.sources_detail ?? []).length === 0 && (pageSections.sources ?? []).map((url) => (
                  <li key={url}>
                    <a href={url} target="_blank" rel="noopener noreferrer" className="text-xs text-accent-ink hover:underline break-all">{url}</a>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <p className="panel p-4 text-xs text-muted leading-relaxed">
              Esta nota todavía no cita fuentes: sirve para orientarse, conviene contrastar lo importante.{' '}
              <Link to="/status" className="text-accent-ink hover:underline">Estado del mapa</Link>
            </p>
          )}

        </aside>
      </div>
    </div>
  );
}