/** Landing pública en "/" — fuera del Shell de la app y sin datos del release
 * (contenido estático, §3.1 del handoff). */
import { Link } from 'react-router-dom';
import { BookOpen, MessageSquare, Network } from 'lucide-react';

const FEATURES = [
  {
    icon: BookOpen,
    title: 'Explore by area',
    text: 'Los 255 conceptos están agrupados en 10 áreas en el árbol lateral: entrá por la tuya y avanzá concepto a concepto.',
  },
  {
    icon: Network,
    title: 'Follow the connections',
    text: 'Cada relación explica por qué dos conceptos se conectan. Seguí una conexión en el grafo hasta llegar a un área nueva.',
  },
  {
    icon: MessageSquare,
    title: 'Ask the chat',
    text: 'El chat responde solo desde las notas del vault: cada respuesta muestra de dónde salió.',
  },
];

export default function Landing() {
  return (
    <div className="min-h-screen">
      <header className="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex items-center gap-2.5">
        <span className="h-9 w-9 rounded-xl bg-gradient-to-br from-orange-600 to-amber-400 flex items-center justify-center shadow-glow">
          <Network className="h-5 w-5 text-on-accent" aria-hidden />
        </span>
        <span className="font-semibold">IT Knowledge Map</span>
      </header>

      <main className="max-w-5xl mx-auto px-4 sm:px-6">
        <section className="relative text-center pt-10 pb-16">
          <div
            aria-hidden
            className="hero-aurora absolute inset-x-0 -top-10 h-72 pointer-events-none"
            style={{ background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgb(var(--c-accent) / 0.18), transparent)' }}
          />
          <h1 className="relative text-4xl sm:text-6xl font-bold tracking-tight mb-5">
            IT Knowledge Map
          </h1>
          <p className="relative text-lg font-semibold mb-3">255 IT concepts, connected.</p>
          <p className="relative text-muted max-w-2xl mx-auto leading-relaxed text-base sm:text-lg">
            Not another list of definitions: a map of how they relate, built from a real
            study vault. Explore it by area, follow a connection, or ask the chat.
          </p>
          <div className="relative flex flex-wrap items-center justify-center gap-4 mt-9">
            <Link to="/concepts" className="btn-primary !px-6 !py-3 text-base">
              Explorar el mapa
            </Link>
            <Link to="/graph" className="btn-ghost !px-6 !py-3 text-base">
              Ver el grafo
            </Link>
          </div>
        </section>

        <section className="grid gap-3 sm:grid-cols-3 mb-16" aria-label="Qué podés hacer">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <article key={title} className="panel p-5">
              <Icon className="h-5 w-5 text-accent-ink mb-2.5" aria-hidden />
              <h2 className="font-semibold text-sm mb-1.5">{title}</h2>
              <p className="text-xs text-muted leading-relaxed">{text}</p>
            </article>
          ))}
        </section>

        <footer className="border-t border-line/50 py-6 pb-10 text-center text-xs text-faint">
          Proyecto personal. El vault de estudio es privado; el mapa se publica como proyecto MIT.
        </footer>
      </main>
    </div>
  );
}
