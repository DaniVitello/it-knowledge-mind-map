/** Wikilinks de Obsidian: parseo, resolución contra el release y limpieza
 * de explicaciones quoted. Los links de navegación NO son relaciones.
 */
import type { AreaInfo, ConceptIndexEntry } from './types';
import { normalizeText } from './search';

export interface WikiToken {
  kind: 'text' | 'link';
  text: string;
  target?: string;
  alias?: string;
}

const WIKI_RE = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g;

export function parseWikilinks(text: string): WikiToken[] {
  const tokens: WikiToken[] = [];
  let last = 0;
  for (const m of text.matchAll(WIKI_RE)) {
    const idx = m.index ?? 0;
    if (idx > last) tokens.push({ kind: 'text', text: text.slice(last, idx) });
    const target = m[1].trim();
    const alias = m[2]?.trim();
    tokens.push({ kind: 'link', text: alias || target, target, alias });
    last = idx + m[0].length;
  }
  if (last < text.length) tokens.push({ kind: 'text', text: text.slice(last) });
  return tokens;
}

/** Normaliza un destino textual: '05 - Networking & Internet/02 - IP' -> 'ip'. */
export function normalizeWikiTarget(target: string): string {
  let t = (target || '').split('#')[0].split('|')[0].trim();
  t = t.replace(/\\/g, '/');
  if (t.includes('/')) t = t.split('/').pop() ?? t;
  t = t.replace(/\.md$/i, '');
  t = t.replace(/^\d+\s*-\s*/, '');
  return normalizeText(t);
}

export type TitleIndex = Map<string, ConceptIndexEntry>;

/** 'Networking / Internet' y '05 - Networking & Internet' -> 'networking internet'. */
function areaKey(name: string): string {
  return normalizeText(name).replace(/^\d+\s*-\s*/, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

/** Indexa por título y por área + título: hay títulos repetidos entre áreas. */
export function buildTitleIndex(concepts: ConceptIndexEntry[], areas: Pick<AreaInfo, 'uid' | 'name'>[] = []): TitleIndex {
  const map: TitleIndex = new Map();
  const areaNames = new Map(areas.map((a) => [a.uid, areaKey(a.name)]));
  for (const c of concepts) {
    const key = normalizeText(c.title);
    if (!map.has(key)) map.set(key, c);
    const area = c.area_uid && areaNames.get(c.area_uid);
    if (area) map.set(`${area}/${key}`, c);
  }
  return map;
}

export function resolveWikiTarget(target: string, index: TitleIndex): ConceptIndexEntry | undefined {
  const title = normalizeWikiTarget(target);
  const folders = target.split(/[#|]/)[0].replace(/\\/g, '/').split('/').slice(0, -1);
  const folder = folders[folders.length - 1];
  return (folder && index.get(`${areaKey(folder)}/${title}`)) || index.get(title);
}

/** Convierte [[dest|alias]] en links markdown con esquema ikm:// para el renderer. */
export function wikilinksToMarkdown(text: string): string {
  return (text || '').replace(WIKI_RE, (_all, target: string, alias?: string) => {
    const label = (alias || target).trim();
    const dest = encodeURIComponent(target.trim());
    return `[${label}](ikm://${dest})`;
  });
}

/** Limpia una explicación quoted para mostrarla como texto legible:
 * '[Relacionados] - [[03 - Backend/04 - Lenguaje Backend|Lenguaje Backend]] · *Backend*'
 * -> 'Lenguaje Backend · Backend' (los links se resuelven en el componente).
 */
export function cleanExplanationText(text: string): string {
  let t = (text || '').trim();
  t = t.replace(/^\[Relacionados\]\s*-?\s*/i, '');
  t = t.replace(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g, (_all, target: string, alias?: string) =>
    (alias || target.split('/').pop() || target).replace(/^\d+\s*-\s*/, '').trim());
  t = t.replace(/\*([^*]+)\*/g, '$1');
  return t.replace(/\s+/g, ' ').trim();
}