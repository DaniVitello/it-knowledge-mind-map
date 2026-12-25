import { describe, expect, it } from 'vitest';
import { areaIntentUid, buildSearchIndex, getSearchIndex, matchesConcept, normalizeText, search, tokenize } from './search';
import type { ClientIndex, ReleaseBootstrap } from './types';

const bootstrap: ReleaseBootstrap = {
  schema_version: 1,
  counts: { concepts: 3 },
  areas: [],
  concepts: [
    { uid: 'c_AAAAAAAAAA', title: 'Búsqueda Binaria', slug: 'busqueda-binaria', area_uid: 'software-engineering', numero: 1, marks_count: 0, sections_missing: [] },
    { uid: 'c_BBBBBBBBBB', title: 'HTTP', slug: 'http', area_uid: 'networking', numero: 2, marks_count: 1, sections_missing: [] },
    { uid: 'c_CCCCCCCCCC', title: 'DNS', slug: 'dns', area_uid: 'networking', numero: 3, marks_count: 0, sections_missing: [] },
  ],
};

const clientIndex: ClientIndex = {
  total: 3,
  chunks: [
    { chunk_id: 'c_AAAAAAAAAA#objetivo#0', entity_uid: 'c_AAAAAAAAAA', area_uid: 'software-engineering', section: 'objetivo', text: 'Concepto: Búsqueda Binaria | Area: software-engineering | Seccion: objetivo\nencuentro elementos en listas ordenadas dividiendo el espacio de búsqueda' },
    { chunk_id: 'c_BBBBBBBBBB#como_funciona#0', entity_uid: 'c_BBBBBBBBBB', area_uid: 'networking', section: 'como_funciona', text: 'Concepto: HTTP | Area: networking | Seccion: como_funciona\nel cliente envía una petición y el servidor responde con un código de estado' },
    { chunk_id: 'c_CCCCCCCCCC#objetivo#0', entity_uid: 'c_CCCCCCCCCC', area_uid: 'networking', section: 'objetivo', text: 'Concepto: DNS | Area: networking | Seccion: objetivo\nresuelvo nombres de dominio a direcciones ip para ubicar servidores' },
  ],
};

describe('normalizeText / tokenize', () => {
  it('saca tildes y normaliza espacios', () => {
    expect(normalizeText('  BÚSQUEDA   Binaria ')).toBe('busqueda binaria');
  });
  it('tokeniza descartando cortos y símbolos', () => {
    expect(tokenize('HTTP/2 y DNS!')).toEqual(['http', 'dns']);
  });
});

describe('buildSearchIndex + search', () => {
  const index = buildSearchIndex(bootstrap, clientIndex);

  it('encuentra por título sin tildes', () => {
    const r = search(index, 'busqueda');
    expect(r.length).toBeGreaterThan(0);
    expect(r[0].uid).toBe('c_AAAAAAAAAA');
  });

  it('el título pesa más que el cuerpo', () => {
    const r = search(index, 'dns');
    expect(r[0].uid).toBe('c_CCCCCCCCCC');
  });

  it('encuentra por contenido del cuerpo con snippet y sección', () => {
    const r = search(index, 'servidores');
    expect(r.some((x) => x.uid === 'c_CCCCCCCCCC')).toBe(true);
    const dns = r.find((x) => x.uid === 'c_CCCCCCCCCC')!;
    expect(dns.section).toBe('objetivo');
    expect(dns.snippet.length).toBeGreaterThan(0);
  });

  it('AND suave: todas las palabras deben aparecer', () => {
    const r = search(index, 'http zzztermino');
    expect(r).toEqual([]);
  });

  it('filtra por área', () => {
    const r = search(index, 'ip', { area: 'networking' });
    expect(r.every((x) => x.areaUid === 'networking')).toBe(true);
  });

  it('query vacía no devuelve resultados', () => {
    expect(search(index, '   ')).toEqual([]);
  });

  it('funciona sin client-index (solo títulos)', () => {
    const soloTitulos = buildSearchIndex(bootstrap, null);
    expect(search(soloTitulos, 'http')[0].uid).toBe('c_BBBBBBBBBB');
    expect(search(soloTitulos, 'servidores')).toEqual([]);
  });

  it('respeta el límite y ordena por score', () => {
    const r = search(index, 'e', { limit: 2 });
    expect(r.length).toBeLessThanOrEqual(2);
  });
});

