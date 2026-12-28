/** Published release, read from the site itself and kept in memory by the function. */
import { BM25, type ReleaseData } from './retrieval.js';
import { parseRag, type RagIndex } from './semantic.js';

export interface SiteData extends ReleaseData { rag: RagIndex | null }

let cache: Promise<SiteData> | null = null;

async function loadRelease(host: string): Promise<SiteData> {
  const base = process.env.SITE_URL || `https://${host || process.env.VERCEL_URL}`;
  const readJson = async (file: string) => {
    const res = await fetch(`${base}/${file}`, { headers: { Accept: 'application/json' } });
    if (!res.ok) throw new Error(`${file}: HTTP ${res.status}`);
    return res.json();
  };
  const [manifest, chunksRaw, bootstrap, relRaw, areas, rag] = await Promise.all([
    ...['manifest.json', 'chunks.json', 'release.json', 'relations.json', 'areas.json'].map((f) => readJson(`release/${f}`)),
    // Optional: without vectors the search by words still works.
    readJson('rag/concepts.json').then(parseRag).catch((e) => { console.error('rag_unavailable', e?.message ?? e); return null; }),
  ]);
  const chunks = Array.isArray(chunksRaw) ? chunksRaw : chunksRaw.chunks ?? [];
  const relations = (Array.isArray(relRaw) ? relRaw : relRaw.relations ?? []).map((r: any) => ({
    source_uid: r.source_uid, target_uid: r.target_uid, type: r.type,
    // A raw link line ("[Relacionados] - [[...]]") explains nothing.
    text: /\[\[/.test(r.explanation?.text ?? '') ? '' : r.explanation?.text ?? '',
  }));
  const adj = new Map<string, Set<string>>();
  const connect = (a: string, b: string) => { if (!adj.has(a)) adj.set(a, new Set()); adj.get(a)!.add(b); };
  for (const r of relations) { connect(r.source_uid, r.target_uid); connect(r.target_uid, r.source_uid); }
  return {
    releaseId: manifest.release_id, chunks, relations, adj, index: new BM25(chunks), rag,
    areas: areas.map((a: any) => ({ uid: a.uid, name: a.name })),
    concepts: bootstrap.concepts.map((c: any) => ({
      uid: c.uid, title: c.title, slug: c.slug, area_uid: c.area_uid ?? null, aliases: c.aliases ?? [],
    })),
  };
}

export function getRelease(host: string): Promise<SiteData> {
  // The promise is cached; if it fails, the next request tries again.
  cache ??= loadRelease(host).catch((e) => { cache = null; throw e; });
  return cache;
}
