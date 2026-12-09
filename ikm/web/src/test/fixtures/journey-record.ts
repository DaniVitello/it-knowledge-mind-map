import type { JourneyRecordData } from '../../lib/types';

/** Registro ficticio SOLO para tests de renderizado. No es un registro curado. */
export const journeyRecordFixture: JourneyRecordData = {
  uid: 'j_FIXTURE001',
  slug: 'registro-fixture',
  title: 'Registro fixture de prueba',
  kind: ['project'],
  period: { start: '2026-01-15', end: '2026-02-01', precision: 'day', basis: 'documented' },
  context: 'Contexto del fixture.',
  objective: 'Objetivo del fixture.',
  description: 'Descripción del registro fixture.',
  decisions: ['Decisión fixture uno'],
  problems: ['Problema fixture'],
  solutions: ['Solución fixture'],
  results: ['Resultado fixture'],
  tools: ['TypeScript'],
  technologies: ['React'],
  topics: ['frontend'],
  stage: 'fixture',
  evidence_uids: ['e_FIXTURE001'],
  concept_uids: ['c_FIXTURE001'],
  publication: 'approved',
  content_hash: 'fixture-hash',
};
