/** knowledge.json: qué le falta al contenido del release (lo genera ikm/content/gaps.py). */
export interface Knowledge {
  schema_version: number;
  gaps: Record<string, string[]>;
  missing: { title: string; area_uid: string; ideas: string[]; mentioned_by: string[] }[];
  by_area: { uid: string; concepts: number; with_sources: number; complete: number }[];
}

export const GAP_LABELS: Record<string, string> = {
  secciones: 'faltan secciones',
  sin_verificar: 'afirmaciones sin verificar',
  fuentes: 'sin fuentes',
  conexiones: 'pocas conexiones',
};
