/** Landing (/): hero + 2 CTAs. */
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Network, Route as RouteIcon, Sparkles } from 'lucide-react';
import { useRelease } from '../lib/release';
import { formatCount } from '../lib/format';

export default function Home() {
  const { manifest } = useRelease();
  const counts = manifest.counts;

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-16">
      <section className="relative text-center mb-16">
        <div
          aria-hidden
          className="hero-aurora absolute inset-x-0 -top-10 h-72 pointer-events-none"
          style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.18), transparent)' }}
        />
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45 }}>
          <p className="chip bg-accent/12 text-accent-ink border border-accent/25 mx-auto mb-5">
            <Sparkles className="h-3 w-3" aria-hidden /> Knowledge Map v2
          </p>
          <h1 className="text-4xl sm:text-6xl font-bold tracking-tight mb-5">
            IT Knowledge Map
          </h1>
          <p className="text-muted max-w-2xl mx-auto leading-relaxed text-base sm:text-lg">
            {formatCount(counts.concepts)} conceptos de una carrera IT, conectados por{' '}
            {formatCount(counts.relations)} relaciones explicadas. Explorá el grafo o mirá cómo se construyó.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-4 mt-9">
            <Link to="/concepts" className="btn-primary !px-6 !py-3 text-base">
              <Network className="h-5 w-5" aria-hidden /> Explorar conceptos
            </Link>
            <Link to="/journey" className="btn-ghost !px-6 !py-3 text-base">
              <RouteIcon className="h-5 w-5" aria-hidden /> Cómo se hizo
            </Link>
          </div>
        </motion.div>
      </section>

      <section className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-12">
        <div className="panel px-5 py-4 text-center">
          <p className="text-2xl font-bold tabular-nums text-accent-ink">{formatCount(counts.concepts)}</p>
          <p className="text-xs text-muted mt-0.5">Conceptos</p>
        </div>
        <div className="panel px-5 py-4 text-center">
          <p className="text-2xl font-bold tabular-nums text-accent-ink">{formatCount(counts.relations)}</p>
          <p className="text-xs text-muted mt-0.5">Relaciones</p>
        </div>
        <div className="panel px-5 py-4 text-center">
          <p className="text-2xl font-bold tabular-nums text-accent-ink">{formatCount(counts.areas)}</p>
          <p className="text-xs text-muted mt-0.5">Áreas</p>
        </div>
      </section>

      <section className="text-center text-sm text-muted">
        Explorá el mapa o mirá cómo se construyó.
      </section>
    </div>
  );
}
