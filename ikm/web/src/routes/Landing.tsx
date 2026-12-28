/** Public landing at "/" — outside the Shell and without release data (static content).
 * It attracts (the threads of the hero), explains (the connections that become steps, and
 * who decides what) and hands over: the button leads to a plan already on its way. */
import '@fontsource-variable/overpass/wght.css';
import { useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Lock, Network } from 'lucide-react';
import { ConceptMapCanvas, ThreadsCanvas } from '../components/features/LandingDrawings';
import { markOnboarded } from '../hooks/useOnboarding';
import { useScrollMotion } from '../hooks/useScrollMotion';
import { EXAMPLES, type ExamplePlan } from '../lib/examplePlan';
import { areaColor } from '../lib/format';
import { VERSION_LABEL } from '../lib/version';

const CTA = 'Empezar mi plan';
/** Stable lists: the drawing starts again only when the project changes. */
const CONCEPTS = EXAMPLES.map((e) => e.tasks.flatMap((t) => t.concepts.map((c) => c.uid)));

/** Steps of a plan and who does each one. The figures are from a real run of the first
 * example with gpt-oss-120b (2026-12-28). */
const STEPS: { by: 'model' | 'code'; text: string; figure?: string }[] = [
  { by: 'code', text: 'Revisa el texto y los límites de uso' },
  { by: 'model', text: 'Separa el proyecto en necesidades', figure: '7 necesidades' },
  { by: 'code', text: 'Busca en el mapa y arma una lista cerrada', figure: '28 conceptos' },
  { by: 'model', text: 'Escribe las tareas con esa lista', figure: '4 tareas' },
  { by: 'code', text: 'Descarta lo incompleto y lo que no existe' },
  { by: 'code', text: 'Ordena según los prerrequisitos' },
];

/** Same data as public/release/areas.json; a test compares them. */
const AREAS = [
  ['software-engineering', 'Software Engineering', 30], ['frontend', 'Frontend', 25], ['backend', 'Backend', 25],
  ['database', 'Database & Data Analytics', 25], ['networking', 'Networking & Internet', 25],
  ['os-linux', 'Operating Systems & Linux', 25], ['ai-engineering', 'AI Engineering', 25], ['ux-ui', 'UX & UI', 25],
  ['product-management', 'Product Management', 25], ['project-management', 'Project Management', 25],
] as const;

const PLACES = [
  { to: '/graph', name: 'Grafo', detail: 'El mapa entero en 2D y 3D, y el camino más corto entre dos conceptos.' },
  { to: '/learn', name: 'Aprender', detail: 'Qué hace falta saber antes de un concepto, y los repasos pendientes.' },
  { to: '/chat', name: 'Chat', detail: 'Explica un concepto o cómo se conectan hasta diez, y cita de dónde sale.' },
];

/** Same steps that /plan shows to who comes from here (PlanSteps). */
const START = [
  ['Describe el proyecto', 'Con tus palabras, en una o dos frases.'],
  ['Revisa el plan', 'Quita lo que sobra y marca lo que ya sabes.'],
  ['Haz la primera tarea', 'Una sola, con lo que hace falta para terminarla.'],
] as const;

const FAQ = [
  { q: '¿Hace falta una cuenta?', a: 'No. Los planes y el avance se guardan en el navegador. Si se borran los datos del sitio, se pierden.' },
  { q: '¿Qué pasa con lo que escribo?', a: 'El proyecto y las preguntas del chat se envían a servicios de IA para poder responder. Conviene no incluir datos personales ni confidenciales.' },
  { q: '¿Y si mi proyecto necesita algo que no está en el mapa?', a: 'El plan lo dice en una lista aparte, para buscarlo en otra fuente.' },
  { q: '¿Se puede usar sin IA?', a: 'Sí. El mapa, las rutas de aprendizaje y los planes ya guardados funcionan sin ella.' },
];

function Heading({ id, children }: { id: string; children: ReactNode }) {
  return <h2 id={id} className="font-display text-3xl sm:text-5xl font-extrabold tracking-tight leading-[1.08] text-balance">{children}</h2>;
}

