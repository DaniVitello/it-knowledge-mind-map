import { describe, expect, it } from 'vitest';
import {
  buildTitleIndex, cleanExplanationText, normalizeWikiTarget,
  parseWikilinks, resolveWikiTarget, wikilinksToMarkdown,
} from './wikilinks';
import type { ConceptIndexEntry } from './types';

const concepts: ConceptIndexEntry[] = [
  { uid: 'c_IP', title: 'IP', slug: 'ip', area_uid: 'networking', numero: 2, marks_count: 0, sections_missing: [] },
  { uid: 'c_LB', title: 'Lenguaje Backend', slug: 'lenguaje-backend', area_uid: 'backend', numero: 4, marks_count: 0, sections_missing: [] },
];

describe('parseWikilinks', () => {
  it('separates text and links with an alias', () => {
    const tokens = parseWikilinks('Uso [[05 - Networking/02 - IP|IP]] a diario');
    expect(tokens).toHaveLength(3);
    expect(tokens[1]).toMatchObject({ kind: 'link', target: '05 - Networking/02 - IP', alias: 'IP', text: 'IP' });
  });
  it('a link without an alias uses the target as text', () => {
    const tokens = parseWikilinks('[[DNS]]');
    expect(tokens[0]).toMatchObject({ kind: 'link', text: 'DNS', target: 'DNS' });
  });
  it('text without links stays intact', () => {
    expect(parseWikilinks('hola mundo')).toEqual([{ kind: 'text', text: 'hola mundo' }]);
  });
});

describe('normalizeWikiTarget + resolution', () => {
  it('removes area prefix, numbering and extension', () => {
    expect(normalizeWikiTarget('05 - Networking & Internet/02 - IP.md')).toBe('ip');
    expect(normalizeWikiTarget('03 - Backend/04 - Lenguaje Backend#seccion')).toBe('lenguaje backend');
  });
  it('resolves against the title index', () => {
    const idx = buildTitleIndex(concepts);
    expect(resolveWikiTarget('05 - Networking & Internet/02 - IP', idx)?.uid).toBe('c_IP');
    expect(resolveWikiTarget('Lenguaje Backend', idx)?.uid).toBe('c_LB');
    expect(resolveWikiTarget('No Existe', idx)).toBeUndefined();
  });
});

describe('wikilinksToMarkdown', () => {
  it('converts to ikm:// links with the encoded target', () => {
    const md = wikilinksToMarkdown('Mirá [[03 - Backend/04 - Lenguaje Backend|el lenguaje]]');
    expect(md).toContain('[el lenguaje](ikm://');
    expect(md).toContain(encodeURIComponent('03 - Backend/04 - Lenguaje Backend'));
  });
});

describe('cleanExplanationText', () => {
  it('cleans the Relacionados prefix and shows the alias', () => {
    const raw = '[Relacionados] - [[03 - Backend/04 - Lenguaje Backend|Lenguaje Backend]] · *Backend*';
    expect(cleanExplanationText(raw)).toBe('Lenguaje Backend · Backend');
  });
  it('without an alias it uses the note name without numbering', () => {
    expect(cleanExplanationText('[[05 - Networking & Internet/02 - IP]]')).toBe('IP');
  });
});