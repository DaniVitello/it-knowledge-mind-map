/** Public landing at "/" — outside the Shell and without release data (static content).
 * The page shows the product: the goal is written here, and one example is drawn as
 * the route that a plan gives. */
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Network } from 'lucide-react';
import CompareSlider from '../components/features/CompareSlider';
import { useScrollMotion } from '../hooks/useScrollMotion';
import { EXAMPLE_GAP, EXAMPLE_GOAL, EXAMPLE_TASKS } from '../lib/examplePlan';
import { areaColor } from '../lib/format';

const CTA = 'Empezar mi plan';

const MODEL_DOES = [
  'Lee el proyecto y lo separa en necesidades.',
  'Escribe las tareas y su resultado esperado.',
];
const CODE_DOES = [
  'Busca los conceptos y le da al modelo una lista cerrada.',
  'Descarta las tareas incompletas o con conceptos que no existen.',
  'Ordena las tareas según los prerrequisitos del mapa.',
  'No muestra respuestas del chat que se salen del mapa.',
];

const PLACES = [
  { to: '/graph', name: 'Grafo', detail: 'Las 1038 relaciones en 2D y 3D, con el camino más corto entre dos conceptos.' },
  { to: '/learn', name: 'Aprender', detail: 'La ruta de prerrequisitos hasta un concepto y los repasos pendientes.' },
  { to: '/chat', name: 'Chat', detail: 'Explica un concepto o cómo se conectan hasta diez, y cita de dónde sale.' },
  { to: '/concepts', name: 'Fichas', detail: '255 fichas con ejemplo mínimo, errores comunes y preguntas de repaso.' },
];

const FAQ = [
  { q: '¿Hace falta una cuenta?', a: 'No. Los planes y el avance se guardan en el navegador. Si se borran los datos del sitio, se pierden.' },
  { q: '¿Qué pasa con lo que escribo?', a: 'El proyecto y las preguntas del chat se envían a servicios de IA para poder responder. Conviene no incluir datos personales.' },
  { q: '¿Y si mi proyecto necesita algo que no está en el mapa?', a: 'El plan lo dice en una lista aparte, para buscarlo en otra fuente.' },
  { q: '¿Se puede usar sin IA?', a: 'Sí. El mapa, las rutas de aprendizaje y los planes ya guardados funcionan sin ella.' },
];

function Heading({ id, children }: { id: string; children: string }) {
  return <h2 id={id} className="text-2xl sm:text-4xl font-bold tracking-tight text-balance">{children}</h2>;
}

function GoalForm() {
  const navigate = useNavigate();
  const [goal, setGoal] = useState('');
  return (
    <form className="max-w-2xl" onSubmit={(e) => { e.preventDefault(); navigate('/plan', { state: { goal: goal.trim() } }); }}>
      <label htmlFor="landing-goal" className="block text-sm font-semibold mb-2">¿Qué quieres construir?</label>
      <textarea id="landing-goal" className="input min-h-24 resize-y !text-base" maxLength={800} value={goal}
        onChange={(e) => setGoal(e.target.value)} placeholder={EXAMPLE_GOAL} />
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
        <button type="submit" className="btn-primary !px-6 !py-3 text-base">{CTA}</button>
        <Link to="/concepts" className="text-sm text-muted underline underline-offset-4 hover:text-ink">Explorar el mapa</Link>
      </div>
      <p className="mt-4 text-sm text-faint">Gratis y sin cuenta. Antes de guardar el plan, se puede revisar y cambiar.</p>
    </form>
  );
}

/** Tasks as stops of a route, with the concepts that each one needs next to it. */
function ExampleRoute() {
  return (
    <ol data-stagger-group aria-label="Ejemplo de plan" className="mt-10">
      {EXAMPLE_TASKS.map((t, i) => (
        <li key={t.title} data-reveal className="relative grid gap-x-10 gap-y-3 pl-12 pb-10 md:grid-cols-[minmax(0,5fr)_minmax(0,4fr)]">
          <span aria-hidden className="absolute left-[15px] top-8 bottom-0 w-0.5 bg-accent/60" />
          <span aria-hidden className="absolute left-0 top-0 h-8 w-8 rounded-full bg-accent text-on-accent text-sm font-bold flex items-center justify-center">{i + 1}</span>
          <div>
            <h3 className="text-lg font-semibold leading-8">{t.title}</h3>
            <p className="text-muted leading-relaxed">Lista cuando: {t.doneWhen.charAt(0).toLowerCase() + t.doneWhen.slice(1)}</p>
          </div>
          <ul aria-label={`Conceptos de ${t.title}`} className="space-y-1.5 md:pt-1">
            {t.concepts.map((c) => (
              <li key={c.uid}>
                <Link to={`/kb/c/${c.uid}/${c.slug}`} className="inline-flex items-center gap-2.5 underline-offset-4 hover:underline">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: areaColor(c.area) }} />
                  {c.title}
                </Link>
              </li>
            ))}
          </ul>
        </li>
      ))}
      <li data-reveal className="relative pl-12">
        <span aria-hidden className="absolute left-0 top-0 h-8 w-8 rounded-full border-2 border-dashed border-muted" />
        <h3 className="text-lg font-semibold leading-8">{EXAMPLE_GAP}</h3>
        <p className="text-muted leading-relaxed">El mapa no lo cubre. El plan lo avisa en lugar de inventarlo.</p>
      </li>
    </ol>
  );
}

