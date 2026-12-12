/** Landing pública en "/" — fuera del Shell y sin datos del release
 * (contenido estático).Estructura por cadena narrativa (skill
 * landing-page-principles): promesa → problema → mecanismo → prueba →
 * fit → FAQ → cierre, con la unidad de conversión repetida verbatim. */
import { Link } from 'react-router-dom';
import { ArrowRight, BookOpen, MessageSquare, Network } from 'lucide-react';
import { useScrollMotion } from '../hooks/useScrollMotion';
import GenerativeCanvas from '../components/features/GenerativeCanvas';

const MICROCOPIA = 'Gratis · Sin cuenta · Sin backend para navegar';

const MECANISMO = [
  {
    n: '01',
    icon: BookOpen,
    title: 'Explorá por área',
    text: 'Entrá por tu área en el árbol lateral y avanzá concepto a concepto.',
    momento: 'El árbol muestra cuántos conceptos hay en cada área.',
  },
  {
    n: '02',
    icon: Network,
    title: 'Seguí una conexión',
    text: 'Tocá una línea y leé por qué esos dos conceptos se relacionan, con la explicación citada del vault.',
    momento: 'Podés seguir una conexión hasta llegar a otra área.',
  },
  {
    n: '03',
    icon: MessageSquare,
    title: 'Preguntá al chat',
    text: 'Escribí una pregunta y mirá cómo el grafo resalta los conceptos que nombrás. Cada respuesta muestra de dónde sale.',
    momento: 'Con el backend apagado, el grafo del chat igual resalta esos conceptos.',
  },
];

const PRUEBAS = [
  {
    to: '/concepts',
    nombre: 'Fichas completas',
    detalle: '10 secciones por concepto. Cada sección muestra si su contenido está verificado.',
  },
  {
    to: '/graph',
    nombre: 'El grafo',
    detalle: '255 nodos y 472 conexiones navegables en 2D y 3D, con camino más corto entre conceptos.',
  },
  {
    to: '/chat',
    nombre: 'Chat con procedencia',
    detalle: 'Respuestas ancladas en las notas, cada una con su etiqueta de origen.',
  },
];

const FAQ = [
  {
    q: '¿Necesito una cuenta?',
    a: 'No. Sin registro ni tracking: abrís el mapa y explorás. El detalle está en la política de privacidad.',
  },
  {
    q: '¿De dónde salen los conceptos?',
    a: 'De un vault de estudio privado: 255 conceptos en 10 áreas, cada ficha con sus fuentes visibles.',
  },
  {
    q: '¿El chat inventa respuestas?',
    a: 'No debería: responde desde las notas y muestra de dónde sale cada respuesta. Si el backend no está corriendo, el chat lo avisa. El mapa se puede seguir usando sin él.',
  },
  {
    q: '¿Cómo se construyó?',
    a: 'Un pipeline lee el vault, resuelve sus enlaces y publica un release estático. Si el vault y la configuración no cambian, el mapa publicado tampoco cambia.',
  },
  {
    q: '¿Puedo reutilizarlo?',
    a: 'El mapa se publica como proyecto personal bajo licencia MIT. El vault de origen es privado y no se distribuye.',
  },
];

function Eyebrow({ children }: { children: string }) {
  return (
    <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-3">{children}</p>
  );
}

