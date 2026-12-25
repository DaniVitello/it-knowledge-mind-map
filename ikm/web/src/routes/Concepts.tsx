/** Presentation (/concepts): hero, release metrics, Areas and how to read the map. */
import { useLayoutEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, BookOpen, GraduationCap, MessageSquare, Network, Quote, Sparkles } from 'lucide-react';
import { useRelease } from '../lib/release';
import { formatCount } from '../lib/format';
import AreaCard from '../components/features/AreaCard';
import { useRecordView } from '../hooks/useExploration';
import { useScrollMotion } from '../hooks/useScrollMotion';
import { canAnimate } from '../lib/motion/gates';

/** Counts from 0 to the actual value on mount (respects reduced-motion). */
function CountUp({ to, format }: { to: number; format: (n: number) => string }) {
  const spanRef = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const el = spanRef.current;
    if (!el) return;
    if (!canAnimate()) { el.textContent = format(to); return; }
    el.textContent = format(0);
    let cancelled = false;
    let tween: { kill: () => void } | undefined;
    const settle = () => { if (!cancelled && spanRef.current) spanRef.current.textContent = format(to); };
    (async () => {
      const gsapMod = await import('gsap');
      if (cancelled || !spanRef.current) return;
      const gsap = gsapMod.default;
      const state = { v: 0 };
      tween = gsap.to(state, {
        v: to, duration: 1.2, ease: 'expo.out',
        onUpdate: () => { if (spanRef.current) spanRef.current.textContent = format(Math.round(state.v)); },
        onComplete: settle,
      });
    })().catch(settle);
    return () => { cancelled = true; tween?.kill(); };
  }, [to, format]);
  return <span ref={spanRef}>{format(to)}</span>;
}

function Stat({ value, label, format }: { value: number; label: string; format: (n: number) => string }) {
  return (
    <div className="panel px-5 py-4 text-center">
      <p className="text-2xl font-bold tabular-nums text-accent-ink"><CountUp to={value} format={format} /></p>
      <p className="text-xs text-muted mt-0.5">{label}</p>
    </div>
  );
}

export default function Concepts() {
  const { manifest, areas } = useRelease();
  useRecordView(null, '');
  const counts = manifest.counts;
  const rootRef = useScrollMotion({ lenis: false });

  return (
    <div ref={rootRef} className="max-w-6xl mx-auto px-4 sm:px-6 py-10">
      {/* Hero */}
      <section className="relative text-center mb-12">
        <div
          aria-hidden
          className="hero-aurora absolute inset-x-0 -top-10 h-64 pointer-events-none"
          style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.16), transparent)' }}
        />
        <div data-reveal>
          <p className="chip bg-accent/12 text-accent-ink border border-accent/25 mx-auto mb-4">
            <Sparkles className="h-3 w-3" aria-hidden /> Knowledge Map v2
          </p>
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight mb-4">
            IT Knowledge Map
          </h1>
          <p className="text-muted max-w-2xl mx-auto leading-relaxed">
            {formatCount(counts.concepts)} conceptos de una carrera IT, conectados por{' '}
            {formatCount(counts.relations)} relaciones documentadas. Explorá el grafo,
            leé los conceptos y seguí una ruta para aprenderlos.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 mt-7">
            <Link to="/graph" className="btn-primary !px-5 !py-2.5">
              <Network className="h-4 w-4" aria-hidden /> Explorar el grafo
            </Link>
            <Link to="/learn" className="btn-ghost !px-5 !py-2.5">
              <GraduationCap className="h-4 w-4" aria-hidden /> Qué aprender
            </Link>
            <Link to="/kb" className="btn-ghost !px-5 !py-2.5">
              <BookOpen className="h-4 w-4" aria-hidden /> Knowledge Base
            </Link>
          </div>
        </div>
      </section>

      {/* How to use it */}
      <section aria-label="Cómo se usa" className="mb-12">
        <h2 className="text-xl font-semibold mb-4">Cómo se usa</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="panel p-5">
            <Network className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">1 · Explorar el grafo</h3>
            <p className="text-xs text-muted leading-relaxed">
              Tocá un <strong className="font-semibold text-ink">nodo</strong> para abrir su ficha y su vecindad.
              Tocá una <strong className="font-semibold text-ink">línea</strong> para ver por qué dos conceptos se conectan.
              Arrastrá para moverte, rueda para zoom.
            </p>
          </div>
          <div className="panel p-5">
            <BookOpen className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">2 · Navegar la base</h3>
            <p className="text-xs text-muted leading-relaxed">
              Cada concepto tiene una ficha con 10 secciones. Usá{' '}
              <kbd className="border border-line/70 rounded px-1">Ctrl K</kbd> para buscar o recorré por Área.
              Los vecinos directos están a un clic.
            </p>
          </div>
          <div className="panel p-5">
            <MessageSquare className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">3 · Preguntar al chat</h3>
            <p className="text-xs text-muted leading-relaxed">
              El chat responde sobre lo documentado en el release. Nombrá un concepto o un Área y el
              grafo lo resalta para ver sus conexiones.
            </p>
          </div>
        </div>
      </section>

      {/* Metrics */}
      <section aria-label="Métricas del release" data-stagger-group className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-12">
        <Stat value={counts.concepts} label="Conceptos" format={formatCount} />
        <Stat value={counts.relations} label="Relaciones" format={formatCount} />
        <Stat value={counts.areas} label="Áreas" format={formatCount} />
      </section>

      {/* Areas */}
      <section aria-label="Áreas de conocimiento" className="mb-12">
        <div className="flex items-baseline justify-between mb-4">
          <h2 className="text-xl font-semibold">Áreas de conocimiento</h2>
          <Link to="/kb" className="text-sm text-accent-ink hover:underline underline-offset-2">Ver todos los conceptos</Link>
        </div>
        <div data-stagger-group className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {areas.map((a, i) => <AreaCard key={a.uid} area={a} index={i} />)}
        </div>
      </section>

      {/* How to read the map */}
      <section aria-label="Cómo leer este mapa" className="mb-8">
        <h2 className="text-xl font-semibold mb-4">Cómo leer este mapa</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="panel p-5">
            <BookOpen className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">Conceptos con 10 secciones</h3>
            <p className="text-xs text-muted leading-relaxed">
              Cada concepto tiene objetivo, ideas clave, cómo funciona, ejemplo mínimo,
              errores comunes y más. Navegá por Área o buscá con <kbd className="border border-line/70 rounded px-1">Ctrl K</kbd>.
            </p>
          </div>
          <div className="panel p-5">
            <Quote className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">Relaciones explicadas</h3>
            <p className="text-xs text-muted leading-relaxed">
              Cada relación sale de lo que dicen las fichas y se muestra con la frase que la
              sostiene. Nada se inventa: lo no documentado se etiqueta.
            </p>
          </div>
          <div className="panel p-5">
            <AlertTriangle className="h-5 w-5 text-amber-400 mb-2.5" aria-hidden />
            <h3 className="font-semibold text-sm mb-1.5">Integridad visible</h3>
            <p className="text-xs text-muted leading-relaxed">
              Las afirmaciones sin fuente llevan marca <em>sin verificar</em>. El release es
              inmutable y su hash se verifica contra el vault original.
            </p>
          </div>
        </div>
      </section>

      <footer className="text-center text-xs text-faint pt-4 border-t border-line/40">
        IT Knowledge Map · exploración local, sin cuentas ni tracking
      </footer>
    </div>
  );
}
