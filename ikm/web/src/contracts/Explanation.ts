// Generado desde contracts. No editar a mano.
import type { ExplanationStatus } from './ExplanationStatus';
import type { ExplanationView } from './ExplanationView';
export interface Explanation {
  clarify?: (string) | null;
  core?: (string) | null;
  evidence_chunk_ids?: Array<string>;
  how?: (string) | null;
  status: ExplanationStatus;
  summary?: (string) | null;
  text: string;
  views?: Record<string, ExplanationView>;
  when?: (string) | null;
}
