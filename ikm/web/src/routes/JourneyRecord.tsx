/** /journey/r/:uid/:slug — registro individual del Journey.
 * Los registros viajan en `journey/records.json` del release (solo aprobados).
 * Sin archivo o sin uid: estado honesto, nunca contenido inventado.
 */
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { EmptyState } from '../components/ui';
import type { JourneyRecordData } from '../lib/types';
import type { JourneyKind, PeriodBasis } from '@contracts/index';

const KIND_LABELS: Record<JourneyKind, string> = {
  project: 'Proyecto',
  role: 'Rol',
  course: 'Curso',
  certification: 'Certificación',
  self_study: 'Autoestudio',
  job_change: 'Cambio laboral',
  other: 'Otro',
};

const BASIS_LABELS: Record<PeriodBasis, string> = {
  documented: 'documentado',
  confirmed_from_metadata: 'confirmado desde metadatos',
};

/** Records aprobados del release; [] si el archivo no existe o falla la carga. */
export async function fetchJourneyRecords(): Promise<JourneyRecordData[]> {
  try {
    const res = await fetch(`${import.meta.env.BASE_URL}release/journey/records.json`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) return [];
    const data: unknown = await res.json();
    return Array.isArray(data) ? (data as JourneyRecordData[]) : [];
  } catch {
    return [];
  }
}

function ListSection({ title, items }: { title: string; items?: string[] | null }) {
  if (!items || items.length === 0) return null;
  return (
    <section>
      <h2 className="text-sm font-semibold mb-1">{title}</h2>
      <ul className="list-disc ps-5 text-sm text-muted leading-relaxed">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

export function JourneyRecordView({ record }: { record: JourneyRecordData }) {
  const period = record.period
    ? `${record.period.start}${record.period.end ? ` — ${record.period.end}` : ''} (${BASIS_LABELS[record.period.basis] ?? record.period.basis})`
    : null;
  return (
    <article className="max-w-3xl mx-auto px-4 sm:px-6 py-10 space-y-6">
      <header>
        <h1 className="text-3xl font-bold">{record.title}</h1>
        <div className="flex flex-wrap gap-2 mt-3">
          {record.kind?.map((kind) => (
            <span key={kind} className="chip bg-accent/12 text-accent-ink border border-accent/25">
              {KIND_LABELS[kind] ?? kind}
            </span>
          ))}
          {record.stage && <span className="chip bg-raised/70 text-muted border border-line/60">{record.stage}</span>}
          {record.publication && (
            <span className="chip bg-raised/70 text-muted border border-line/60">
              Publicación: {record.publication}
            </span>
          )}
        </div>
        {period && <p className="text-sm text-muted mt-3">{period}</p>}
      </header>

      {record.context && (
        <p className="text-sm text-muted leading-relaxed">{record.context}</p>
      )}
      {record.objective && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Objetivo</h2>
          <p className="text-sm text-muted leading-relaxed">{record.objective}</p>
        </section>
      )}
      {record.description && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Descripción</h2>
          <p className="text-sm text-muted leading-relaxed">{record.description}</p>
        </section>
      )}

      <ListSection title="Problemas" items={record.problems} />
      <ListSection title="Soluciones" items={record.solutions} />
      <ListSection title="Decisiones" items={record.decisions} />
      <ListSection title="Resultados" items={record.results} />

      {(record.tools?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Herramientas</h2>
          <div className="flex flex-wrap gap-2">
            {record.tools!.map((tool) => (
              <span key={tool} className="chip bg-raised/70 text-muted border border-line/60">{tool}</span>
            ))}
          </div>
        </section>
      )}
      {(record.technologies?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Tecnologías</h2>
          <div className="flex flex-wrap gap-2">
            {record.technologies!.map((tech) => (
              <span key={tech} className="chip bg-raised/70 text-muted border border-line/60">{tech}</span>
            ))}
          </div>
        </section>
      )}

      {(record.concept_uids?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Conceptos enlazados</h2>
          <ul className="flex flex-wrap gap-2">
            {record.concept_uids!.map((cuid) => (
              <li key={cuid}>
                <Link to={`/kb/c/${cuid}/${cuid}`} className="chip bg-accent/12 text-accent-ink border border-accent/25">
                  {cuid}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(record.evidence_uids?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold mb-1">Evidencia</h2>
          <ul className="font-mono text-xs text-muted space-y-1">
            {record.evidence_uids!.map((euid) => (
              <li key={euid}>{euid}</li>
            ))}
          </ul>
        </section>
      )}

      <footer>
        <Link to="/journey" className="btn-ghost">Volver al Journey</Link>
      </footer>
    </article>
  );
}

export default function JourneyRecord() {
  const { uid } = useParams();
  const [records, setRecords] = useState<JourneyRecordData[]>([]);

  useEffect(() => {
    let alive = true;
    void fetchJourneyRecords().then((data) => {
      if (alive) setRecords(data);
    });
    return () => {
      alive = false;
    };
  }, []);

  const record = records.find((r) => r.uid === uid);
  if (!record) {
    return (
      <div className="p-8">
        <EmptyState
          title="Registro no disponible"
          action={<Link to="/journey" className="btn-primary">Volver al Journey</Link>}
        >
          El registro “{uid}” no está disponible. Los registros del Journey se
          publican solo después de la curaduría y aprobación del autor.
        </EmptyState>
      </div>
    );
  }

  return <JourneyRecordView record={record} />;
}
