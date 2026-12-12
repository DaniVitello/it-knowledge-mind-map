/** /journey — tres recorridos interactivos sobre cómo se construyó el mapa. */
import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowRight, BookOpen, Network, Route as RouteIcon, Sparkles } from 'lucide-react';
import { useRecordView } from '../hooks/useExploration';
import { useGsapEntrance } from '../hooks/useGsapEntrance';
import { canAnimate } from '../lib/motion/gates';
import { fetchJourneyRecords } from './JourneyRecord';
import type { JourneyRecordData } from '../lib/types';

type Step = {
  tag: string;
  title: string;
  body: string;
  why: string;
  metric?: string;
  metricLabel?: string;
  ref?: string;
};

type JourneyDef = {
  id: string;
  label: string;
  title: string;
  subtitle: string;
  steps: Step[];
};

const JOURNEYS: JourneyDef[] = [
  {
    id: 'journey1',
    label: 'Journey 1',
    title: 'Del vault al mapa',
    subtitle: 'Cómo surgió la idea y cómo fue mutando el proyecto.',
    steps: [
      {
        tag: 'INICIO · vault',
        title: 'Un vault, no una idea',
        body: 'Empecé con 255 notas de conceptos IT en Obsidian, repartidas en diez áreas y enlazadas a mano. El grafo existía, pero vivía en mi máquina.',
        why: 'Quería que otra persona pudiera recorrer el mapa con un navegador, sin instalar Obsidian ni depender de mis notas locales.',
        metric: '255',
        metricLabel: 'notas',
        ref: 'IT-Mind-Map/',
      },
      {
        tag: '28/10 · v1',
        title: 'El primer pipeline',
        body: 'Diez capas en Python: modelos, estado, writer, backend, research, síntesis, validación, runner, CLI y piloto. Cada concepto pasaba por research, síntesis, validación y escritura, con 82 tests pasando al final del día.',
        why: 'El flujo determinista hacía reproducible el trabajo. El contenido podía variar; el orden de las fases, no.',
        metric: '10',
        metricLabel: 'capas',
        ref: 'it-concept-map/',
      },
      {
        tag: 'AUDITORÍA',
        title: 'Lo que la spec no contaba',
        body: 'La auditoría spec contra implementación encontró 8 diferencias críticas, 10 mayores y 11 bugs. El más traicionero: seed_urls and [] or [] siempre devuelve [], así que las URLs semilla nunca llegaban a NotebookLM.',
        why: 'Ese detalle no estaba en el resumen de la sesión. Lo encontré leyendo el archivo fuente directamente.',
        metric: '11',
        metricLabel: 'bugs',
        ref: 'research.py:136',
      },
      {
        tag: 'COSTO',
        title: 'El día que se quemó el free tier',
        body: '37 sesiones de OpenCode, 34 desorientadas, 33.3 millones de tokens consumidos. La causa fue usar el CLI/TUI en vez de la API HTTP, con un system prompt de unas 7000 tokens por request.',
        why: 'Cambié la forma de operar antes de seguir cambiando código. El problema estaba en el método.',
        metric: '33.3M',
        metricLabel: 'tokens',
      },
      {
        tag: 'v2',
        title: 'Reconstrucción limpia',
        body: 'En ikm/ armé contratos tipados, etapas C0 a C9 con idempotencia por hash, escritura atómica y un gate que impide publicar sin aprobación. El vault quedó en solo lectura.',
        why: 'Parchear v1 seguía arrastrando el contexto podrido. Una base limpia permitió verificar cada salida contra el vault real.',
        ref: 'ikm/contracts/, ikm/content/',
      },
      {
        tag: 'RELEASE',
        title: 'Algo que se puede abrir',
        body: 'El release actual tiene 255 conceptos, 472 relaciones explicadas, 10 áreas y 2295 fragmentos, con hashes verificados en disco y publicado en Vercel.',
        why: 'Publiqué el resultado antes de terminar la explicación. El sitio navegable fue la primera versión útil.',
        metric: '472',
        metricLabel: 'relaciones',
        ref: 'release 2026-11-19-95e94e92',
      },
    ],
  },
  {
    id: 'journey2',
    label: 'Journey 2',
    title: 'Cerebro y manos',
    subtitle: 'Orquestación, stack y manera de trabajar.',
    steps: [
      {
        tag: 'ARQUITECTURA',
        title: 'Dos máquinas',
        body: 'Hermes corre en la laptop 2 y decide qué hacer. El servidor OpenCode vive en la laptop 1, tiene los archivos del proyecto y ejecuta comandos por HTTP con Basic Auth.',
        why: 'Separé a quien razona de quien escribe. Cada máquina hace lo que mejor sabe hacer.',
        ref: '192.168.0.107',
      },
      {
        tag: 'MÉTODO',
        title: 'HTTP, nunca CLI',
        body: 'Los endpoints /api/fs, /api/shell y /api/info son operaciones de archivos y shell. No invocan un modelo, así que consumen 0 tokens.',
        why: 'El CLI/TUI quemaba el free tier y además rompía paths en MSYS. Quedó como herramienta secundaria.',
        metric: '0',
        metricLabel: 'tokens por operación',
        ref: '/api/info · /api/shell',
      },
      {
        tag: 'CONTEXTO',
        title: 'Sesiones cortas',
        body: 'Una sesión por capa, con el estado compartido en project_state.md en disco.',
        why: 'La conversación se compacta y pierde detalles críticos. Un archivo en disco no.',
        ref: 'ikm/PROJECT_STATE_v2.md',
      },
      {
        tag: 'CONTRATOS',
        title: 'Un solo modelo de datos',
        body: 'Los contratos Pydantic generan JSON Schema y tipos TypeScript. Los enums se emiten como alias, no como referencias rotas.',
        why: 'Si el pipeline y el frontend describen la misma cosa de dos maneras, aparecen campos unknown y errores que no se ven hasta el build.',
        ref: 'contracts/generate.py',
      },
      {
        tag: 'GATE',
        title: 'Nada se publica sin revisión',
        body: 'Cada etapa valida su salida contra el schema. El empaquetado calcula sha256 de los archivos reales y falla si no coinciden.',
        why: 'Un release a medias es peor que ninguno. El gate cierra la publicación antes de que llegue al sitio.',
        ref: 'content/gate.py · package.py',
      },
      {
        tag: 'RITMO',
        title: 'Verificación acotada',
        body: 'Un branch por capa con commit local, sin push sin confirmación. Después de un cambio corro solo los tests que toca y un escaneo real del vault por cambio de estado.',
        why: 'Revalidar 255 notas en cada iteración consume el turno y no aporta información nueva.',
        ref: 'v2/L10-frontend',
      },
    ],
  },
  {
    id: 'journey3',
    label: 'Journey 3',
    title: 'Mostrar antes que explicar',
    subtitle: 'El frontend, el release y lo que falta.',
    steps: [
      {
        tag: 'ENTREGA 1',
        title: 'Publicar primero',
        body: 'El orden de entrega no sigue la numeración de capas. Primero el contenido, el grafo y el frontend navegable, sin backend. El Journey y el chat quedaron para después.',
        why: 'El mapa con sus conexiones ya era útil. Esperar a tenerlo todo significaba no publicar nada.',
        ref: 'C0–C3 · C7–C9 · L10',
      },
      {
        tag: 'DATOS',
        title: 'De aristas duplicadas a relaciones únicas',
        body: 'Obsidian guarda cada vínculo en ambas notas, así que el pipeline emitía dos aristas dirigidas por relación mutua. Colapsé el par canónico y conservé la explicación que tenía texto.',
        why: 'No era información nueva, era duplicación del formato de origen. El vault quedó intacto.',
        metric: '472',
        metricLabel: 'relaciones únicas',
        ref: 'content/relations.py',
      },
      {
        tag: 'GRAFO',
        title: 'La jerarquía sale de los datos',
        body: 'El grafo 2D corre en un canvas propio con d3-force-3d. La vista 3D usa Three.js con InstancedMesh. En el modo Obsidian, las cabezas de área son los conceptos con más conexiones.',
        why: 'No inventé nodos para que el dibujo quedara ordenado. Si un área tiene una cabeza, es porque los enlaces la ponen ahí.',
        ref: 'GraphCanvas.tsx · Graph3D.tsx',
      },
      {
        tag: 'RELEASE',
        title: 'El sitio no necesita un servidor',
        body: 'public/release contiene el manifest, el grafo, los conceptos, los chunks y sus hashes. La navegación se sirve como archivos estáticos.',
        why: 'Si el backend cae, el mapa sigue abriéndose. La explicación no depende de un servicio.',
        ref: 'web/public/release/',
      },
      {
        tag: 'HOST',
        title: 'Vercel y el chat',
        body: 'El frontend y el chat viven en Vercel Hobby. La función /api/chat usa el mismo release y degrada a recuperación sin modelo cuando la llave falla.',
        why: 'Sin tarjeta de crédito, los hosts de contenedores quedaban fuera. La función serverless alcanzaba.',
        ref: 'vercel.json · api/chat.ts',
      },
      {
        tag: 'PENDIENTE',
        title: 'Lo que todavía no está',
        body: 'El manifest dice 0 registros de Journey aprobados. Estos tres recorridos cuentan el proceso en la web, pero no son un registro curado del pipeline.',
        why: 'Los registros formales los escribo yo, con evidencia y fecha. El sistema sugiere, no redacta mi historia por su cuenta.',
        metric: '0',
        metricLabel: 'registros aprobados',
      },
    ],
  },
];

