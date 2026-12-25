/** /graph and /graph/view/:uid — full graph and contextual view.
 * Filters by area, path mode (BFS), quoted relations panel, list of concepts for
 * keyboard navigation (§15.5).
 * Simple views encoded in the URL: ?focus= &area= &from= &to= (§15.2).
 */
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Box, GitBranch, Maximize, Network, Palette, Square, Waypoints, X } from 'lucide-react';
import { useRelease, useRelations } from '../lib/release';
import { buildAdjacency, edgesAlongPath, neighborsOf, shortestPath, subgraphAround } from '../lib/graph';
import GraphCanvas from '../components/GraphCanvas';
import GraphNav, { type GraphNavControls } from '../components/GraphNav';
const Graph3D = lazy(() => import('../components/features/Graph3D'));
import RelationCard from '../components/features/RelationCard';
import { AreaBadge } from '../components/ui';
import { areaColor, relationTypeLabel } from '../lib/format';
import { cleanExplanationText } from '../lib/wikilinks';
import { matchesConcept } from '../lib/search';
import { ESSENTIAL_DEPTH, learningPath } from '../lib/learning';
import { useLearning } from '../hooks/useLearning';
import { useRecordView } from '../hooks/useExploration';
import type { ConceptIndexEntry } from '../lib/types';
import type { RelationType } from '@contracts/index';
import { buildObsidianGraph } from '../lib/obsidianGraph';
import { useObsidianColors } from '../lib/obsidianColors';
import ObsidianColorPanel from '../components/features/ObsidianColors';