function Duties({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="font-semibold mb-3">{title}</h3>
      <ul className="space-y-2.5 text-muted leading-relaxed">{items.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

export default function Landing() {
  // Only the route moves. With reduced motion everything is visible from the start.
  const rootRef = useScrollMotion({ lenis: true });
  return (
    <div ref={rootRef} className="min-h-screen">
      <header className="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex items-center gap-2.5">
        <span className="h-9 w-9 rounded-xl bg-gradient-to-br from-orange-600 to-amber-400 flex items-center justify-center shrink-0">
          <Network className="h-5 w-5 text-on-accent" aria-hidden />
        </span>
        <span className="font-semibold">IT Knowledge Map</span>
        <nav aria-label="Secciones de la landing" className="ml-auto hidden sm:flex items-center gap-6 text-sm text-muted">
          <a className="hover:text-ink" href="#ejemplo">Ejemplo</a>
          <a className="hover:text-ink" href="#como-se-arma">Cómo se arma</a>
          <a className="hover:text-ink" href="#mapa">El mapa</a>
        </nav>
      </header>

      <main className="max-w-5xl mx-auto px-4 sm:px-6 space-y-24 sm:space-y-32">
        <section className="pt-10 sm:pt-20">
          <h1 className="text-4xl sm:text-6xl font-bold tracking-tight leading-[1.05] text-balance max-w-4xl">
            De lo que quieres construir a la primera tarea
          </h1>
          <p className="mt-6 mb-10 max-w-2xl text-lg text-muted leading-relaxed">
            Describe un proyecto de IT y recibe un plan: qué hacer, en qué orden y qué conceptos
            aprender para cada paso.
          </p>
          <GoalForm />
        </section>

        <section id="ejemplo" className="scroll-mt-8" aria-labelledby="ejemplo-titulo">
          <Heading id="ejemplo-titulo">Así se ve un plan</Heading>
          <p className="mt-4 max-w-2xl text-muted leading-relaxed">Para «{EXAMPLE_GOAL}». Cada concepto abre su ficha.</p>
          <ExampleRoute />
        </section>

        <section aria-labelledby="hoy-titulo" className="grid gap-x-16 gap-y-6 md:grid-cols-2">
          <Heading id="hoy-titulo">Una tarea a la vez</Heading>
          <div className="space-y-4 text-muted leading-relaxed max-w-prose">
            <p>El plan muestra la tarea de hoy y bloquea las que dependen de ella. Para terminarla hay que anotar qué la demuestra: un enlace, una captura o una frase.</p>
            <p>Si algo no sale, «No puedo avanzar» crea una tarea más chica sobre el concepto que falta y deja la otra en espera.</p>
          </div>
        </section>

        <section id="como-se-arma" className="scroll-mt-8" aria-labelledby="arma-titulo">
          <Heading id="arma-titulo">La IA escribe, el código decide</Heading>
          <p className="mt-4 mb-10 max-w-2xl text-muted leading-relaxed">
            Un modelo de lenguaje puede inventar. Por eso aquí solo redacta: lo que se puede
            comprobar lo resuelve el código, y cada plan muestra cómo se armó.
          </p>
          <div className="grid gap-10 md:grid-cols-2">
            <Duties title="El modelo" items={MODEL_DOES} />
            <Duties title="El código" items={CODE_DOES} />
          </div>
          {/* Measured in src/test/retrieval-quality.test.ts, which fails if it drops. */}
          <p className="mt-10 max-w-2xl leading-relaxed">
            La búsqueda entiende preguntas que no nombran el concepto: encuentra la ficha correcta en 41
            de 42 casos de prueba. Buscando solo por palabras eran 17.
          </p>
        </section>

        <section id="mapa" className="scroll-mt-8" aria-labelledby="mapa-titulo">
          <div className="grid gap-10 md:grid-cols-2 items-center">
            <div>
              <Heading id="mapa-titulo">Detrás hay un mapa de 255 conceptos</Heading>
              <p className="mt-4 text-muted leading-relaxed">
                Son notas de estudio propias, en 10 áreas y con 1038 relaciones. Cada relación dice
                qué une a dos conceptos, y de ahí sale el orden de los planes.
              </p>
            </div>
            <CompareSlider />
          </div>
          <dl className="mt-12 grid gap-x-10 gap-y-6 sm:grid-cols-2">
            {PLACES.map((p) => (
              <div key={p.to}>
                <dt><Link to={p.to} className="font-semibold underline underline-offset-4 decoration-accent hover:text-accent-ink">{p.name}</Link></dt>
                <dd className="mt-1.5 text-muted leading-relaxed">{p.detail}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="faq-titulo">
          <Heading id="faq-titulo">Preguntas frecuentes</Heading>
          <div className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2">
            {FAQ.map(({ q, a }) => (
              <div key={q}>
                <h3 className="font-semibold mb-1.5">{q}</h3>
                <p className="text-muted leading-relaxed">{a}</p>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="cierre-titulo" className="pb-8">
          <Heading id="cierre-titulo">El primer paso es describirlo</Heading>
          <Link to="/plan" className="btn-primary mt-6 !px-6 !py-3 text-base">{CTA}</Link>
        </section>
      </main>

      <footer className="max-w-5xl mx-auto px-4 sm:px-6 border-t border-line/50 mt-16 py-6 pb-10 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-faint">
        <span>Proyecto personal con licencia MIT. Las notas de origen son privadas.</span>
        <Link className="sm:ml-auto hover:text-ink" to="/privacy">Privacidad</Link>
      </footer>
    </div>
  );
}
