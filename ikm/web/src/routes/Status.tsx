/** /status — qué tan completo está el mapa y qué viene después.
 * Muestra lo mismo que usa el orquestador para decidir qué investigar. */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardCheck } from 'lucide-react';
import { EmptyState } from '../components/ui';
import { useKnowledge, useRelease } from '../lib/release';
import { GAP_LABELS } from '../lib/knowledge';

export default function Status() {
  const { byUid, byArea, areaByUid } = useRelease();
  const { data, isError } = useKnowledge();
  const [area, setArea] = useState('');

  if (isError) {
    return <div className="p-8"><EmptyState title="Estado no disponible">Este release no trae la medición del contenido.</EmptyState></div>;
  }
  if (!data) return <p role="status" className="p-8 text-sm text-muted">Cargando…</p>;

  const total = data.by_area.reduce((n, a) => n + a.concepts, 0);
  const sourced = data.by_area.reduce((n, a) => n + a.with_sources, 0);
  const pending = (area ? byArea.get(area) ?? [] : [...byUid.values()]).filter((c) => data.gaps[c.uid]);
  const shown = area ? pending : pending.filter((c) => data.gaps[c.uid].some((g) => g !== 'fuentes'));

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <header>
        <h1 className="text-2xl font-bold inline-flex items-center gap-2.5">
          <ClipboardCheck className="h-6 w-6 text-accent-ink" aria-hidden /> Estado del mapa
        </h1>
        <p className="text-sm text-muted leading-relaxed mt-2 max-w-2xl">
          {sourced} de {total} notas citan fuentes.
          {sourced < total && ' Las que no citan sirven para orientarse: conviene contrastar lo importante antes de usarlo.'}
        </p>
      </header>

      <section aria-labelledby="por-area">
        <h2 id="por-area" className="text-lg font-semibold mb-3">Por área</h2>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-muted border-b border-line/50">
                <th scope="col" className="px-4 py-2.5 font-medium">Área</th>
                <th scope="col" className="px-4 py-2.5 font-medium text-right">Notas</th>
                <th scope="col" className="px-4 py-2.5 font-medium text-right">Con fuentes</th>
                <th scope="col" className="px-4 py-2.5 font-medium text-right">Completas</th>
              </tr>
            </thead>
            <tbody>
              {data.by_area.map((a) => (
                <tr key={a.uid} className="border-b border-line/30 last:border-0">
                  <th scope="row" className="px-4 py-2 font-normal text-left">
                    <Link className="hover:text-accent-ink hover:underline" to={`/kb/${a.uid}`}>{areaByUid.get(a.uid)?.name ?? a.uid}</Link>
                  </th>
                  <td className="px-4 py-2 text-right tabular-nums">{a.concepts}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{a.with_sources}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{a.complete}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {data.missing.length > 0 && (
        <section aria-labelledby="proximos">
          <h2 id="proximos" className="text-lg font-semibold mb-3">Próximos conceptos</h2>
          <ul className="panel divide-y divide-line/30">
            {data.missing.map((m) => (
              <li key={m.title} className="px-4 py-2.5 text-sm">
                <span className="font-medium">{m.title}</span>
                <span className="text-muted"> · {areaByUid.get(m.area_uid)?.name ?? m.area_uid}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="pendientes">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 id="pendientes" className="text-lg font-semibold">Qué falta completar</h2>
          <label className="text-xs text-muted">
            Área{' '}
            <select className="rounded-lg border border-line bg-surface px-2 py-1 text-ink" value={area} onChange={(e) => setArea(e.target.value)}>
              <option value="">Lo más urgente</option>
              {data.by_area.map((a) => <option key={a.uid} value={a.uid}>{areaByUid.get(a.uid)?.name ?? a.uid}</option>)}
            </select>
          </label>
        </div>
        {shown.length === 0 ? <p className="text-sm text-muted">Nada pendiente acá.</p> : (
          <ul aria-label="Notas por completar" className="panel divide-y divide-line/30">
            {shown.map((c) => (
              <li key={c.uid} className="px-4 py-2.5 text-sm flex flex-wrap justify-between gap-x-4">
                <Link className="font-medium hover:text-accent-ink hover:underline" to={`/kb/c/${c.uid}/${c.slug}`}>{c.title}</Link>
                <span className="text-xs text-muted">{data.gaps[c.uid].map((g) => GAP_LABELS[g] ?? g).join(' · ')}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