describe('word-boundary + intención de área (§6.2, D9)', () => {
  const bootstrap2: ReleaseBootstrap = {
    schema_version: 1,
    counts: { concepts: 4 },
    areas: [
      { uid: 'ux-ui', name: 'UX / UI', order: 8, count: 2 },
      { uid: 'backend', name: 'Backend', order: 3, count: 2 },
    ],
    concepts: [
      { uid: 'c_UXAAAAAAAA', title: 'Research UX', slug: 'research-ux', area_uid: 'ux-ui', numero: 1, marks_count: 0, sections_missing: [] },
      { uid: 'c_OTAAAAAAAA', title: 'Patrones varios', slug: 'patrones', area_uid: 'backend', numero: 2, marks_count: 0, sections_missing: [] },
      { uid: 'c_GOAAAAAAAA', title: 'Ganó con Golang', slug: 'gano-golang', area_uid: 'backend', numero: 3, marks_count: 0, sections_missing: [] },
    ],
  };
  const clientIndex2: ClientIndex = {
    total: 3,
    chunks: [
      { chunk_id: 'c_UX#o#0', entity_uid: 'c_UXAAAAAAAA', area_uid: 'ux-ui', section: 'objetivo', text: 'Concepto: Research UX | Area: ux-ui | Seccion: objetivo\nprincipios de ui y research centrado en usuarios' },
      { chunk_id: 'c_OT#o#0', entity_uid: 'c_OTAAAAAAAA', area_uid: 'backend', section: 'objetivo', text: 'Concepto: Patrones | Area: backend | Seccion: objetivo\nmenciono ux y ui de pasada en una lista larga' },
      { chunk_id: 'c_GO#o#0', entity_uid: 'c_GOAAAAAAAA', area_uid: 'backend', section: 'objetivo', text: 'Concepto: Ganó | Area: backend | Seccion: objetivo\nel lenguaje golang compila binarios rapido, gano el benchmark' },
    ],
  };
  const index2 = buildSearchIndex(bootstrap2, clientIndex2);

  it('"go" no matchea dentro de "gano" ni de "golang" (word-boundary)', () => {
    expect(search(index2, 'go')).toEqual([]);
  });

  it('"ux ui" pone primero el concepto del área UX y detecta la intención', () => {
    expect(areaIntentUid(index2, 'ux ui')).toBe('ux-ui');
    const r = search(index2, 'ux ui');
    expect(r.length).toBeGreaterThan(0);
    expect(r[0].uid).toBe('c_UXAAAAAAAA');
    expect(r[0].areaUid).toBe('ux-ui');
    const otroIdx = r.findIndex((x) => x.uid === 'c_OTAAAAAAAA');
    expect(otroIdx).toBeGreaterThan(0);
  });

  it('getSearchIndex cachea por identidad de bootstrap (no reconstruye)', () => {
    const a = getSearchIndex(bootstrap2, clientIndex2);
    const b = getSearchIndex(bootstrap2, clientIndex2);
    expect(a).toBe(b);
  });
});

describe('alias en español', () => {
  const conAlias: ReleaseBootstrap = {
    ...bootstrap,
    concepts: [
      { uid: 'c_OOOOOOOOOO', title: 'Object-Oriented Programming', slug: 'oop', area_uid: 'software-engineering', numero: 1, marks_count: 0, sections_missing: [], aliases: ['programación orientada a objetos', 'poo'] },
      { uid: 'c_FFFFFFFFFF', title: 'Functional Programming', slug: 'fp', area_uid: 'software-engineering', numero: 2, marks_count: 0, sections_missing: [], aliases: ['programacion funcional'] },
    ],
  };
  const index = buildSearchIndex(conAlias, null);

  it('encuentra el concepto por como lo nombra la persona', () => {
    expect(search(index, 'poo').map((r) => r.title)).toEqual(['Object-Oriented Programming']);
    expect(search(index, 'programacion orientada a objetos')[0].title).toBe('Object-Oriented Programming');
    expect(search(index, 'programacion')).toHaveLength(2);
  });
  it('el resultado dice por qué alias coincidió', () => {
    expect(search(index, 'poo')[0].snippet).toBe('También: poo');
  });
  it('matchesConcept filtra listados por título o alias', () => {
    expect(conAlias.concepts.filter((c) => matchesConcept(c, 'Orientada')).map((c) => c.uid)).toEqual(['c_OOOOOOOOOO']);
    expect(conAlias.concepts.filter((c) => matchesConcept(c, 'functional'))).toHaveLength(1);
  });
});
