/** /chat — chat client (Layer 20b) + chat↔graph bridge (spec §8.7).
 * Explicit states: available / degraded / unavailable. Visible provenance.
 * Each query links entities of the release and activates the graph live:
 * "relación entre Frontend y Backend" highlights those connections; "HTTP y DNS"
 * traces the path; a concept opens its neighborhood. The intent is resolved on the
 * client against documented data (it works even if the backend is a stub).
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertTriangle, MessageSquare, Network, Send, WifiOff, X } from 'lucide-react';
import {
  probeChatAvailability, sendChat, ChatApiError,
  type ChatAvailability, type ChatTrace, type ChatTurn,
} from '../services/api';
import { ProvenanceBadge, Spinner } from '../components/ui';
import { useRecordView } from '../hooks/useExploration';
import { useGsapEntrance } from '../hooks/useGsapEntrance';
import { useRelease } from '../lib/release';
import { buildAdjacency, edgesAlongPath, neighborsOf, shortestPath } from '../lib/graph';
import { linkEntities, deriveAction, actionToUrl, actionVerb, type GraphAction } from '../services/chatBridge';
import GraphCanvas from '../components/GraphCanvas';
import { buildObsidianGraph } from '../lib/obsidianGraph';

const CHAT_TURNS_KEY = 'ikm-chat-turns';

function loadPersistedTurns(): ChatTurn[] {
  try {
    const raw = sessionStorage.getItem(CHAT_TURNS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (t): t is ChatTurn =>
        !!t && ((t as ChatTurn).role === 'user' || (t as ChatTurn).role === 'assistant') && typeof (t as ChatTurn).text === 'string',
    );
  } catch {
    return [];
  }
}

const SUGGESTIONS = [
  'Quiero construir una app de logística con IA, ¿qué hay que aprender?',
  '¿Cómo se relacionan Frontend y Backend?',
  'Camino entre HTTP y DNS',
  'Explorá AI / ML Fundamentals',
];

function AvailabilityChip({ state, onRetry }: { state: ChatAvailability; onRetry: () => void }) {
  if (state === 'comprobando') {
    return <span className="chip bg-raised/80 text-muted border border-line/50"><Spinner className="h-3 w-3" /> Comprobando backend…</span>;
  }
  if (state === 'disponible') {
    return <span className="chip bg-emerald-400/15 text-emerald-600 dark:text-emerald-300 border border-emerald-400/30">● Chat disponible</span>;
  }
  if (state === 'degradado') {
    return (
      <span className="chip bg-amber-400/15 text-amber-600 dark:text-amber-300 border border-amber-400/30">
        <AlertTriangle className="h-3 w-3" aria-hidden /> Chat degradado: responde sin verificar en las notas
      </span>
    );
  }
  return (
    <button className="chip bg-raised/80 text-muted border border-line/50 hover:text-ink" onClick={onRetry}>
      <WifiOff className="h-3 w-3" aria-hidden /> Chat no disponible · reintentar
    </button>
  );
}

const METHOD: Record<string, string> = {
  embeddings: 'por significado y por palabras',
  questions: 'por palabras y preguntas de ejemplo',
  none: 'por palabras',
};

function HowItWasMade({ trace }: { trace: ChatTrace }) {
  if (trace.passages === undefined) return null;
  const downgraded = trace.downgraded ?? 0;
  return (
    <details className="mt-2.5 text-xs text-muted whitespace-normal">
      <summary className="cursor-pointer text-faint hover:text-ink">Cómo se armó esta respuesta</summary>
      <ol className="mt-2 list-decimal pl-4 space-y-1">
        <li>{trace.named?.length ? `Conceptos nombrados: ${trace.named.join(', ')}.` : 'La pregunta no nombra ningún concepto del mapa.'}</li>
        <li>Se buscó {METHOD[trace.method ?? 'none'] ?? METHOD.none}: {trace.passages} pasajes y {trace.relations} relaciones.</li>
        <li>El modelo respondió con ese material y citó {trace.cited} {trace.cited === 1 ? 'pasaje' : 'pasajes'}.</li>
        <li>{downgraded ? `El código quitó la etiqueta «documentado» a ${downgraded} ${downgraded === 1 ? 'afirmación' : 'afirmaciones'} sin cita válida.` : 'El código comprobó que las citas existen.'}</li>
      </ol>
    </details>
  );
}

function ChatTurnBubble({ turn, animateEntrance }: { turn: ChatTurn; animateEntrance: boolean }) {
  const ref = useGsapEntrance<HTMLDivElement>([], { y: 10, duration: 0.22, enabled: animateEntrance });
  return (
    <div ref={ref} className={`flex ${turn.role === 'user' ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
        turn.role === 'user' ? 'bg-accent text-on-accent rounded-br-md' : 'panel rounded-bl-md'
      }`}>
        {turn.text}
        {turn.role === 'assistant' && (
          <div className="mt-2.5 flex flex-wrap gap-1.5 items-center">
            {(turn.provenance ?? []).map((p: any, j: number) => <ProvenanceBadge key={j} kind={p.kind} />)}
            {turn.degraded && (
              <span className="chip bg-amber-400/15 text-amber-600 dark:text-amber-300 border border-amber-400/30">
                <AlertTriangle className="h-3 w-3" aria-hidden /> degradado
              </span>
            )}
          </div>
        )}
        {(turn.concepts ?? []).length > 0 && (
          <nav aria-label="Fichas relacionadas" className="mt-2.5 flex flex-wrap gap-1.5">
            {turn.concepts!.map((c) => (
              <Link key={c.uid} to={`/kb/c/${c.uid}/${c.slug}`} className="chip bg-raised/80 text-accent-ink border border-line/50 hover:border-accent/50">
                {c.title}
              </Link>
            ))}
          </nav>
        )}
        {turn.planGoal && (
          <Link to="/plan" state={{ goal: turn.planGoal }} className="btn-primary mt-3 !py-1.5 text-xs">Armar un plan con esto</Link>
        )}
        {turn.trace && <HowItWasMade trace={turn.trace} />}
        {turn.note && <p className="mt-2 text-[11px] text-faint">{turn.note}</p>}
      </div>
    </div>
  );
}

function SuggestionChip({ text, delay, onPick }: { text: string; delay: number; onPick: () => void }) {
  const ref = useGsapEntrance<HTMLButtonElement>([], { y: 8, duration: 0.22, delay });
  return (
    <button
      ref={ref}
      className="panel block w-full text-left px-4 py-3 text-sm text-muted hover:text-ink hover:border-line transition-colors"
      onClick={onPick}
    >
      {text}
    </button>
  );
}

export default function Chat() {
  const { graph, bootstrap, areas } = useRelease();
  const navigate = useNavigate();
  const [availability, setAvailability] = useState<ChatAvailability>('comprobando');
  const [turns, setTurns] = useState<ChatTurn[]>(loadPersistedTurns);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [action, setAction] = useState<GraphAction | null>(null);
  const [showGraph, setShowGraph] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  // Bubbles already persisted on mount do not animate (like the previous initial={false}).
  const initialTurnCountRef = useRef(turns.length);
  const actionBannerRef = useGsapEntrance<HTMLDivElement>([action], { y: 8, duration: 0.22, enabled: Boolean(action) });

  // Persist the conversation in the session (§6.3): a reload keeps it.
  useEffect(() => {
    try {
      if (turns.length > 0) sessionStorage.setItem(CHAT_TURNS_KEY, JSON.stringify(turns));
      else sessionStorage.removeItem(CHAT_TURNS_KEY);
    } catch { /* no storage: conversation in memory only */ }
  }, [turns]);

  useRecordView(null, '');

  const adj = useMemo(() => buildAdjacency(graph), [graph]);
  // §5.3: the chat panel uses the 2D Obsidian graph, sensitive to the context.
  const obsidianGraph = useMemo(() => buildObsidianGraph(graph, areas), [graph, areas]);

  // Graph action derived from the last query (documented entities).
  const graphView = useMemo(() => {
    if (!action) return { highlightUids: null as Set<string> | null, highlightEdgeUids: null as Set<string> | null, highlightAreas: null as Set<string> | null, focusUid: null as string | null };
    switch (action.kind) {
      case 'path': {
        const path = shortestPath(adj, action.from, action.to);
        if (!path) return { highlightUids: new Set([action.from, action.to]), highlightEdgeUids: null, highlightAreas: null, focusUid: action.from };
        return { highlightUids: new Set(path), highlightEdgeUids: new Set(edgesAlongPath(graph, path).map((e) => e.uid)), highlightAreas: null, focusUid: path[0] ?? action.from };
      }
      case 'areas':
        return { highlightUids: null, highlightEdgeUids: null, highlightAreas: new Set(action.areas), focusUid: null };
      case 'neighborhood': {
        const nbs = neighborsOf(adj, action.uid).map((n) => n.uid);
        return { highlightUids: new Set([action.uid, ...nbs]), highlightEdgeUids: null, highlightAreas: null, focusUid: action.uid };
      }
      case 'area':
        return { highlightUids: null, highlightEdgeUids: null, highlightAreas: new Set([action.area]), focusUid: null };
    }
  }, [action, adj, graph]);

  const probe = () => {
    setAvailability('comprobando');
    probeChatAvailability().then(setAvailability);
  };

  useEffect(() => {
    probe();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [turns, sending]);

  const submit = async (text: string) => {
    const message = text.trim();
    if (!message || sending) return;
    // Chat↔graph bridge: link entities and activate the graph (even if the
    // backend is missing, visual exploration works with the release data).
    const ent = linkEntities(message, bootstrap.concepts, areas);
    const act = deriveAction(message, ent);
    if (act) { setAction(act); setShowGraph(true); }

    if (availability === 'no-disponible') {
      setError('El backend de chat no está corriendo. Podés explorar el grafo de todos modos.');
      return;
    }
    setError(null);
    setInput('');
    const nextTurns: ChatTurn[] = [...turns, { role: 'user', text: message }];
    setTurns(nextTurns);
    setSending(true);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const reply = await sendChat(message, turns, controller.signal);
      setTurns([...nextTurns, {
        role: 'assistant', text: reply.text || '(respuesta vacía)',
        concepts: reply.concepts, provenance: reply.provenance, degraded: reply.degraded, note: reply.note, planGoal: reply.planGoal, trace: reply.trace,
      }]);
    } catch (e) {
      if (controller.signal.aborted) {
        setError('Envío cancelado.');
      } else {
        const base = e instanceof ChatApiError ? (e as ChatApiError).message : 'No se pudo contactar al backend de chat.';
        // login required: a clear message, without a dead end (§6.3).
        const msg = e instanceof ChatApiError && (e as ChatApiError).code === 'requiere-login'
          ? `${base} Mientras tanto podés seguir explorando el mapa y el grafo.`
          : base;
        setError(msg);
        if (e instanceof ChatApiError && (e as ChatApiError).code === 'red') { setAvailability('no-disponible'); }
      }
    } finally {
      abortRef.current = null;
      setSending(false);
      inputRef.current?.focus();
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void submit(input);
    }
  };

  return (
    <div className="h-[calc(100vh-3.5rem)] flex flex-col">
      <header className="px-4 sm:px-6 py-3 border-b border-line/50 flex items-center gap-3 flex-wrap shrink-0">
        <h1 className="text-lg font-bold inline-flex items-center gap-2">
          <MessageSquare className="h-5 w-5 text-accent-ink" aria-hidden /> Chat
        </h1>
        <AvailabilityChip state={availability} onRetry={probe} />
        {turns.length > 0 && (
          <button
            className="btn-ghost !py-1.5 !text-xs"
            onClick={() => { initialTurnCountRef.current = 0; setTurns([]); setAction(null); setError(null); }}
          >
            Limpiar
          </button>
        )}
        <button
          className={`btn-ghost !py-1.5 !text-xs ml-auto hidden lg:inline-flex ${showGraph ? '!border-accent/50 !text-accent-ink' : ''}`}
          onClick={() => setShowGraph((s) => !s)}
          aria-pressed={showGraph}
        >
          <Network className="h-3.5 w-3.5" aria-hidden /> {showGraph ? 'Ocultar grafo' : 'Mostrar grafo'}
        </button>
      </header>

      <div className="flex-1 flex min-h-0">
        {/* Chat column */}
        <div className="flex flex-col min-h-0 w-full lg:w-[400px] lg:shrink-0 lg:border-r border-line/50">
          <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4" aria-live="polite" aria-label="Conversación">
            {turns.length === 0 && (
              <div className="space-y-2">
                <p className="text-xs text-faint uppercase tracking-wide font-semibold">Probá preguntando</p>
                {SUGGESTIONS.map((s, i) => (
                  <SuggestionChip key={s} text={s} delay={i * 0.05} onPick={() => void submit(s)} />
                ))}
                <p className="text-[11px] text-faint pt-1">
                  El chat activa el grafo: nombrá conceptos o áreas y mirá cómo se resaltan sus conexiones.
                  Los mensajes se envían a servicios de IA. <Link to="/privacy" className="underline underline-offset-2 hover:text-ink">Privacidad</Link>
                </p>
              </div>
            )}

            {turns.map((t, i) => (
              <ChatTurnBubble key={i} turn={t} animateEntrance={i >= initialTurnCountRef.current} />
            ))}

            {sending && (
              <div className="flex justify-start animate-pulse">
                <div className="panel rounded-2xl rounded-bl-md px-4 py-3 inline-flex items-center gap-2 text-sm text-muted">
                  <Spinner className="h-4 w-4" /> Pensando…
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Graph action banner */}
          {action && (
            <div
              ref={actionBannerRef}
              className="mx-4 mb-2 panel px-3.5 py-2.5 flex items-center gap-2.5 border-accent/30"
            >
              <Network className="h-4 w-4 text-accent-ink shrink-0" aria-hidden />
              <span className="text-xs flex-1 min-w-0">
                <span className="text-faint">{actionVerb(action)} </span>
                <span className="font-medium text-ink">{action.label}</span>
              </span>
              <button className="btn-primary !py-1 !px-2.5 !text-[11px] shrink-0" onClick={() => navigate(actionToUrl(action))}>
                Abrir
              </button>
              <button className="btn-ghost !p-1 shrink-0" onClick={() => setAction(null)} aria-label="Quitar acción">
                <X className="h-3 w-3" aria-hidden />
              </button>
            </div>
          )}

          {error && (
            <p role="alert" className="mx-4 mb-2 text-xs text-amber-600 dark:text-amber-300 bg-amber-400/10 border border-amber-400/30 rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          <form className="px-4 pb-3 shrink-0" onSubmit={(e) => { e.preventDefault(); void submit(input); }}>
            <div className="panel flex items-end gap-2 p-2.5 focus-within:ring-2 focus-within:ring-accent/70">
              <textarea
                ref={inputRef}
                rows={1}
                maxLength={800}
                className="flex-1 bg-transparent resize-none outline-none text-sm px-2 py-1.5 max-h-32 placeholder:text-faint"
                placeholder="Escribí tu pregunta… (Enter envía)"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                aria-label="Mensaje para el chat"
                disabled={sending}
              />
              {sending && (
                <button
                  type="button"
                  className="btn-ghost !p-2.5 shrink-0"
                  onClick={() => abortRef.current?.abort()}
                  aria-label="Cancelar envío"
                >
                  <X className="h-4 w-4" aria-hidden />
                </button>
              )}
              <button
                type="submit"
                className="btn-primary !p-2.5 shrink-0 disabled:opacity-40 disabled:cursor-not-allowed"
                disabled={sending || !input.trim()}
                aria-label="Enviar mensaje"
              >
                <Send className="h-4 w-4" aria-hidden />
              </button>
            </div>
          </form>
        </div>

        {/* Live graph panel (desktop) */}
        {showGraph && (
          <div className="hidden lg:flex flex-1 min-w-0 relative flex-col">
            <GraphCanvas
              className="flex-1 bg-canvas"
              nodes={obsidianGraph.nodes}
              edges={obsidianGraph.edges}
              obsidian
              highlightUids={graphView!.highlightUids}
              highlightEdgeUids={graphView!.highlightEdgeUids}
              highlightAreas={graphView!.highlightAreas}
              focusUid={graphView!.focusUid}
              onSelect={(uid: string | null) => uid && navigate(`/graph/view/${uid}`)}
            />
            <div className="absolute left-3 top-3 panel px-3 py-1.5 text-[11px] text-muted max-w-[70%] flex items-center gap-2">
              <span>
                {action
                  ? <><span className="text-accent-ink font-medium">{action.label}</span> · click en un nodo para abrir su vecindad</>
                  : <>Nombrá conceptos o áreas en el chat para activar sus conexiones</>}
              </span>
              <Link
                to={action ? actionToUrl(action) : '/graph'}
                className="btn-ghost !py-1 !px-2 !text-[11px] shrink-0"
              >
                Ver en el grafo
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
