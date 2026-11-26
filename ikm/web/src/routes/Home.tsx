/** Landing (/): hero asimétrico + áreas + pipeline + stats. */
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Network, Route as RouteIcon, Sparkles, ArrowRight } from 'lucide-react';
import { useRelease } from '../lib/release';
import { useAreas } from '../lib/release';
import { formatCount, areaColor } from '../lib/format';

const PIPELINE = [
  { n: '01', title: 'Investigación', desc: 'Fuentes por área, verificadas y archivadas. Sin alucinaciones: cada afirmación cita evidencia.' },
  { n: '02', title: 'Síntesis', desc: 'Estructura común: definición, por qué importa, cómo funciona, trade-offs, vecinos.' },
  { n: '03', title: 'Validación', desc: 'Revisión cruzada contra fuentes y vecinos del vault. Lo que no se verifica, no se publica.' },
  { n: '04', title: 'Escritura', desc: 'Archivo Markdown en el vault de Obsidian, conectado con wikilinks a sus vecinos.' },
];

export default function Home() {
  const { manifest } = useRelease();
  const areasQ = useAreas();
  const counts = manifest.counts;
  const areas = areasQ.data ?? [];

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12 sm:py-16">
      {/* Hero asimétrico */}
      <section className="relative mb-20">
        <div
          aria-hidden
          className="hero-aurora absolute inset-x-0 -top-16 h-80 pointer-events-none"
          style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.18), transparent)' }}
        />
        <div className="relative grid lg:grid-cols-12 gap-10 items-center">
          <motion.div
            className="lg:col-span-7"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
          >
            <p className="chip bg-accent/12 text-accent border border-accent/25 mb-5">
              <Sparkles className="h-3 w-3" aria-hidden /> Knowledge Map v2
            </p>
            <h1 className="text-4xl sm:text-6xl font-bold tracking-tight mb-5 leading-[1.05]">
              Un mapa navegable<br className="hidden sm:block" /> de una carrera IT
            </h1>
            <p className="text-muted max-w-xl leading-relaxed text-base sm:text-lg">
              {formatCount(counts.concepts)} conceptos verificados, conectados por{' '}
              {formatCount(counts.relations)} relaciones explicadas. Explorá el grafo,
              leé cada concepto con evidencia, o mirá cómo se construyó.
            </p>
            <div className="flex flex-wrap items-center gap-3 mt-8">
              <Link to="/concepts" className="btn-primary !px-6 !py-3 text-base">
                <Network className="h-5 w-5" aria-hidden /> Explorar conceptos
              </Link>
              <Link to="/journey" className="btn-ghost !px-6 !py-3 text-base">
                <RouteIcon className="h-5 w-5" aria-hidden /> Cómo se hizo
              </Link>
            </div>
          </motion.div>

          {/* Visual: concept preview + stats */}
          <motion.div
            className="lg:col-span-5"
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.15 }}
          >
            <div className="panel p-5 mb-4" style={{ borderLeft: '3px solid rgb(var(--c-accent))' }}>
              <p className="text-xs font-medium text-accent mb-2 tracking-wide uppercase" style={{ letterSpacing: '0.12em' }}>
                Ejemplo de concepto
              </p>
              <h3 className="font-semibold text-ink text-xl mb-2">Event Loop</h3>
              <p className="text-sm text-muted leading-relaxed mb-3">
                El mecanismo que permite a JavaScript ejecutar código asíncrono en un solo hilo,
                orquestando la cola de tareas y los microtasks.
              </p>
              <div className="flex flex-wrap gap-1.5 mb-3">
                <span className="chip bg-backend/10 text-backend border border-backend/30 text-xs" style={{ background: 'rgb(52 211 153 / 0.1)', color: 'rgb(52 211 153)', borderColor: 'rgb(52 211 153 / 0.3)' }}>Backend</span>
                <span className="chip text-xs" style={{ background: 'rgb(244 114 182 / 0.1)', color: 'rgb(244 114 182)', borderColor: 'rgb(244 114 182 / 0.3)' }}>Frontend</span>
              </div>
              <p className="text-xs text-faint">Vecinos: Promises · Callbacks · Microtasks · Call Stack</p>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div className="panel px-3 py-3 text-center">
                <p className="text-2xl font-bold tabular-nums text-accent">{formatCount(counts.concepts)}</p>
                <p className="text-[0.65rem] text-muted mt-0.5">Conceptos</p>
              </div>
              <div className="panel px-3 py-3 text-center">
                <p className="text-2xl font-bold tabular-nums text-accent">{formatCount(counts.relations)}</p>
                <p className="text-[0.65rem] text-muted mt-0.5">Relaciones</p>
              </div>
              <div className="panel px-3 py-3 text-center">
                <p className="text-2xl font-bold tabular-nums text-accent">{formatCount(counts.areas)}</p>
                <p className="text-[0.65rem] text-muted mt-0.5">Áreas</p>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Áreas */}
      <section className="mb-20">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 mb-8">
          <div className="max-w-xl">
            <p className="text-sm font-medium text-accent mb-1">Áreas de la carrera</p>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">Diez áreas, un solo mapa</h2>
          </div>
          <p className="text-muted leading-relaxed max-w-md text-sm">
            Cada concepto pertenece a un área y se conecta con vecinos de la misma y de otras.
            El color identifica el área en el grafo.
          </p>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          {areas.map((a) => (
            <Link
              key={a.uid}
              to={`/concepts?area=${a.uid}`}
              className="panel p-4 hover:border-accent/40 transition group"
              style={{ borderLeft: `3px solid ${areaColor(a.uid)}` }}
            >
              <div className="flex items-center gap-2 mb-2">
                <span className="h-2 w-2 rounded-full" style={{ background: areaColor(a.uid) }} />
                <span className="text-[0.65rem] text-muted truncate">{a.name}</span>
              </div>
              <p className="text-xs text-muted/80 leading-snug mb-2 line-clamp-2">{a.context_framing}</p>
              <p className="text-lg font-bold tabular-nums text-ink group-hover:text-accent transition">
                {formatCount(a.count)} <span className="text-xs font-normal text-muted">conceptos</span>
              </p>
            </Link>
          ))}
        </div>
      </section>

      {/* Cómo se hizo */}
      <section className="mb-20 border-t border-line/60 pt-16">
        <div className="grid lg:grid-cols-12 gap-10 items-start">
          <div className="lg:col-span-5">
            <p className="text-sm font-medium text-accent mb-1">Pipeline</p>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mb-4">Cómo se construyó</h2>
            <p className="text-muted leading-relaxed mb-6">
              Cada concepto pasa por un pipeline automatizado: investigación con fuentes verificadas,
              síntesis estructurada, validación cruzada y escritura del archivo final. NotebookLM es el
              backend de investigación; el estado se guarda por concepto.
            </p>
            <Link to="/journey" className="btn-ghost">
              Ver el journey <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          </div>
          <ol className="lg:col-span-7 space-y-3">
            {PIPELINE.map((p) => (
              <li key={p.n} className="panel flex gap-4 items-start">
                <span className="text-2xl font-bold tabular-nums text-accent leading-none">{p.n}</span>
                <div>
                  <p className="font-semibold text-ink mb-1">{p.title}</p>
                  <p className="text-sm text-muted leading-relaxed">{p.desc}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Stats destacados */}
      <section className="mb-20">
        <div className="panel p-8 sm:p-12 text-center relative overflow-hidden">
          <div aria-hidden className="absolute inset-0 opacity-60 pointer-events-none" style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 100%, rgb(var(--c-accent) / 0.15), transparent)' }} />
          <div className="relative">
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mb-2">Datos del mapa</h2>
            <p className="text-muted mb-8">Un vistazo a lo que contiene el vault.</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-6">
              <div>
                <p className="text-4xl font-bold tabular-nums text-accent">{formatCount(counts.concepts)}</p>
                <p className="text-sm text-muted mt-1">Conceptos</p>
              </div>
              <div>
                <p className="text-4xl font-bold tabular-nums text-accent">{formatCount(counts.relations)}</p>
                <p className="text-sm text-muted mt-1">Relaciones</p>
              </div>
              <div>
                <p className="text-4xl font-bold tabular-nums text-accent">{formatCount(counts.areas)}</p>
                <p className="text-sm text-muted mt-1">Áreas</p>
              </div>
              <div>
                <p className="text-4xl font-bold tabular-nums text-accent">{formatCount(counts.chunks)}</p>
                <p className="text-sm text-muted mt-1">Chunks</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* CTA final */}
      <section className="text-center py-12">
        <h2 className="text-3xl sm:text-5xl font-bold tracking-tight mb-4">Empezá a explorar</h2>
        <p className="text-muted max-w-xl mx-auto mb-8">
          Entrá al grafo, buscá un concepto, seguí las relaciones. O mirá cómo se construyó, paso a paso.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Link to="/concepts" className="btn-primary !px-6 !py-3 text-base">
            <Network className="h-5 w-5" aria-hidden /> Explorar conceptos
          </Link>
          <Link to="/journey" className="btn-ghost !px-6 !py-3 text-base">
            <RouteIcon className="h-5 w-5" aria-hidden /> Cómo se hizo
          </Link>
        </div>
      </section>
    </div>
  );
}