function Dot({ area }: { area: string }) {
  return <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: areaColor(area) }} />;
}

function GoalForm({ goal, onGoal, example, onExample }: {
  goal: string; onGoal: (text: string) => void; example: number; onExample: (index: number) => void;
}) {
  const navigate = useNavigate();
  return (
    <form onSubmit={(e) => { e.preventDefault(); markOnboarded(); navigate('/plan', { state: { goal: goal.trim(), start: true } }); }}>
      <label htmlFor="landing-goal" className="block font-semibold mb-2">¿Qué quieres construir?</label>
      <textarea id="landing-goal" className="input min-h-24 resize-none !text-base !bg-surface/90" maxLength={800} required value={goal}
        onChange={(e) => onGoal(e.target.value)} placeholder="Describe el proyecto con tus palabras" />
      <div className="mt-3 flex flex-wrap items-center gap-2 text-sm" role="group" aria-label="Proyectos de ejemplo">
        <span className="text-muted mr-1">Ejemplos:</span>
        {EXAMPLES.map((x, i) => (
          <button key={x.name} type="button" aria-pressed={example === i} onClick={() => onExample(i)}
            className={`rounded-full border px-3 py-1.5 transition-colors ${example === i ? 'border-accent bg-accent/15 text-ink' : 'border-line bg-canvas/70 text-muted hover:border-muted hover:text-ink'}`}>
            {x.name}
          </button>
        ))}
      </div>
      <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
        <button type="submit" className="btn-primary font-display !px-7 !py-3.5 !text-lg !font-bold">{CTA}</button>
        <Link to="/concepts" className="text-muted underline underline-offset-4 hover:text-ink">Explorar el mapa</Link>
      </div>
      <p className="mt-4 text-sm text-faint">
        Gratis y sin cuenta. Al empezar, el texto se envía a servicios de IA para armar el plan.{' '}
        <Link to="/privacy" className="underline underline-offset-2 hover:text-ink">Qué se envía</Link>
      </p>
    </form>
  );
}

/** The plan as a route: each task and, next to it, the stops of what to learn for it.
 * `data-stop` is where the drawing leaves each concept. The stops are under the map, so
 * that the concepts come down without crossing the text. The drawing brings its own line. */
