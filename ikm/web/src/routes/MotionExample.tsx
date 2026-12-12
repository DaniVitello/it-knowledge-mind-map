/**
 * Página ejemplo del sistema de motion GSAP + Lenis (fuera del Shell, como
 * la Landing: scroll único, sin contenedores internos que peleen con Lenis).
 * Cada sección demuestra una categoría de las skills motion-* con contenido
 * real de ikm, y el estado de los gates se muestra en vivo.
 */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, BookOpen, MessageSquare, Network } from 'lucide-react';
import { useScrollMotion } from '../hooks/useScrollMotion';
import { canAnimate, canUsePointerMotion, isFinePointer, isStaticTier, prefersReducedMotion } from '../lib/motion/gates';
import GenerativeCanvas from '../components/features/GenerativeCanvas';
import CompareSlider from '../components/features/CompareSlider';

const PASOS = [
  { icon: BookOpen, titulo: 'Explorá por área', texto: 'Entrá por tu área y avanzá concepto a concepto.' },
  { icon: Network, titulo: 'Seguí una conexión', texto: 'Tocá una línea y leé por qué se relacionan.' },
  { icon: MessageSquare, titulo: 'Preguntá al chat', texto: 'El grafo resalta los conceptos que nombrás.' },
];

function GateRow({ label, value }: { label: string; value: boolean }) {
  return (
    <div className="flex items-center justify-between py-1.5 text-sm">
      <span className="text-muted">{label}</span>
      <span aria-hidden className={`font-bold ${value ? 'text-accent-ink' : 'text-faint'}`}>{value ? 'sí' : 'no'}</span>
    </div>
  );
}