function ConceptSelect({ value, onChange, concepts, areas, label }: {
  value: string;
  onChange: (uid: string) => void;
  concepts: ConceptIndexEntry[];
  areas: { uid: string; name: string }[];
  label: string;
}) {
  return (
    <select
      className="input !py-1.5 !text-xs max-w-[180px]"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      aria-label={label}
    >
      <option value="">Elegí un concepto…</option>
      {areas.map((a) => (
        <optgroup key={a.uid} label={a.name}>
          {concepts.filter((c) => c.area_uid === a.uid).map((c) => (
            <option key={c.uid} value={c.uid}>{c.title}</option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

export default function GraphPage() {
  const { uid: contextUid } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { graph, byUid, areas, bootstrap } = useRelease();
  const { data: relations } = useRelations(true);

  const adj = useMemo(() => buildAdjacency(graph), [graph]);
  const contextual = Boolean(contextUid && byUid.has(contextUid));
  const areaFilter = params.get('area');
  const from = params.get('from') ?? '';
  const to = params.get('to') ?? '';
  const focusParam = params.get('focus');
  const viewMode = params.get('view') === '2d' ? '2d' : '3d';
  const areasParam = params.get('areas');
  const highlightAreas = useMemo(() => areasParam ? new Set(areasParam.split(',').filter(Boolean)) : null, [areasParam]);

  const [selected, setSelected] = useState<string | null>(contextUid ?? focusParam);
  const [selectedEdge, setSelectedEdge] = useState<string | null>(null);
  // The panel can be closed without losing the anchor node: `selected` stays
  // highlighted in the graph and the anchor chip allows reopening or removing it.
  const [panelVisible, setPanelVisible] = useState(true);
  const [pathMode, setPathMode] = useState(() => params.get('path') === '1' || Boolean(from && to));
  const [centerRequest, setCenterRequest] = useState<string | null>(null);
  const [fitSignal, setFitSignal] = useState(0);
  const [listFilter, setListFilter] = useState('');
  const [hintOpen, setHintOpen] = useState(true);
  // The graph's button panel starts open on desktop and closed on mobile.
  const [navDefaultOpen] = useState(() => typeof window === 'undefined' || window.matchMedia('(min-width: 1024px)').matches);
  const { colors: obsColors, setMono, setRoot, setBoss, setArea, reset: resetColors } = useObsidianColors();
  const [colorEditorOpen, setColorEditorOpen] = useState(false);
  const obsidianGraph = useMemo(() => buildObsidianGraph(graph, areas), [graph, areas]);

  // §5.1: no map mode. Overview = Obsidian graph; contextual = force neighborhood.
  const view = useMemo(
    () => (contextual ? subgraphAround(graph, adj, contextUid!, 1) : obsidianGraph),
    [obsidianGraph, contextual, contextUid, graph, adj],
  );

  // §5.2: navigation controls of the active renderer (2D or 3D) through refs.
  const canvasNavRef = useRef<GraphNavControls | null>(null);
  const graph3DNavRef = useRef<GraphNavControls | null>(null);
  const activeNav = () => (viewMode === '3d' ? graph3DNavRef.current : canvasNavRef.current);
  const navControls: GraphNavControls = {
    zoomIn: () => activeNav()?.zoomIn(),
    zoomOut: () => activeNav()?.zoomOut(),
    pan: (dx, dy) => activeNav()?.pan(dx, dy),
    fit: () => activeNav()?.fit(),
  };
  // Adjacency of the visible graph: in Obsidian mode it includes the hierarchy (root/areas).
  const viewAdj = useMemo(() => buildAdjacency(view), [view]);

  const path = useMemo(
    () => (from && to ? shortestPath(adj, from, to) : null),
    [adj, from, to],
  );
  const pathEdgeUids = useMemo(
    () => (path ? new Set(edgesAlongPath(graph, path).map((e) => e.uid)) : null),
    [path, graph],
  );
  // ?learn=uid highlights its prerequisite path; ?known=1, what is already known.
  const { prereqs, known } = useLearning();
  const learnParam = params.get('learn');
  const knownParam = params.get('known') === '1';
  const pathUids = useMemo(() => {
    if (path) return new Set(path);
    if (learnParam && byUid.has(learnParam)) return new Set(learningPath(prereqs, learnParam, ESSENTIAL_DEPTH));
    return knownParam && known.size > 0 ? known : null;
  }, [path, learnParam, knownParam, prereqs, known, byUid]);

  const selectedRelations = useMemo(() => {
    if (!relations || !selected) return [];
    return relations.filter((r) => r.source_uid === selected || r.target_uid === selected);
  }, [relations, selected]);

  const selectedEdgeRecord = useMemo(
    () => (relations && selectedEdge ? relations.find((r) => r.uid === selectedEdge) ?? null : null),
    [relations, selectedEdge],
  );

  const listConcepts = useMemo(() => {
    const all = view.nodes
      .map((n) => byUid.get(n.uid))
      .filter((c): c is ConceptIndexEntry => Boolean(c))
      .sort((a, b) => a.title.localeCompare(b.title));
    return listFilter.trim() ? all.filter((c) => matchesConcept(c, listFilter)) : all;
  }, [view, byUid, listFilter]);

  const label = contextual
    ? byUid.get(contextUid!)?.title ?? 'Grafo'
    : path
      ? `Camino: ${byUid.get(from)?.title ?? from} → ${byUid.get(to)?.title ?? to}`
      : 'Grafo completo';

  useRecordView(
    contextual
      ? { type: 'graph', uid: contextUid!, origin: 'manual' }
      : path
        ? { type: 'path', uid: from, target: to, origin: 'manual' }
        : { type: 'graph', origin: 'manual' },
    label,
  );

  // Synchronize the selection with the URL in full mode.
  const selectNode = (uid: string | null, center = false) => {
    setSelected(uid);
    setSelectedEdge(null);
    if (uid) setPanelVisible(true);
    if (center && uid) setCenterRequest(uid);
    if (!contextual) {
      const p = new URLSearchParams(params);
      if (uid) p.set('focus', uid);
      else p.delete('focus');
      setParams(p, { replace: true });
    }
  };

  // Drill-down navigation: in the neighborhood view, tapping a neighbor enters ITS neighborhood.
  const goToNeighborhood = (uid: string) => navigate(`/graph/view/${uid}`);
  const onNodeSelect = (uid: string | null) => {
    // Tapping the background (or finishing a pan) closes the panel but does NOT
    // lose the anchor: the node stays highlighted to resume from there.
    if (!uid) { setPanelVisible(false); return; }
    if (contextual && uid !== contextUid) { goToNeighborhood(uid); return; }
    selectNode(uid);
  };

  // A single setParams per gesture: consecutive calls start from the same params and overwrite each other.
  const updateParams = (changes: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) p.set(key, value);
      else p.delete(key);
    }
    setParams(p, { replace: true });
  };
  const setParam = (key: string, value: string | null) => updateParams({ [key]: value });

  useEffect(() => {
    if (contextUid) { setSelected(contextUid); setPanelVisible(true); }
  }, [contextUid]);

  // Anchored view: the swipe/scroll belongs to the graph, not the browser
  // (no pull-to-refresh or page bounce while exploring).
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prev; };
  }, []);

  const panelOpen = panelVisible && Boolean(selected || selectedEdgeRecord || path);

  // Removing the anchor is explicit (floating chip): it does not go through closing the panel.
  const clearAnchor = () => {
    setSelected(null);
    setSelectedEdge(null);
    setPanelVisible(false);
    if (!contextual) updateParams({ from: null, to: null, focus: null, learn: null, known: null });
  };
  const selectedEntry = selected ? byUid.get(selected) : undefined;
  const selectedNode = view.nodes.find((n) => n.uid === selected) ?? graph.nodes.find((n) => n.uid === selected);
  const syntheticNode = selected && !selectedEntry ? selectedNode ?? null : null;
  const syntheticNeighbors = useMemo(() => (selected ? neighborsOf(viewAdj, selected) : []), [viewAdj, selected]);
  const anchorLabel = selectedEntry?.title ?? selectedNode?.title ?? (selectedEdgeRecord ? 'Relación' : path ? 'Camino' : selected ?? '');

  return (
    <div className="h-[calc(100dvh-7.5rem)] lg:h-[calc(100dvh-3.5rem)] flex flex-col overflow-hidden overscroll-none">
      {/* Toolbar */}
      <div className="flex items-center gap-2 px-3 min-h-12 py-1.5 border-b border-line/50 bg-surface/60 flex-wrap shrink-0">
        {contextual ? (
          <>
            <button className="btn-ghost !p-1.5" onClick={() => { setSelected(contextUid ?? null); setPanelVisible(false); navigate('/graph'); }} aria-label="Volver al grafo completo conservando el ancla">
              <ArrowLeft className="h-4 w-4" />
            </button>
            <h1 className="text-sm font-semibold truncate">
              Vecindad de <span className="text-accent-ink">{byUid.get(contextUid!)?.title}</span>
            </h1>
          </>
        ) : (
          <h1 className="text-sm font-semibold inline-flex items-center gap-1.5">
            <Network className="h-4 w-4 text-accent-ink" aria-hidden />
            {path ? 'Camino más corto' : 'Grafo completo'}
            {/* graph.* = actual count of the release; view adds the Obsidian hierarchy (992 edges ≠ relations) */}
            <span className="text-faint font-normal hidden sm:inline">· {graph.nodes.length} conceptos · {graph.edges.length} relaciones</span>
          </h1>
        )}

        <div className="ml-auto flex items-center gap-2 flex-wrap">
          {!contextual && (
            <select
              className="input !py-1.5 !text-xs !w-auto"
              value={areaFilter ?? ''}
              onChange={(e) => setParam('area', e.target.value || null)}
              aria-label="Filtrar por área"
            >
              <option value="">Todas las áreas</option>
              {areas.map((a) => <option key={a.uid} value={a.uid}>{a.name}</option>)}
            </select>
          )}
          <button
            className={`btn-ghost !py-1.5 !text-xs ${pathMode ? '!border-accent/50 !text-accent-ink' : ''}`}
            onClick={() => {
              setPathMode((m) => !m);
              if (pathMode) updateParams({ from: null, to: null, path: null });
            }}
            aria-pressed={pathMode}
          >
            <GitBranch className="h-3.5 w-3.5" aria-hidden /> Camino más corto
          </button>
          <button
            className="btn-ghost !py-1.5 !text-xs"
            onClick={() => setParam('view', viewMode === '3d' ? '2d' : null)}
            aria-pressed={viewMode === '3d'}
            aria-label={viewMode === '3d' ? 'Cambiar a vista 2D' : 'Cambiar a vista 3D'}
            title={viewMode === '3d' ? 'Cambiar a vista 2D' : 'Cambiar a vista 3D'}
          >
            {viewMode === '3d' ? <Square className="h-3.5 w-3.5" aria-hidden /> : <Box className="h-3.5 w-3.5" aria-hidden />}
            {viewMode === '3d' ? '2D' : '3D'}
          </button>
          {!contextual && (
            <button
              className={`btn-ghost !py-1.5 !text-xs ${colorEditorOpen ? '!border-accent/50 !text-accent-ink' : ''}`}
              onClick={() => setColorEditorOpen((o) => !o)}
              aria-pressed={colorEditorOpen}
              title="Editar colores de los nodos"
            >
              <Palette className="h-3.5 w-3.5" aria-hidden /> Color
            </button>
          )}
          <button className="btn-ghost !py-1.5 !text-xs" onClick={() => setFitSignal((s) => s + 1)}>
            <Maximize className="h-3.5 w-3.5" aria-hidden /> Encuadrar
          </button>
        </div>
      </div>

      {/* Path selector */}
      {pathMode && !contextual && (
        <div className="flex items-center gap-2 px-3 py-2 border-b border-line/50 bg-raised/30 flex-wrap shrink-0">
          <ConceptSelect value={from} onChange={(v) => setParam('from', v || null)} concepts={bootstrap.concepts} areas={areas} label="Concepto origen" />
          <span className="text-faint text-xs" aria-hidden>→</span>
          <ConceptSelect value={to} onChange={(v) => setParam('to', v || null)} concepts={bootstrap.concepts} areas={areas} label="Concepto destino" />
          {from && to && (
            <span className="text-xs text-muted" role="status">
              {byUid.get(from)?.title ?? from} → {byUid.get(to)?.title ?? to} ·{' '}
              {path ? `${path.length - 1} saltos` : 'Sin camino'}
            </span>
          )}
        </div>
      )}

      <div className="flex-1 flex min-h-0 relative overscroll-none">
        {/* 3D (default) or 2D graph (toggle) */}
        {viewMode === '3d' ? (
          <Suspense fallback={
            <div className="flex-1 bg-canvas flex items-center justify-center text-sm text-muted">
              <span className="inline-block h-5 w-5 rounded-full border-2 border-line border-t-accent animate-spin mr-2.5" />
              Cargando grafo 3D…
            </div>
          }>
            <Graph3D
              ref={graph3DNavRef}
              className="flex-1 bg-canvas"
              nodes={view.nodes}
              edges={view.edges}
              selectedUid={selected}
              highlightUids={pathUids}
              highlightEdgeUids={pathEdgeUids}
              highlightAreas={highlightAreas}
              focusUid={contextual ? null : centerRequest}
              areaFilter={contextual ? null : areaFilter}
              fitSignal={fitSignal}
              obsidian={!contextual}
              monoColor={obsColors.mono}
              areaColors={obsColors.areas}
              onSelect={onNodeSelect}
              onEdgeSelect={(edgeUid) => { setSelectedEdge(edgeUid); setPanelVisible(true); }}
            />
          </Suspense>
        ) : (
          <GraphCanvas
            ref={canvasNavRef}
            className="flex-1 bg-canvas"
            nodes={view.nodes}
            edges={view.edges}
            selectedUid={selected}
            highlightUids={pathUids}
            highlightEdgeUids={pathEdgeUids}
            highlightAreas={highlightAreas}
            focusUid={contextual ? null : centerRequest}
            areaFilter={contextual ? null : areaFilter}
            fitSignal={fitSignal}
            obsidian={!contextual}
            monoColor={obsColors.mono}
            areaColors={obsColors.areas}
            rootColor={obsColors.root}
            bossColor={obsColors.boss}
            onSelect={onNodeSelect}
            onEdgeSelect={(edgeUid) => { setSelectedEdge(edgeUid); setPanelVisible(true); }}
          />
        )}

        {!contextual && colorEditorOpen && (
          <ObsidianColorPanel colors={obsColors} setMono={setMono} setRoot={setRoot} setBoss={setBoss} setArea={setArea} reset={resetColors} areas={areas} />
        )}

        <GraphNav controls={navControls} defaultOpen={navDefaultOpen} className={panelOpen ? 'lg:right-[21rem] max-lg:bottom-[calc(42dvh+0.75rem)]' : ''} />

        {hintOpen && (contextual ? (
          <div className="graph-hint" role="status">
            <Network className="h-3.5 w-3.5 text-accent-ink shrink-0" aria-hidden />
            <span>
              Vecindad de <strong className="font-semibold text-ink">{byUid.get(contextUid!)?.title}</strong>:{' '}
              {view.nodes.length - 1} conexiones directas. Es un recorte del mapa, no un submapa temático.{' '}
              Tocá un vecino para entrar a su vecindad.
            </span>
            <button className="text-faint hover:text-ink ml-0.5" onClick={() => setHintOpen(false)} aria-label="Cerrar ayuda">
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        ) : !panelOpen ? (
          <div className="graph-hint" role="status">
            <Waypoints className="h-3.5 w-3.5 text-accent-ink shrink-0" aria-hidden />
            <span>
              Tocá un <strong className="font-semibold text-ink">nodo</strong> para ver su ficha y su vecindad · tocá una{' '}
              <strong className="font-semibold text-ink">línea</strong> para ver la conexión
            </span>
            <button className="text-faint hover:text-ink ml-0.5" onClick={() => setHintOpen(false)} aria-label="Cerrar ayuda">
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        ) : null)}

        {/* Area legend */}
        {contextual && (
          <div className={`absolute left-2 bottom-16 lg:bottom-3 lg:left-3 panel px-2.5 py-1.5 flex flex-wrap gap-x-2.5 gap-y-1 max-w-[calc(100%-1rem)] lg:max-w-[70%] text-[10px] lg:text-[11px] ${panelOpen ? 'max-lg:hidden' : ''}`}>
            {areas.map((a) => (
              <button
                key={a.uid}
                className={`inline-flex items-center gap-1.5 hover:text-ink transition-colors ${areaFilter === a.uid ? 'text-ink font-semibold' : 'text-muted'}`}
                onClick={() => setParam('area', areaFilter === a.uid ? null : a.uid)}
                aria-pressed={areaFilter === a.uid}
              >
                <span aria-hidden className="h-2 w-2 rounded-full" style={{ backgroundColor: areaColor(a.uid) }} />
                {a.name}
              </button>
            ))}
          </div>
        )}

        {/* Anchor with the panel closed: reopens the detail or removes it, on purpose */}
        {!panelVisible && (selected || selectedEdgeRecord || path) && (
          <div className="absolute left-3 top-14 z-30 flex items-center gap-1 panel !rounded-full py-1 pl-3 pr-1">
            <button
              className="inline-flex items-center gap-1.5 text-xs font-medium min-w-0"
              onClick={() => setPanelVisible(true)}
              aria-label={`Reabrir el detalle de ${anchorLabel}`}
            >
              <span aria-hidden className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: selectedEntry ? areaColor(selectedEntry.area_uid) : 'rgb(var(--c-accent))' }} />
              <span className="truncate max-w-[42vw]">{anchorLabel}</span>
              <span aria-hidden className="text-faint font-normal shrink-0">ancla</span>
            </button>
            <button className="btn-ghost !p-1 !rounded-full shrink-0" onClick={clearAnchor} aria-label="Quitar el ancla">
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        )}

        {/* Side panel (desktop) / bottom horizontal band (mobile) */}
        {panelOpen && (
          <aside
            className="w-80 shrink-0 border-l border-line/50 bg-surface/95 backdrop-blur overflow-y-auto max-lg:absolute max-lg:inset-x-0 max-lg:bottom-0 max-lg:top-auto max-lg:w-full max-lg:max-h-[42dvh] max-lg:border-l-0 max-lg:border-t max-lg:z-30 max-lg:shadow-panel"
            aria-label="Detalle de la selección"
          >
            <div className="p-4 space-y-4">
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-sm font-semibold text-faint uppercase tracking-wide">
                  {selectedEdgeRecord ? 'Relación' : path ? 'Camino' : syntheticNode ? 'Nodo' : 'Concepto'}
                </h2>
                <button
                  className="btn-ghost !p-1"
                  onClick={() => setPanelVisible(false)}
                  aria-label="Cerrar panel conservando el ancla"
                >
                  <X className="h-3.5 w-3.5" aria-hidden />
                </button>
              </div>

              {selectedEdgeRecord && (
                <RelationCard relation={selectedEdgeRecord} />
              )}

              {selectedEntry && !selectedEdgeRecord && (
                <>
                  <div className="max-lg:flex max-lg:items-start max-lg:gap-3">
                    <div className="min-w-0 flex-1">
                      <Link
                        to={`/kb/c/${selectedEntry.uid}/${selectedEntry.slug}`}
                        className="text-lg font-bold hover:text-accent-ink leading-tight block"
                      >
                        {selectedEntry.title}
                      </Link>
                      <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                        <AreaBadge areaUid={selectedEntry.area_uid} />
                        <span className="text-xs text-faint">{selectedNode?.grado ?? 0} relaciones</span>
                      </div>
                    </div>
                  <div className="flex gap-2 max-lg:flex-col max-lg:w-28 max-lg:shrink-0">
                    <Link to={`/kb/c/${selectedEntry.uid}/${selectedEntry.slug}`} className="btn-primary !py-1.5 !text-xs flex-1">
                      Abrir ficha
                    </Link>
                    {!contextual && (
                      <Link to={`/graph/view/${selectedEntry.uid}`} title="Ver solo este concepto y sus vecinos directos" className="btn-ghost !py-1.5 !text-xs flex-1">
                        Vecindad
                      </Link>
                    )}
                  </div>
                  </div>

                  <div>
                    <h3 className="text-xs font-semibold text-faint uppercase tracking-wide mb-2">
                      Relaciones ({selectedRelations.length})
                    </h3>
                    <div className="space-y-2.5 max-lg:flex max-lg:gap-2 max-lg:space-y-0 max-lg:overflow-x-auto max-lg:-mx-4 max-lg:px-4 max-lg:pb-2 max-lg:snap-x">
                      {selectedRelations.map((r) => (
                        <div key={r.uid} className="max-lg:w-64 max-lg:shrink-0 max-lg:snap-start max-lg:rounded-xl max-lg:border max-lg:border-line/60 max-lg:bg-raised/50 max-lg:px-3">
                          <RelationCard relation={r} perspectiveUid={selectedEntry.uid} compact />
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <h3 className="text-xs font-semibold text-faint uppercase tracking-wide mb-1">Vecinos directos</h3>
                    <p className="text-[11px] text-faint mb-2">Tocá uno para entrar a su vecindad.</p>
                    <div className="flex flex-wrap gap-1.5">
                      {neighborsOf(viewAdj, selectedEntry.uid).map((nb) => {
                        const e = byUid.get(nb.uid);
                        if (!e) return null;
                        return (
                          <button
                            key={nb.uid + nb.direction}
                            className="chip bg-raised/70 border border-line/50 text-muted hover:text-accent-ink hover:border-accent/40"
                            onClick={() => goToNeighborhood(nb.uid)}
                          >
                            {e.title}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </>
              )}

              {syntheticNode && !selectedEdgeRecord && !path && (
                <div>
                  <p className="text-lg font-bold leading-tight">{syntheticNode.title}</p>
                  <p className="text-xs text-muted mt-1">{syntheticNeighbors.length} conexiones directas</p>
                  <div className="flex flex-wrap gap-1.5 mt-3">
                    {syntheticNeighbors.slice(0, 20).map((nb) => {
                      const e = byUid.get(nb.uid);
                      if (!e) return null;
                      return (
                        <button
                          key={nb.uid + nb.direction}
                          className="chip bg-raised/70 border border-line/50 text-muted hover:text-accent-ink hover:border-accent/40"
                          onClick={() => selectNode(nb.uid, true)}
                        >
                          {e.title}
                        </button>
                      );
                    })}
                  </div>
                  {syntheticNeighbors.length > 20 && (
                    <p className="text-[11px] text-faint mt-2">+ {syntheticNeighbors.length - 20} más…</p>
                  )}
                </div>
              )}

              {path && !selectedEntry && !selectedEdgeRecord && (
                <div>
                  <h3 className="text-xs font-semibold text-faint uppercase tracking-wide mb-1">
                    {byUid.get(path[0])?.title ?? path[0]} → {byUid.get(path[path.length - 1])?.title ?? path[path.length - 1]}
                    {' '}· {path.length - 1} saltos
                  </h3>
                  <p className="text-[11px] text-faint mb-2">Tocá un paso para ver y enfocar su relación.</p>
                  <ol className="space-y-1.5" aria-label="Pasos del camino">
                    {path.slice(0, -1).map((uid, i) => {
                      const next = path[i + 1];
                      const a = byUid.get(uid);
                      const b = byUid.get(next);
                      const edge = graph.edges.find(
                        (e) => (e.source === uid && e.target === next) || (e.source === next && e.target === uid),
                      );
                      const rel = edge && relations ? relations.find((r) => r.uid === edge.uid) : undefined;
                      const explText = rel?.explanation ? cleanExplanationText(rel.explanation.text) : '';
                      return (
                        <li key={`${uid}-${next}`}>
                          <button
                            className="w-full text-left panel px-3 py-2 hover:border-accent/40"
                            onClick={() => { if (edge) { setSelectedEdge(edge.uid); setPanelVisible(true); } }}
                          >
                            <span className="flex items-center gap-2">
                              <span className="text-[10px] text-faint tabular-nums">{i + 1}.</span>
                              <span className="text-sm flex-1 truncate">
                                {a?.title ?? uid} → {b?.title ?? next}
                              </span>
                              <span className="chip bg-raised/80 text-muted border border-line/50 !text-[10px]">
                                {relationTypeLabel(
                                  rel?.type ?? ((edge?.type ?? 'untyped') as RelationType),
                                  edge?.target === uid ? 'in' : 'out',
                                )}
                              </span>
                            </span>
                            {explText && (
                              <span className="block text-[11px] text-muted leading-relaxed mt-1 line-clamp-2">{explText}</span>
                            )}
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              )}
            </div>
          </aside>
        )}
      </div>

      {/* Accessible list of concepts (keyboard alternative to the canvas) */}
      <details className="border-t border-line/50 bg-surface/60 shrink-0">
        <summary className="px-4 py-2 text-xs text-muted cursor-pointer select-none hover:text-ink">
          Lista de conceptos ({listConcepts.length}): navegación por teclado sin canvas
        </summary>
        <div className="px-4 pb-3">
          <input
            className="input !py-1.5 !text-xs max-w-xs mb-2"
            placeholder="Filtrar conceptos…"
            value={listFilter}
            onChange={(e) => setListFilter(e.target.value)}
            aria-label="Filtrar lista de conceptos"
          />
          <ul className="max-h-44 overflow-y-auto grid sm:grid-cols-2 lg:grid-cols-3 gap-x-4" aria-label="Conceptos del grafo">
            {listConcepts.map((c) => (
              <li key={c.uid}>
                <button
                  className={`w-full text-left text-xs py-1 px-1.5 rounded hover:bg-raised/70 truncate ${selected === c.uid ? 'text-accent-ink font-semibold' : 'text-muted'}`}
                  onClick={() => selectNode(c.uid, true)}
                >
                  {c.title}
                </button>
              </li>
            ))}
          </ul>
        </div>
      </details>
    </div>
  );
}