function PlanRoute({ example }: { example: ExamplePlan }) {
  return (
    <ol aria-label="Ejemplo de plan" className="relative mt-14 space-y-14 sm:space-y-20">
      <li aria-hidden role="presentation" className="absolute left-1 md:left-[calc(100%-19rem+4px)] top-3 bottom-0 !mt-0 w-0.5 bg-gradient-to-b from-line via-line to-transparent group-data-[drawn]/route:hidden" />
      {example.tasks.map((t) => (
        <li key={t.title} className="relative grid gap-x-12 gap-y-4 md:grid-cols-[minmax(0,1fr)_19rem]">
          <div className="pl-7 md:pl-0">
            <h3 className="font-display text-2xl sm:text-3xl font-bold tracking-tight leading-tight">{t.title}</h3>
            <p className="mt-2 max-w-prose text-muted leading-relaxed">Lista cuando: {t.doneWhen.charAt(0).toLowerCase() + t.doneWhen.slice(1)}</p>
          </div>
          <ul aria-label={`Conceptos de ${t.title}`} className="space-y-3">
            {t.concepts.map((c) => (
              <li key={c.uid} className="flex items-center gap-4">
                <span data-stop={c.uid} className="relative flex"><Dot area={c.area} /></span>
                <Link to={`/kb/c/${c.uid}/${c.slug}`} className="text-muted underline-offset-4 hover:text-ink hover:underline">{c.title}</Link>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

/** Small copy of the screen of the day, with the tasks of the chosen project. */
function TodayPreview({ example }: { example: ExamplePlan }) {
  const [today, ...next] = example.tasks;
  return (
    <figure className="rounded-2xl border border-line bg-surface p-5 sm:p-7">
      <figcaption className="text-sm text-faint">Tarea de hoy</figcaption>
      <p className="font-display mt-1 text-2xl font-bold tracking-tight">{today.title}</p>
      <p className="mt-1.5 text-muted">Lista cuando: {today.doneWhen.charAt(0).toLowerCase() + today.doneWhen.slice(1)}</p>
      <ul className="mt-6 border-t border-line pt-4 space-y-2.5 text-faint">
        {next.map((t) => (
          <li key={t.title} className="flex items-center gap-3"><Lock className="h-4 w-4 shrink-0" aria-hidden />{t.title}</li>
        ))}
      </ul>
    </figure>
  );
}

/** Two lanes, one line: the plan goes from the code to the model and back. */
function Lanes() {
  const ROW = 100;
  const x = (by: string) => (by === 'model' ? 10 : 54);
  const y = (i: number) => i * ROW + ROW / 2;
  const line = STEPS.map((s, i) => (i === 0
    ? `M${x(s.by)} ${y(0)}`
    : `C${x(STEPS[i - 1].by)} ${y(i) - ROW / 2} ${x(s.by)} ${y(i) - ROW / 2} ${x(s.by)} ${y(i)}`)).join(' ');
  const lane = 'font-display text-lg font-bold';
  return (
    <div className="mt-12">
      <div aria-hidden className="grid grid-cols-[1fr_64px_1fr] gap-x-3 sm:gap-x-6">
        <span className={`${lane} text-right`}>El modelo</span><span /><span className={lane}>El código</span>
      </div>
      <div className="relative">
        <svg aria-hidden viewBox={`0 0 64 ${STEPS.length * ROW}`} width="64" height={STEPS.length * ROW} className="absolute left-1/2 top-0 -translate-x-1/2">
          <path d={line} fill="none" stroke="rgb(var(--c-accent))" strokeWidth="1.5" />
          {STEPS.map((s, i) => (
            <circle key={s.text} cx={x(s.by)} cy={y(i)} r="5.5" strokeWidth="1.5" stroke="rgb(var(--c-accent))"
              fill={s.by === 'model' ? 'rgb(var(--c-accent))' : 'rgb(var(--c-base))'} />
          ))}
        </svg>
        <ol aria-label="Cómo se arma un plan">
          {STEPS.map((s) => (
            <li key={s.text} style={{ height: ROW }} className="grid grid-cols-[1fr_64px_1fr] gap-x-3 sm:gap-x-6 items-center">
              <div className={s.by === 'model' ? 'text-right' : 'col-start-3'}>
                <span className="sr-only">{s.by === 'model' ? 'El modelo: ' : 'El código: '}</span>
                <p className="leading-snug sm:text-lg">{s.text}</p>
                {s.figure && <p className="text-sm text-accent-ink">{s.figure}</p>}
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

/** One dot per question of the test. Measured in src/test/retrieval-quality.test.ts, which
 * fails if it drops. */
function Score({ found, label, strong = false }: { found: number; label: string; strong?: boolean }) {
  const TOTAL = 42;
  return (
    <div>
      <p className="flex items-baseline gap-3">
        <span className={`font-display text-4xl font-extrabold tabular-nums ${strong ? '' : 'text-faint'}`}>{found} de {TOTAL}</span>
        <span className="text-muted">{label}</span>
      </p>
      <div aria-hidden className="mt-3 grid grid-cols-[repeat(21,minmax(0,1fr))] gap-1 sm:gap-1.5 max-w-md">
        {Array.from({ length: TOTAL }, (_, i) => (
          <span key={i} className={`aspect-square rounded-full ${i < found ? (strong ? 'bg-accent' : 'bg-faint') : 'border border-line'}`} />
        ))}
      </div>
    </div>
  );
}

export default function Landing() {
  const rootRef = useScrollMotion({ lenis: true });
  const hero = useRef<HTMLDivElement>(null);
  const zone = useRef<HTMLDivElement>(null);
  const route = useRef<HTMLElement>(null);
  const [goal, setGoal] = useState('');
  const [picked, setPicked] = useState(0);
  const example = EXAMPLES[picked];
  const page = 'mx-auto w-full max-w-6xl px-5 sm:px-8';

  return (
    <div ref={rootRef} className="min-h-screen">
      <header className="absolute inset-x-0 top-0 z-20">
        <div className={`${page} py-5 flex items-center gap-2.5`}>
          <span className="h-9 w-9 rounded-xl bg-accent flex items-center justify-center shrink-0">
            <Network className="h-5 w-5 text-on-accent" aria-hidden />
          </span>
          <span className="font-display text-lg font-bold">IT Knowledge Map</span>
          <nav aria-label="Secciones de la landing" className="ml-auto hidden sm:flex items-center gap-7 text-muted">
            <a className="hover:text-ink" href="#ejemplo">Un plan</a>
            <a className="hover:text-ink" href="#como-se-arma">Cómo se arma</a>
            <a className="hover:text-ink" href="#mapa">El mapa</a>
          </nav>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden pt-[76px] lg:min-h-[100svh] lg:flex lg:items-center">
          <ThreadsCanvas zone={hero} concepts={CONCEPTS[picked]} />
          <div className={`${page} relative z-10 pointer-events-none`}>
            <div className="pointer-events-auto pt-8 lg:py-6 lg:max-w-[33rem]">
              <h1 className="font-display text-5xl sm:text-7xl font-extrabold tracking-tight leading-[0.98] text-balance">
                De la idea a la primera tarea
              </h1>
              <p className="mt-5 mb-7 text-lg text-muted leading-relaxed">
                Describe un proyecto de software o de datos. En menos de un minuto tienes un plan: qué
                hacer, en qué orden y qué aprender para cada paso.
              </p>
              <GoalForm goal={goal} onGoal={setGoal} example={picked}
                onExample={(i) => { setPicked(i); setGoal(EXAMPLES[i].goal); }} />
            </div>
          </div>
          <div ref={hero} aria-hidden className="mt-6 h-[21rem] lg:m-0 lg:absolute lg:inset-y-0 lg:h-auto lg:left-[calc(50%+2rem)] lg:right-0" />
        </section>

        <div className="relative">
          <ConceptMapCanvas zone={zone} route={route} concepts={CONCEPTS[picked]} />
          <section id="ejemplo" ref={route} className={`group/route ${page} relative z-10 scroll-mt-8 pt-16 sm:pt-24 pb-10`} aria-labelledby="ejemplo-titulo">
            <div className="grid gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:items-center">
              <div>
                <Heading id="ejemplo-titulo">Las conexiones te dan los pasos</Heading>
                <p className="mt-5 max-w-prose text-lg text-muted leading-relaxed">
                  Ningún concepto está solo: para entender uno, antes hace falta otro. El mapa conoce
                  esas conexiones y con ellas ordena tu proyecto.
                </p>
                <p className="mt-4 max-w-prose text-lg text-muted leading-relaxed">
                  Este es el camino de «{example.goal}».
                </p>
              </div>
              <div ref={zone} aria-hidden className="h-[22rem] sm:h-[34rem]" />
            </div>
            <PlanRoute example={example} />
          </section>
        </div>

      <div className={`${page} mt-24 sm:mt-36 space-y-28 sm:space-y-40`}>
        <section aria-labelledby="hoy-titulo" className="grid gap-x-16 gap-y-8 lg:grid-cols-2 lg:items-center">
          <div>
            <Heading id="hoy-titulo">Una tarea a la vez</Heading>
            <div className="mt-5 space-y-4 text-lg text-muted leading-relaxed max-w-prose">
              <p>El plan muestra la tarea de hoy y bloquea las que dependen de ella. Para terminarla hay que anotar qué la demuestra: un enlace, una captura o una frase.</p>
              <p>Si algo no sale, «No puedo avanzar» crea una tarea más chica sobre el concepto que falta.</p>
            </div>
          </div>
          <TodayPreview example={example} />
        </section>

        <section id="como-se-arma" className="scroll-mt-8" aria-labelledby="arma-titulo">
          <Heading id="arma-titulo">La IA escribe, el código decide</Heading>
          <p className="mt-5 max-w-2xl text-lg text-muted leading-relaxed">
            Un modelo de lenguaje puede inventar. Por eso solo redacta, y el código comprueba cada
            paso. Los números son de un plan real, el del panel de resultados.
          </p>
          <Lanes />
          <div className="mt-20 grid gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
            <div>
              <h3 className="font-display text-2xl sm:text-3xl font-bold tracking-tight">Entiende aunque no uses el término técnico</h3>
              <p className="mt-3 max-w-prose text-muted leading-relaxed">
                Probamos la búsqueda con 42 preguntas que no nombran el concepto. Cada punto es una
                pregunta que encontró la ficha correcta.
              </p>
            </div>
            <div className="space-y-8">
              <Score found={41} label="buscando por significado" strong />
              <Score found={17} label="buscando por palabras" />
            </div>
          </div>
        </section>

        <section id="mapa" className="scroll-mt-8" aria-labelledby="mapa-titulo">
          <Heading id="mapa-titulo">Detrás hay un mapa de 255 conceptos</Heading>
          <p className="mt-5 max-w-2xl text-lg text-muted leading-relaxed">
            Son notas de estudio propias, unidas por 1038 relaciones. Cada relación dice qué une a dos
            conceptos, y de ahí sale el orden de los planes.
          </p>
          <ul aria-label="Áreas del mapa" className="mt-10 grid gap-x-12 sm:grid-cols-2">
            {AREAS.map(([uid, name, count]) => (
              <li key={uid} className="border-b border-line/70">
                <Link to={`/kb/${uid}`} className="group flex items-center gap-4 py-3.5">
                  <Dot area={uid} />
                  <span className="font-display text-xl font-semibold underline-offset-4 group-hover:underline">{name}</span>{' '}
                  <span className="ml-auto tabular-nums text-faint">{count}</span>
                </Link>
              </li>
            ))}
          </ul>
          <dl className="mt-12 grid gap-x-12 gap-y-7 md:grid-cols-3">
            {PLACES.map((p) => (
              <div key={p.to}>
                <dt><Link to={p.to} className="font-display text-xl font-bold underline underline-offset-4 decoration-accent decoration-2 hover:text-accent-ink">{p.name}</Link></dt>
                <dd className="mt-2 text-muted leading-relaxed">{p.detail}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="faq-titulo" className="grid gap-x-16 gap-y-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <Heading id="faq-titulo">Preguntas frecuentes</Heading>
          <dl className="space-y-7">
            {FAQ.map(({ q, a }) => (
              <div key={q}>
                <dt className="text-lg font-semibold">{q}</dt>
                <dd className="mt-1.5 max-w-prose text-muted leading-relaxed">{a}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="cierre-titulo">
          <Heading id="cierre-titulo">Hoy puedes tener tu primera tarea</Heading>
          <ol className="mt-8 mb-10 grid gap-x-12 gap-y-6 md:grid-cols-3">
            {START.map(([title, text], i) => (
              <li key={title} className="flex gap-4">
                <span aria-hidden className="font-display text-2xl font-extrabold text-accent-ink leading-tight">{i + 1}</span>
                <div>
                  <h3 className="font-display text-xl font-bold leading-tight">{title}</h3>
                  <p className="mt-1.5 text-muted leading-relaxed">{text}</p>
                </div>
              </li>
            ))}
          </ol>
          <Link to="/plan" state={{ goal: goal.trim(), start: true }} onClick={markOnboarded} className="btn-primary font-display !px-7 !py-3.5 !text-lg !font-bold">{CTA}</Link>
        </section>
      </div>
      </main>

      <footer className={`${page} mt-20 border-t border-line/50 py-7 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-faint`}>
        <span>Código abierto con licencia MIT. Contenido del mapa: todos los derechos reservados.</span>
        <Link className="sm:ml-auto hover:text-ink" to="/privacy">Privacidad</Link>
        <span className="tabular-nums">{VERSION_LABEL}</span>
      </footer>
    </div>
  );
}