export default function MotionExample() {
  const rootRef = useScrollMotion({ lenis: true });
  const [gates, setGates] = useState({ animated: false, tierStatic: false, reduced: false, fine: false, pointer: false });

  useEffect(() => {
    setGates({
      animated: canAnimate(),
      tierStatic: isStaticTier(),
      reduced: prefersReducedMotion(),
      fine: isFinePointer(),
      pointer: canUsePointerMotion(),
    });
  }, []);

  return (
    <div ref={rootRef} className="min-h-screen relative overflow-x-clip has-generative-bg">
      <GenerativeCanvas className="fixed inset-0 z-0 h-full w-full pointer-events-none opacity-50" />
      <div className="relative z-10">
      <header className="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex items-center gap-2.5 relative z-10">
        <Link to="/" className="flex items-center gap-2.5 font-semibold">
          <span className="h-9 w-9 rounded-xl bg-gradient-to-br from-orange-600 to-amber-400 flex items-center justify-center shadow-glow shrink-0">
            <Network className="h-5 w-5 text-on-accent" aria-hidden />
          </span>
          IT Knowledge Map
        </Link>
        <span className="ml-auto text-xs font-bold uppercase tracking-[0.18em] text-accent-ink">Ejemplo de motion</span>
      </header>

      <main className="max-w-5xl mx-auto px-4 sm:px-6">
        {/* Hero: canvas generativo + split enmascarado + CTA magnético */}
        <section className="relative text-center pt-10 pb-16" aria-labelledby="motion-titulo">
          <div aria-hidden className="hero-aurora absolute inset-x-0 -top-10 h-72 pointer-events-none"
            style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.18), transparent)' }} />
          <div data-hero-drift className="relative">
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-5">GSAP · ScrollTrigger · SplitText · Lenis</p>
            <h1 id="motion-titulo" data-split className="text-4xl sm:text-6xl font-bold tracking-tight mb-6">
              Tus notas, conectadas.
            </h1>
            <p className="text-muted max-w-2xl mx-auto leading-relaxed text-base sm:text-lg">
              Esta página muestra las categorías de animación del sistema, aplicadas a
              contenido real: el canvas de fondo, el título enmascarado y el botón que
              sigue al puntero.
            </p>
            <div className="mt-9">
              <Link data-magnetic to="/concepts" className="btn-primary !rounded-full !px-7 !py-3 text-base inline-flex">
                Explorar el mapa <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <p className="mt-3 text-xs text-faint">Pasá el puntero sobre el botón: sigue con fuerza 0.3 y clamp de 12px.</p>
            </div>
          </div>
        </section>

        {/* Gates en vivo */}
        <section className="pb-20" aria-labelledby="gates-titulo">
          <div data-reveal>
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-3">Progressive enhancement</p>
            <h2 id="gates-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">Los gates de tu dispositivo</h2>
          </div>
          <div data-reveal className="panel p-5 max-w-md">
            <GateRow label="Animación decorativa (canAnimate)" value={gates.animated} />
            <GateRow label="Tier static (ahorro de datos / 2G / reduced-motion)" value={gates.tierStatic} />
            <GateRow label="Prefers-reduced-motion" value={gates.reduced} />
            <GateRow label="Puntero fino con hover" value={gates.fine} />
            <GateRow label="Magnético + Lenis permitidos" value={gates.pointer} />
            <p className="text-xs text-faint mt-3 leading-relaxed">
              Si un gate se cierra, la página se muestra completa y estática. Nada se oculta sin garantía de revelado.
            </p>
          </div>
        </section>

        {/* Stagger */}
        <section className="pb-20" aria-labelledby="stagger-titulo">
          <div data-reveal>
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-3">Stagger entrance</p>
            <h2 id="stagger-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">Las tarjetas entran en cascada</h2>
          </div>
          <div data-stagger-group className="grid gap-3 sm:grid-cols-3">
            {PASOS.map(({ icon: Icon, titulo, texto }) => (
              <article key={titulo} className="panel p-5">
                <Icon className="h-5 w-5 text-accent-ink mb-3" aria-hidden />
                <h3 className="font-semibold text-base mb-1.5">{titulo}</h3>
                <p className="text-sm text-muted leading-relaxed">{texto}</p>
              </article>
            ))}
          </div>
        </section>

        {/* Comparador CSS-var */}
        <section className="pb-20" aria-labelledby="compare-titulo">
          <div data-reveal>
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-3">CSS var como estado</p>
            <h2 id="compare-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">Una variable, tres espejos</h2>
            <p className="text-muted leading-relaxed mb-6 max-w-2xl">
              El JS escribe solo <code className="font-mono text-[13px] bg-raised/90 border border-line/50 rounded px-1.5 py-0.5">--split</code>; el CSS
              recorta la capa conectada y mueve el handle, y ARIA anuncia el mismo valor.
            </p>
          </div>
          <div data-reveal>
            <CompareSlider />
          </div>
        </section>

        {/* Parallax scrub */}
        <section className="pb-20 relative" aria-labelledby="parallax-titulo">
          <div data-float aria-hidden className="absolute -right-10 top-8 h-44 w-44 rounded-full pointer-events-none"
            style={{ background: 'radial-gradient(circle, rgb(var(--c-accent) / 0.22), transparent 70%)' }} />
          <div data-reveal className="relative">
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-3">Scroll scrub</p>
            <h2 id="parallax-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-4">El scroll es el easing</h2>
            <p className="text-muted leading-relaxed max-w-2xl">
              El halo de la derecha se desplaza al ritmo del scroll, sin easing propio:
              <code className="font-mono text-[13px] bg-raised/90 border border-line/50 rounded px-1.5 py-0.5"> fromTo + scrub: true + ease: none</code>.
              Subir invierte el recorrido exacto. El hero de arriba, en cambio, se aleja y queda como fantasma al salir.
            </p>
          </div>
        </section>

        <footer className="border-t border-line/50 py-6 pb-10 text-xs text-faint flex flex-wrap gap-x-5 gap-y-2 items-center">
          <span>Adaptación de rea-motion-audit (pagxstudio.com + fibery.com) a React Router, sin copiar valores literales.</span>
          <Link to="/" className="ml-auto hover:text-ink">← Volver a la landing</Link>
        </footer>
      </main>
      </div>
    </div>
  );
}
