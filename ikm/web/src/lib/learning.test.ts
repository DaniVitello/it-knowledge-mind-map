import { describe, expect, it } from 'vitest';
import { buildPrereqs, learningPath, nextSteps, nearestPassage, parseQuestions } from './learning';
import type { GraphData, GraphEdge } from './types';

const node = (uid: string, area = 'a') => ({ uid, title: uid.toUpperCase(), slug: uid, area_uid: area, grado: 1, x: 0, y: 0 });
const edge = (source: string, target: string, type = 'prerequisite'): GraphEdge =>
  ({ uid: `${source}-${target}`, source, target, type, cross_area: false, has_explanation: true });
const graph = (uids: string[], edges: GraphEdge[]): GraphData => ({ nodes: uids.map((u) => node(u)), edges });

describe('learningPath', () => {
  it('pone cada prerequisito antes de lo que habilita y el objetivo al final', () => {
    const g = graph(['ip', 'tcp', 'http', 'tls', 'https', 'css'], [
      edge('ip', 'tcp'), edge('tcp', 'http'), edge('tcp', 'tls'), edge('http', 'https'), edge('tls', 'https'),
      edge('css', 'https', 'uses'),
    ]);
    const path = learningPath(buildPrereqs(g), 'https');
    expect(path).toHaveLength(5);
    expect(path[path.length - 1]).toBe('https');
    for (const [a, b] of [['ip', 'tcp'], ['tcp', 'http'], ['tcp', 'tls'], ['http', 'https'], ['tls', 'https']]) {
      expect(path.indexOf(a)).toBeLessThan(path.indexOf(b));
    }
  });
  it('en un ciclo manda el orden del temario, y nada queda bloqueado para siempre', () => {
    // subredes -> rutas -> ip -> subredes; "z" cuelga del ciclo.
    const g = graph(['subredes', 'rutas', 'ip', 'z'], [
      edge('subredes', 'rutas'), edge('rutas', 'ip'), edge('ip', 'subredes'), edge('rutas', 'z'),
    ]);
    const p = buildPrereqs(g, new Map([['ip', 1], ['subredes', 2], ['rutas', 3], ['z', 0]]));
    expect(learningPath(p, 'z')).toEqual(['ip', 'subredes', 'rutas', 'z']);
    expect(nextSteps(p, new Set())).toEqual(['ip']);
  });
  it('con profundidad limitada deja solo lo cercano al objetivo', () => {
    const p = buildPrereqs(graph(['a', 'b', 'c', 'd'], [edge('a', 'b'), edge('b', 'c'), edge('c', 'd')]));
    expect(learningPath(p, 'd', 2)).toEqual(['b', 'c', 'd']);
    expect(learningPath(p, 'd')).toEqual(['a', 'b', 'c', 'd']);
  });
  it('un concepto sin prerequisitos es su propia ruta; uno desconocido, ninguna', () => {
    const p = buildPrereqs(graph(['a'], []));
    expect(learningPath(p, 'a')).toEqual(['a']);
    expect(learningPath(p, 'zz')).toEqual([]);
  });
});

describe('nextSteps', () => {
  const p = buildPrereqs(graph(['a', 'b', 'c', 'd', 'e'], [edge('a', 'b'), edge('a', 'c'), edge('b', 'd'), edge('c', 'd')]));
  it('sin progreso sugiere bases: sin prerequisitos y que habilitan más', () => {
    expect(nextSteps(p, new Set())[0]).toBe('a');
    expect(nextSteps(p, new Set())).not.toContain('d');
  });
  it('sugiere solo lo que ya tiene todos sus prerequisitos sabidos', () => {
    expect(nextSteps(p, new Set(['a'])).slice(0, 2)).toEqual(['b', 'c']);
    expect(nextSteps(p, new Set(['a', 'b']))).not.toContain('d');
    expect(nextSteps(p, new Set(['a', 'b', 'c']))[0]).toBe('d');
  });
});

describe('preguntas de repaso', () => {
  it('separa la lista numerada y une las líneas que continúan', () => {
    expect(parseQuestions('1. ¿Qué es A?  \r\n2) ¿Qué es B\r\n   en detalle?\r\n')).toEqual(['¿Qué es A?', '¿Qué es B en detalle?']);
    expect(parseQuestions('')).toEqual([]);
  });
  it('busca el pasaje de la ficha más cercano, sin usar las preguntas ni las conexiones', () => {
    const r = nearestPassage('¿Por qué el encabezado Host es obligatorio?', {
      objetivo: 'Transferir documentos.',
      detalles: 'Otra cosa.\n\nEl encabezado Host es obligatorio porque un servidor aloja varios sitios.',
      preguntas_repaso: '¿Por qué el encabezado Host es obligatorio?',
    });
    expect(r).toEqual({ section: 'detalles', text: 'El encabezado Host es obligatorio porque un servidor aloja varios sitios.' });
    expect(nearestPassage('¿Qué pasa con xyzzy?', { objetivo: 'Nada que ver.' })).toBeNull();
  });
});
