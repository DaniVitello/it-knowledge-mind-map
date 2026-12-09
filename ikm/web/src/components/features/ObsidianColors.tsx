/** Editor de color del modo Obsidian: colores por jerarquía (centro, jefes de
 * área, conceptos) + override opcional por área para sus conceptos (como los
 * grupos de Obsidian). Los cambios se aplican en vivo al grafo. */
import { RotateCcw } from 'lucide-react';
import type { ObsidianColors } from '../../lib/obsidianColors';

export default function ObsidianColorPanel({ colors, setMono, setRoot, setBoss, setArea, reset, areas }: {
  colors: ObsidianColors;
  setMono: (c: string) => void;
  setRoot: (c: string) => void;
  setBoss: (c: string) => void;
  setArea: (uid: string, c: string | null) => void;
  reset: () => void;
  areas: { uid: string; name: string }[];
}) {
  const hierarchy: { label: string; value: string; onChange: (c: string) => void; aria: string }[] = [
    { label: 'Centro (Mercado IT)', value: colors.root, onChange: setRoot, aria: 'Color del nodo central' },
    { label: 'Jefes de área', value: colors.boss, onChange: setBoss, aria: 'Color de los jefes de área' },
    { label: 'Conceptos (los chicos)', value: colors.mono, onChange: setMono, aria: 'Color de los conceptos' },
  ];
  return (
    <div className="absolute right-3 top-3 z-30 panel p-3 w-64 max-h-[75%] overflow-y-auto" role="dialog" aria-label="Colores del grafo Obsidian">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-faint">Color de nodos</h3>
        <button className="btn-ghost !p-1" onClick={reset} title="Restablecer colores por jerarquía" aria-label="Restablecer colores por jerarquía">
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>
      <div className="space-y-1.5 mb-3">
        {hierarchy.map((row) => (
          <label key={row.label} className="flex items-center justify-between gap-2 text-xs text-muted">
            <span>{row.label}</span>
            <input
              type="color"
              value={row.value}
              onChange={(e) => row.onChange(e.target.value)}
              className="h-7 w-10 cursor-pointer rounded border border-line/50 bg-transparent shrink-0"
              aria-label={row.aria}
            />
          </label>
        ))}
      </div>
      <p className="text-[11px] text-faint mb-2">Conceptos por área (opcional, como los grupos de Obsidian):</p>
      <div className="space-y-1.5">
        {areas.map((a) => (
          <label key={a.uid} className="flex items-center justify-between gap-2 text-xs text-muted">
            <span className="truncate">{a.name}</span>
            <span className="flex items-center gap-1 shrink-0">
              <input
                type="color"
                value={colors.areas[a.uid] ?? colors.mono}
                onChange={(e) => setArea(a.uid, e.target.value)}
                className="h-6 w-8 cursor-pointer rounded border border-line/50 bg-transparent"
                aria-label={`Color de los conceptos de ${a.name}`}
              />
              {colors.areas[a.uid] && (
                <button
                  className="text-faint hover:text-ink text-sm leading-none px-0.5"
                  onClick={() => setArea(a.uid, null)}
                  title="Quitar color de área"
                  aria-label={`Quitar color de área de ${a.name}`}
                >×</button>
              )}
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}
