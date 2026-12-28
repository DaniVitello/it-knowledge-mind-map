/** App shell: areas sidebar, topbar with global search (Ctrl+K), transitions per
 * route and mobile navigation. Keyboard accessible.
 */
import { useEffect, useState, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useGsapEntrance } from '../../hooks/useGsapEntrance';
import { BookOpen, ChevronDown, ChevronRight, GraduationCap, ListChecks, Menu, MessageSquare, Moon, Network, Search, Sun, X } from 'lucide-react';
import { useRelease } from '../../lib/release';
import { ExplorationProvider } from '../../hooks/useExploration';
import { useTheme } from '../../lib/theme';
import { areaColor } from '../../lib/format';
import { VERSION_LABEL } from '../../lib/version';
import CommandPalette from '../features/CommandPalette';
import Onboarding from '../features/Onboarding';

const NAV = [
  { to: '/plan', label: 'Mi plan', icon: ListChecks },
  { to: '/graph', label: 'Grafo', icon: Network },
  { to: '/learn', label: 'Aprender', icon: GraduationCap },
  { to: '/chat', label: 'Chat', icon: MessageSquare },
];

const KB_TREE_KEY = 'ikm-kb-tree';

function navClass({ isActive }: { isActive: boolean }): string {
  return `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
    isActive ? 'bg-accent/15 text-accent-ink' : 'text-muted hover:text-ink hover:bg-raised/70'
  }`;
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { areas } = useRelease();
  // §6.1: KB as a collapsible item with the areas inside; persists in localStorage.
  const [kbOpen, setKbOpen] = useState<boolean>(() => {
    try {
      return localStorage.getItem(KB_TREE_KEY) === 'open';
    } catch {
      return false;
    }
  });
  const toggleKb = () =>
    setKbOpen((o) => {
      const next = !o;
      try {
        localStorage.setItem(KB_TREE_KEY, next ? 'open' : 'closed');
      } catch { /* no storage: memory only */ }
      return next;
    });
  return (
    <div className="flex flex-col h-full">
      <NavLink to="/" className="flex items-center gap-2.5 px-4 pt-5 pb-4" onClick={onNavigate}>
        <span className="h-9 w-9 rounded-xl bg-gradient-to-br from-orange-600 to-amber-400 flex items-center justify-center shadow-glow">
          <Network className="h-5 w-5 text-on-accent" aria-hidden />
        </span>
        <span>
          <span className="block font-semibold leading-tight">IT Knowledge Map</span>
          <span className="block text-[11px] text-faint">Mapa de conceptos</span>
        </span>
      </NavLink>

      <nav aria-label="Principal" className="px-3 space-y-0.5">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={navClass} onClick={onNavigate}>
            <Icon className="h-4 w-4" aria-hidden /> {label}
          </NavLink>
        ))}
        <button
          type="button"
          className={`${navClass({ isActive: false })} w-full text-left`}
          onClick={toggleKb}
          aria-expanded={kbOpen}
          aria-controls="kb-areas"
        >
          <BookOpen className="h-4 w-4" aria-hidden /> Knowledge Base
          {kbOpen
            ? <ChevronDown className="ml-auto h-3.5 w-3.5" aria-hidden />
            : <ChevronRight className="ml-auto h-3.5 w-3.5" aria-hidden />}
        </button>
        {kbOpen && (
          <ul id="kb-areas" className="space-y-0.5 pl-4" aria-label="Áreas de la Knowledge Base">
            {areas.map((a) => (
              <li key={a.uid}>
                <NavLink to={`/kb/${a.uid}`} className={navClass} onClick={onNavigate} title={a.name}>
                  <span aria-hidden className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: areaColor(a.uid) }} />
                  <span className="truncate">{a.name}</span>
                  <span className="ml-auto text-xs text-faint tabular-nums">{a.count}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <div className="flex-1" />

      <div className="px-4 py-3 border-t border-line/50 text-[11px] text-faint flex gap-4">
        <NavLink to="/status" className="hover:text-muted underline-offset-2 hover:underline" onClick={onNavigate}>
          Estado del mapa
        </NavLink>
        <NavLink to="/privacy" className="hover:text-muted underline-offset-2 hover:underline" onClick={onNavigate}>
          Privacidad
        </NavLink>
        <span className="ml-auto tabular-nums">{VERSION_LABEL}</span>
      </div>
    </div>
  );
}

function MobileTabBar() {
  // §6.1: on mobile the KB tab opens /concepts (the /kb page no longer exists).
  const tabs = [
    { to: '/plan', label: 'Mi plan', icon: ListChecks },
    { to: '/graph', label: 'Grafo', icon: Network },
    { to: '/concepts', label: 'KB', icon: BookOpen },
    { to: '/learn', label: 'Aprender', icon: GraduationCap },
    { to: '/chat', label: 'Chat', icon: MessageSquare },
  ];
  return (
    <nav aria-label="Navegación móvil" className="lg:hidden fixed bottom-0 inset-x-0 z-40 border-t border-line/60 bg-surface/95 backdrop-blur flex">
      {tabs.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          className={({ isActive }) =>
            `flex-1 flex flex-col items-center gap-0.5 py-2 text-[10px] font-medium ${isActive ? 'text-accent-ink' : 'text-muted'}`
          }
        >
          <Icon className="h-5 w-5" aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

function MobileDrawer({ onClose }: { onClose: () => void }) {
  const backdropRef = useGsapEntrance<HTMLDivElement>([], { autoAlpha: 0, duration: 0.2 });
  const panelRef = useGsapEntrance<HTMLElement>([], { x: '-100%', autoAlpha: false, duration: 0.35, ease: 'power3.out' });
  return (
    <>
      <div
        ref={backdropRef}
        className="fixed inset-0 z-40 bg-black/50 lg:hidden"
        onClick={onClose}
        aria-hidden
      />
      <aside
        ref={panelRef}
        className="fixed inset-y-0 left-0 z-50 w-72 bg-surface border-r border-line/60 lg:hidden"
        aria-label="Menú de navegación"
      >
        <button
          className="absolute top-3 right-3 btn-ghost !p-1.5"
          onClick={onClose}
          aria-label="Cerrar menú"
        >
          <X className="h-4 w-4" />
        </button>
        <SidebarContent onNavigate={onClose} />
      </aside>
    </>
  );
}

function RouteTransition({ routeKey, children }: { routeKey: string; children: ReactNode }) {
  const ref = useGsapEntrance<HTMLDivElement>([routeKey], { y: 8, duration: 0.22 });
  return (
    <div ref={ref} key={routeKey}>
      {children}
    </div>
  );
}

function ShellInner() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const { theme, toggle } = useTheme();
  const location = useLocation();

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  useEffect(() => {
    setMobileNav(false);
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className="min-h-screen flex">
      <a href="#contenido" className="sr-only focus:not-sr-only focus:absolute focus:z-[100] focus:top-2 focus:left-2 btn-primary">
        Saltar al contenido
      </a>

      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-line/50 bg-surface/50 sticky top-0 h-screen">
        <SidebarContent />
      </aside>

      {mobileNav && <MobileDrawer onClose={() => setMobileNav(false)} />}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="shell-glass sticky top-0 z-30 border-b border-line/50 bg-canvas/80 backdrop-blur-md">
          <div className="flex items-center gap-2 px-4 h-14">
            <button className="btn-ghost !p-2 lg:hidden" onClick={() => setMobileNav(true)} aria-label="Abrir menú">
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex-1" />
            <button
              className="btn-ghost !py-1.5 text-muted min-w-[180px] justify-start"
              onClick={() => setPaletteOpen(true)}
              aria-label="Buscar conceptos (Ctrl+K)"
            >
              <Search className="h-4 w-4" aria-hidden />
              <span className="text-sm">Buscar…</span>
              <kbd className="ml-auto hidden sm:inline text-[10px] border border-line/70 rounded px-1.5 py-0.5 text-faint">Ctrl K</kbd>
            </button>
            <button
              className="btn-ghost !p-2"
              onClick={toggle}
              aria-label={theme === 'dark' ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main id="contenido" className="flex-1 min-w-0 pb-16 lg:pb-0">
          <RouteTransition routeKey={location.pathname}>
            <Outlet />
          </RouteTransition>
        </main>
      </div>

      <MobileTabBar />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
      <Onboarding />
    </div>
  );
}

export default function Shell() {
  return (
    <ExplorationProvider>
      <ShellInner />
    </ExplorationProvider>
  );
}