export default function Journey() {
  useRecordView(null, '');
  const [records, setRecords] = useState<JourneyRecordData[]>([]);
  useEffect(() => {
    let alive = true;
    void fetchJourneyRecords().then((data) => {
      if (alive && data.length > 0) setRecords(data);
    });
    return () => {
      alive = false;
    };
  }, []);
  const [active, setActive] = useState(0);
  const [step, setStep] = useState(0);
  const journey = JOURNEYS[active];
  const current = journey.steps[step];
  const progress = ((step + 1) / journey.steps.length) * 100;
  const stepRef = useGsapEntrance<HTMLDivElement>([`${journey.id}-${step}`], { x: 16, duration: 0.28 });
  const progressRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = progressRef.current;
    if (!el) return;
    if (!canAnimate()) { el.style.width = `${progress}%`; return; }
    let cancelled = false;
    let tween: { kill: () => void } | undefined;
    (async () => {
      const gsapMod = await import('gsap');
      if (cancelled || !progressRef.current) return;
      tween = gsapMod.default.to(el, { width: `${progress}%`, duration: 0.28, ease: 'power2.out', overwrite: true });
    })().catch(() => { if (!cancelled && progressRef.current) progressRef.current.style.width = `${progress}%`; });
    return () => { cancelled = true; tween?.kill(); };
  }, [progress]);

  useEffect(() => {
    setStep(0);
  }, [active]);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      setStep((s) => Math.min(journey.steps.length - 1, s + 1));
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setStep((s) => Math.max(0, s - 1));
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-10">
      <header className="mb-8 text-center">
        <p className="chip bg-accent/12 text-accent-ink border border-accent/25 mx-auto mb-4">
          <Sparkles className="h-3 w-3" aria-hidden /> Cómo se hizo
        </p>
        <h1 className="text-3xl sm:text-4xl font-bold mb-3">Tres recorridos por el proyecto</h1>
        <p className="text-muted max-w-2xl mx-auto leading-relaxed">
          Elegí un journey y avanzá paso a paso. Cada paso dice qué pasó y por qué se hizo así.
        </p>
      </header>

      <div role="tablist" aria-label="Recorridos del journey" className="grid gap-2 sm:grid-cols-3 mb-6">
        {JOURNEYS.map((j, i) => (
          <button
            key={j.id}
            role="tab"
            aria-selected={i === active}
            onClick={() => setActive(i)}
            className={`panel text-left px-4 py-3 transition-colors ${
              i === active ? 'border-accent/70 bg-accent/10' : 'hover:bg-raised/60'
            }`}
          >
            <span className="font-mono text-[11px] text-accent-ink">{j.label}</span>
            <span className="block font-semibold text-sm mt-0.5">{j.title}</span>
            <span className="block text-xs text-muted mt-1">{j.subtitle}</span>
          </button>
        ))}
      </div>

      <div className="flex items-center gap-3 mb-4">
        <span className="font-mono text-xs text-muted whitespace-nowrap">
          Paso {step + 1} de {journey.steps.length}
        </span>
        <div className="h-1.5 flex-1 rounded-full bg-raised overflow-hidden">
          <div
            ref={progressRef}
            className="h-full bg-accent rounded-full"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      <div
        onKeyDown={onKeyDown}
        tabIndex={0}
        aria-label={`${journey.label}: ${journey.title}. Usá las flechas para navegar.`}
        className="panel p-6 sm:p-8 outline-none"
      >
        <div ref={stepRef} key={`${journey.id}-${step}`}>
          <p className="font-mono text-xs text-accent-ink mb-2">{current.tag}</p>
          <h2 className="text-2xl font-semibold mb-3">{current.title}</h2>
          <p className="text-sm sm:text-base text-muted leading-relaxed">{current.body}</p>

          <div className="mt-5 border-l-2 border-accent/60 pl-4">
            <p className="text-xs uppercase tracking-wide text-faint mb-1">Por qué</p>
            <p className="text-sm text-ink/90 leading-relaxed">{current.why}</p>
          </div>

          {(current.metric || current.ref) && (
            <div className="flex flex-wrap gap-2 mt-5">
              {current.metric && (
                <span className="chip bg-accent/12 text-accent-ink border border-accent/25">
                  {current.metric} <span className="opacity-70">{current.metricLabel}</span>
                </span>
              )}
              {current.ref && (
                <span className="chip bg-raised/70 text-muted border border-line/60 font-mono">
                  {current.ref}
                </span>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-3 mt-8 pt-5 border-t border-line/60">
          <button
            className="btn-ghost disabled:opacity-40 disabled:cursor-not-allowed"
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            disabled={step === 0}
          >
            <ArrowLeft className="h-4 w-4" aria-hidden /> Anterior
          </button>

          <div className="flex gap-1.5" role="group" aria-label="Ir al paso">
            {journey.steps.map((_, i) => (
              <button
                key={i}
                onClick={() => setStep(i)}
                aria-label={`Ir al paso ${i + 1}`}
                aria-current={i === step ? 'step' : undefined}
                className={`h-2 rounded-full transition-all ${
                  i === step ? 'w-6 bg-accent' : 'w-2 bg-line hover:bg-muted'
                }`}
              />
            ))}
          </div>

          <button
            className="btn-primary disabled:opacity-40 disabled:cursor-not-allowed"
            onClick={() => setStep((s) => Math.min(journey.steps.length - 1, s + 1))}
            disabled={step === journey.steps.length - 1}
          >
            Siguiente <ArrowRight className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <p className="text-center text-xs text-faint mt-4">
        También podés usar las flechas del teclado para moverte entre pasos.
      </p>

      <section className="mt-10 flex flex-wrap items-center justify-center gap-3">
        <Link to="/concepts" className="btn-primary !px-5 !py-2.5">
          <Sparkles className="h-4 w-4" aria-hidden /> Ver conceptos
        </Link>
        <Link to="/graph" className="btn-ghost !px-5 !py-2.5">
          <Network className="h-4 w-4" aria-hidden /> Explorar el grafo
        </Link>
        <Link to="/" className="btn-ghost !px-5 !py-2.5">
          <RouteIcon className="h-4 w-4" aria-hidden /> Volver al inicio
        </Link>
      </section>

      {records.length > 0 && (
        <section aria-label="Registros del Journey" className="mt-10">
          <h2 className="text-xl font-bold mb-3">Registros del Journey</h2>
          <ul className="space-y-2">
            {records.map((r) => (
              <li key={r.uid}>
                <Link to={`/journey/r/${r.uid}/${r.slug}`} className="panel block px-4 py-3 hover:border-line group">
                  <span className="block font-semibold text-sm group-hover:text-accent-ink">{r.title}</span>
                  {r.period && (
                    <span className="block text-xs text-muted mt-1">
                      {r.period.start}{r.period.end ? ` — ${r.period.end}` : ''}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {records.length === 0 && (
        <section className="mt-10 panel p-5 flex items-start gap-3">
          <BookOpen className="h-5 w-5 text-accent-ink shrink-0 mt-0.5" aria-hidden />
          <p className="text-xs text-muted leading-relaxed">
            Los registros formales del Journey siguen en 0 en el manifest. Estos recorridos son la
            explicación pública del proceso, escrita con la documentación del proyecto, no un
            registro curado por el pipeline.
          </p>
        </section>
      )}
    </div>
  );
}