export default function Landing() {
  // Motion GSAP + Lenis gateado (skills motion-*): con reduced-motion o tier
  // static el hook no toca nada y el contenido se ve completo. La escena del
  // problema conserva su CSS por grupos bajo `.is-visible`.
  const rootRef = useScrollMotion({ lenis: true });

  return (
    <div ref={rootRef} className="min-h-screen">
      <GenerativeCanvas className="fixed inset-0 z-0 h-full w-full pointer-events-none opacity-40 max-sm:opacity-60" />
      <div className="relative z-10">
      {/* Nav: logo + anclas + CTA outline (el CTA lleno vive en la pagina) */}
      <header className="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex items-center gap-2.5">
        <span className="h-9 w-9 rounded-xl bg-gradient-to-br from-orange-600 to-amber-400 flex items-center justify-center shadow-glow shrink-0">
          <Network className="h-5 w-5 text-on-accent" aria-hidden />
        </span>
        <span className="font-semibold">IT Knowledge Map</span>
        <nav aria-label="Secciones de la landing" className="ml-auto hidden md:flex items-center gap-5 text-sm text-muted">
          <a className="hover:text-ink" href="#como-funciona">Cómo funciona</a>
          <a className="hover:text-ink" href="#prueba">Contenido</a>
          <a className="hover:text-ink" href="#faq">FAQ</a>
        </nav>
        <Link
          to="/concepts"
          className="ml-auto md:ml-5 btn-ghost !rounded-full !border !border-accent/50 !text-accent-ink !px-4 !py-1.5 !text-xs shrink-0"
        >
          Explorar el mapa
        </Link>
      </header>

      <main className="max-w-5xl mx-auto px-4 sm:px-6">
        {/* Hero: promesa + unidad de conversion */}
        <section className="relative text-center pt-12 pb-16">
          <div
            aria-hidden
            className="hero-aurora absolute inset-x-0 -top-10 h-72 pointer-events-none"
            style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.18), transparent)' }}
          />
          <div data-hero-drift className="relative">
          <p className="relative text-[11px] font-bold uppercase tracking-[0.18em] text-accent-ink mb-5">
            255 conceptos · 472 relaciones · 10 áreas
          </p>
          <h1 className="relative text-4xl sm:text-6xl font-bold tracking-tight mb-6">
            IT{' '}
            <span className="relative inline-block whitespace-nowrap">
              Knowledge Map
              <svg
                aria-hidden="true"
                className="absolute left-0 -bottom-2 w-full text-accent"
                viewBox="0 0 300 12"
                preserveAspectRatio="none"
              >
                <path d="M3 9 C 90 2, 210 2, 297 8" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
              </svg>
            </span>
          </h1>
          <p className="relative text-muted max-w-2xl mx-auto leading-relaxed text-base sm:text-lg">
            Un mapa de cómo se relacionan 255 conceptos de una carrera IT,
            construido desde un vault de estudio real.
          </p>
          <div className="relative mt-9">
            <Link data-magnetic to="/concepts" className="btn-primary !rounded-full !px-7 !py-3 text-base">
              Explorar el mapa
            </Link>
            <p className="mt-3 text-xs text-faint">{MICROCOPIA}</p>
            <p className="mt-2 text-sm">
              <Link to="/graph" className="text-accent-ink underline-offset-2 hover:underline">
                o mirá el grafo <ArrowRight className="inline h-3.5 w-3.5" aria-hidden />
              </Link>
            </p>
          </div>
          </div>
        </section>

        {/* Problema: la escena enactua el fallo (notas isla -> conectadas) */}
        <section className="grid gap-8 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] items-center pb-20" aria-labelledby="problema-titulo">
          <div data-reveal>
            <Eyebrow>El problema</Eyebrow>
            <h2 id="problema-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-4">
              Las notas no muestran cómo se conectan
            </h2>
            <p className="text-muted leading-relaxed mb-3">
              Guardás cada tema en su nota: prolija, completa, con sus fuentes. Pero al rato
              querés saber cómo se conecta HTTP con DNS, o qué separa a TCP de UDP, y las
              notas, solas, no dialogan.
            </p>
            <p className="text-muted leading-relaxed">
              Para entender un concepto, ayuda ver con qué otros se conecta. Este mapa
              muestra esas relaciones.
            </p>
          </div>
          <div data-reveal className="panel p-4" aria-label="Diagrama: conceptos aislados que se conectan">
            <svg viewBox="0 0 340 200" className="w-full h-auto" role="img" aria-label="HTTP, DNS, TCP e IP conectados por relaciones">
              <line className="scene-link" x1="70" y1="55" x2="165" y2="95" stroke="currentColor" strokeWidth="1.5" style={{ transitionDelay: '250ms' }} />
              <line className="scene-link text-accent" x1="165" y1="95" x2="265" y2="55" stroke="currentColor" strokeWidth="1.5" style={{ transitionDelay: '450ms' }} />
              <line className="scene-link" x1="165" y1="95" x2="120" y2="150" stroke="currentColor" strokeWidth="1.5" style={{ transitionDelay: '650ms' }} />
              <line className="scene-link text-accent" x1="165" y1="95" x2="245" y2="150" stroke="currentColor" strokeWidth="1.5" style={{ transitionDelay: '850ms' }} />
              <line className="scene-link" x1="70" y1="55" x2="120" y2="150" stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" style={{ transitionDelay: '1050ms' }} />
              <g className="scene-node" style={{ transitionDelay: '0ms' }}>
                <circle cx="70" cy="55" r="26" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <text x="70" y="59" textAnchor="middle" fontSize="12" fill="currentColor">HTTP</text>
              </g>
              <g className="scene-node scene-hero" style={{ transitionDelay: '150ms' }}>
                <circle cx="165" cy="95" r="30" fill="none" stroke="currentColor" strokeWidth="1.5" className="text-accent" />
                <text x="165" y="99" textAnchor="middle" fontSize="12" fill="currentColor">TCP</text>
              </g>
              <g className="scene-node" style={{ transitionDelay: '300ms' }}>
                <circle cx="265" cy="55" r="26" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <text x="265" y="59" textAnchor="middle" fontSize="12" fill="currentColor">DNS</text>
              </g>
              <g className="scene-node" style={{ transitionDelay: '450ms' }}>
                <circle cx="120" cy="150" r="22" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <text x="120" y="154" textAnchor="middle" fontSize="12" fill="currentColor">IP</text>
              </g>
              <g className="scene-node" style={{ transitionDelay: '600ms' }}>
                <circle cx="245" cy="150" r="22" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <text x="245" y="154" textAnchor="middle" fontSize="12" fill="currentColor">TLS</text>
              </g>
            </svg>
            <p className="text-center text-xs text-faint mt-2">Cada línea es una relación documentada en el vault.</p>
          </div>
        </section>

        {/* Mecanismo: 3 pasos con el momento de aprobacion del lector */}
        <section id="como-funciona" className="pb-20 scroll-mt-8" aria-labelledby="mecanismo-titulo">
          <div data-reveal>
            <Eyebrow>Tres pasos</Eyebrow>
            <h2 id="mecanismo-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">
              Cómo se usa el mapa
            </h2>
          </div>
          <div data-stagger-group className="grid gap-3 sm:grid-cols-3">
            {MECANISMO.map(({ n, icon: Icon, title, text, momento }) => (
              <article key={title} data-reveal className="panel p-5">
                <div className="flex items-center justify-between mb-3">
                  <Icon className="h-5 w-5 text-accent-ink" aria-hidden />
                  <span className="text-xs font-bold tracking-[0.2em] text-accent-ink" aria-hidden>{n}</span>
                </div>
                <h3 className="font-semibold text-base mb-1.5">{title}</h3>
                <p className="text-sm text-muted leading-relaxed mb-3">{text}</p>
                <p className="text-xs font-medium text-accent-ink">{momento}</p>
              </article>
            ))}
          </div>
        </section>

        {/* Prueba: numeros falsables + superficies reales linkeadas */}
        <section id="prueba" className="pb-20 scroll-mt-8" aria-labelledby="prueba-titulo">
          <div data-reveal>
            <Eyebrow>Contenido</Eyebrow>
            <h2 id="prueba-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">
              Qué hay adentro
            </h2>
          </div>
          <dl data-reveal className="grid grid-cols-3 gap-3 mb-3 text-center">
            {[
              ['255', 'conceptos'],
              ['472', 'relaciones explicadas'],
              ['10', 'áreas'],
            ].map(([valor, etiqueta]) => (
              <div key={etiqueta} className="panel px-3 py-4">
                <dd className="text-2xl sm:text-3xl font-bold tabular-nums text-accent-ink">{valor}</dd>
                <dt className="text-xs text-muted mt-1">{etiqueta}</dt>
              </div>
            ))}
          </dl>
          <div data-stagger-group className="grid gap-3 sm:grid-cols-3">
            {PRUEBAS.map(({ to, nombre, detalle }) => (
              <Link key={to} to={to} data-reveal className="panel p-5 block hover:border-accent/40">
                <span className="font-semibold text-sm block mb-1.5">
                  {nombre} <ArrowRight className="inline h-3.5 w-3.5 text-accent-ink" aria-hidden />
                </span>
                <span className="block text-xs text-muted leading-relaxed">{detalle}</span>
              </Link>
            ))}
          </div>
        </section>

        {/* Fit: para quien si / para quien no */}
        <section className="pb-20" aria-labelledby="fit-titulo">
          <div data-reveal>
            <Eyebrow>El público</Eyebrow>
            <h2 id="fit-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">¿Para quién es?</h2>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div data-reveal className="panel p-5">
              <h3 className="font-semibold text-sm text-accent-ink mb-3">Para quién sí</h3>
              <ul className="space-y-2 text-sm text-muted leading-relaxed">
                <li><span aria-hidden className="text-accent-ink font-bold">✓ </span>Estudiás una carrera IT y querés ver el panorama completo.</li>
                <li><span aria-hidden className="text-accent-ink font-bold">✓ </span>Te preparás para entrevistas o exámenes y necesitás conectar temas.</li>
                <li><span aria-hidden className="text-accent-ink font-bold">✓ </span>Aprendés siguiendo relaciones: «¿y esto con qué se conecta?».</li>
              </ul>
            </div>
            <div data-reveal className="panel p-5">
              <h3 className="font-semibold text-sm text-faint mb-3">Para quién no</h3>
              <ul className="space-y-2 text-sm text-muted leading-relaxed">
                <li><span aria-hidden>✕ </span>Buscás la respuesta de un examen sin leer el porqué.</li>
                <li><span aria-hidden>✕ </span>Necesitás la documentación oficial de una librería.</li>
                <li><span aria-hidden>✕ </span>Querés un curso guiado paso a paso con ejercicios corregidos.</li>
              </ul>
            </div>
          </div>
        </section>

        {/* FAQ: respuestas siempre visibles, sin acordeon */}
        <section id="faq" className="pb-20 scroll-mt-8" aria-labelledby="faq-titulo">
          <div data-reveal>
            <Eyebrow>FAQ</Eyebrow>
            <h2 id="faq-titulo" data-split className="text-2xl sm:text-3xl font-bold tracking-tight mb-6">Antes de entrar</h2>
          </div>
          <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {FAQ.map(({ q, a }) => (
              <div key={q} data-reveal>
                <h3 className="font-semibold text-sm mb-1.5">
                  <span aria-hidden className="text-accent-ink font-bold">? </span>{q}
                </h3>
                <p className="text-sm text-muted leading-relaxed">{a}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Cierre: unidad de conversion repetida verbatim */}
        <section data-reveal className="text-center pb-16" aria-labelledby="cierre-titulo">
          <h2 id="cierre-titulo" data-split className="text-3xl sm:text-5xl font-bold tracking-tight mb-4">
            Empezá por un área
          </h2>
          <p className="text-muted max-w-xl mx-auto leading-relaxed mb-8">
            255 conceptos y 472 relaciones, listos para abrir. Sin cuenta y sin backend.
          </p>
          <Link data-magnetic to="/concepts" className="btn-primary !rounded-full !px-7 !py-3 text-base">
            Explorar el mapa
          </Link>
          <p className="mt-3 text-xs text-faint">{MICROCOPIA}</p>
        </section>

        <footer className="border-t border-line/50 py-6 pb-10 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-faint">
          <span>Proyecto personal · vault privado · MIT</span>
          <span className="ml-auto inline-flex gap-4">
            <a className="hover:text-ink" href="#como-funciona">Cómo funciona</a>
            <a className="hover:text-ink" href="#prueba">Contenido</a>
            <Link className="hover:text-ink" to="/privacy">Privacidad</Link>
            <Link className="hover:text-ink" to="/motion-example">Ejemplo de motion</Link>
          </span>
        </footer>
      </main>
      </div>
    </div>
  );
}
