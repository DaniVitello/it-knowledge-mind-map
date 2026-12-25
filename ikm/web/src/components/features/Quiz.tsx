/** Review of a concept page: one question at a time, a hint from the page itself and self-assessment. */
import { useState } from 'react';
import type { ConceptSections } from '@contracts/index';
import { SECTION_LABELS, type SectionKey } from '../../lib/format';
import { nearestPassage } from '../../lib/learning';
import { PASS, applyReview, updateProgress } from '../../state/progress';
import Markdown from '../ui/Markdown';

const RATINGS = [
  { label: 'No la sabía', value: 0 },
  { label: 'A medias', value: 0.5 },
  { label: 'La sabía', value: 1 },
];

export default function Quiz({ uid, questions, sections }: { uid: string; questions: string[]; sections: ConceptSections }) {
  const [scores, setScores] = useState<number[]>([]);
  const [hint, setHint] = useState(false);
  const i = scores.length;

  const rate = (value: number) => {
    const next = [...scores, value];
    setScores(next);
    setHint(false);
    if (next.length === questions.length) {
      updateProgress((p) => applyReview(p, uid, next.reduce((a, b) => a + b, 0) / next.length));
    }
  };

  if (i >= questions.length) {
    const passed = scores.reduce((a, b) => a + b, 0) / scores.length >= PASS;
    const weak = questions.filter((_, k) => scores[k] < 1);
    return (
      <div className="panel p-4 space-y-3" role="status">
        <p className="text-sm font-medium">
          {passed ? 'Concepto sabido. Vuelve a repaso dentro de unos días.' : 'Queda en curso. Vuelve a repaso mañana.'}
        </p>
        {weak.length > 0 && (
          <div className="text-sm text-muted">
            <p className="mb-1">Para reforzar:</p>
            <ul className="list-disc pl-5 space-y-1">{weak.map((q) => <li key={q}>{q}</li>)}</ul>
          </div>
        )}
        <button className="btn-ghost !py-1.5 text-xs" onClick={() => setScores([])}>Repetir el repaso</button>
      </div>
    );
  }

  const passage = hint ? nearestPassage(questions[i], sections) : null;
  return (
    <div className="panel p-4 space-y-3">
      <p className="text-xs text-faint">Pregunta {i + 1} de {questions.length}</p>
      <div className="text-sm font-medium" aria-live="polite"><Markdown text={questions[i]} /></div>
      {!hint && <button className="btn-ghost !py-1.5 text-xs" onClick={() => setHint(true)}>Ver pista en la ficha</button>}
      {hint && (passage ? (
        <div className="border-l-2 border-line pl-3 text-sm">
          <p className="text-[11px] text-faint mb-1">
            Pasaje más cercano, en “{SECTION_LABELS[passage.section as SectionKey] ?? passage.section}”
          </p>
          <Markdown text={passage.text} />
        </div>
      ) : <p className="text-xs text-faint">La ficha no tiene un pasaje cercano a esta pregunta.</p>)}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Autoevaluación">
        {RATINGS.map((r) => (
          <button key={r.label} className="btn-ghost !py-1.5 text-xs" onClick={() => rate(r.value)}>{r.label}</button>
        ))}
      </div>
    </div>
  );
}
