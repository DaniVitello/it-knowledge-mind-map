# v2_22 — Web data layer: the site reads the release, not the backend

> `ikm/web/src/lib/release.tsx`, `types.ts`, `search.ts`, `wikilinks.ts`,
> `format.ts`, `theme.ts`, `state/exploration.ts`,
> `hooks/useExploration.tsx`, `services/api.ts`.

---

## 1. What it is for

The navigable site must work with the backend off. Everything the site displays is read from the static release as JSON files, cached by the browser. The one thing that needs the backend is the chat, and its client is written to say honestly when the backend is not there.

This layer is the "data plumbing": fetch a release file, type it, index it, search it, render links, remember exploration history locally.

Analogy: a library that receives a printed catalog once. It can index, search and cross-reference the catalog entirely locally; only asking a librarian (the chat) requires a live person.

---

## 2. When it runs

At app start, and lazily per route:

```
main.tsx
  └─ QueryClientProvider
      └─ ReleaseProvider: loads manifest, release, areas, graph   (startup)
          └─ Shell / routes
              ├─ Concept page: loads concepts/<uid>.json + relations (on demand)
              ├─ Graph page: uses graph already loaded
              ├─ Command palette: loads client-index.json (on open)
              └─ Chat: probes /health, posts /api/chat (when used)
```

---

## 3. How it is resolved

### 3.1 Release client (`release.tsx`)

```ts
const BASE = `${import.meta.env.BASE_URL}release/`;

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(BASE + path, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new ReleaseError(path, res.status);
  return (await res.json()) as T;
}
```

One fetch primitive, one typed error. Each artifact has a query key (`['release','graph']`, `['release','concept',uid]`...) so TanStack Query can cache and deduplicate.

`ReleaseProvider` loads the four startup files (`manifest`, `release.json`, `areas.json`, `graph.json`), waits for all of them, and exposes them indexed:

```ts
const byUid = new Map(bootstrap.concepts.map((c) => [c.uid, c]));
const byArea = new Map<string, ...>();
for (const c of bootstrap.concepts) { ... }
for (const list of byArea.values()) {
  list.sort((a, b) => (a.numero ?? 0) - (b.numero ?? 0) || a.title.localeCompare(b.title));
}
```

- `byUid`: concept lookup by identity.
- `byArea`: concepts grouped and sorted by vault number, then title (the same order a human sees in Obsidian).
- `areaByUid`: area metadata.

If a startup file fails, the provider renders an actionable error: "check that `npm run sync:release` copied the release to `public/release/`". That is a real developer-friendly detail: the most common failure is a missing sync, not a network error.

Note: the file comment says "release immutable → staleTime Infinity, no refetch", but the queries do not set `staleTime`. With TanStack defaults they may refetch on focus. Harmless (static files, HTTP cache) but the comment describes an intent, not the code.

### 3.2 Types (`types.ts`)

The base contracts come from `@contracts/index` (the generated TS types from L0):

```ts
import type { Concept, Relation } from '@contracts/index';

export interface Ficha extends Concept {
  numero?: number | null;
  tags?: string[];
  sections_missing?: string[];
  related_uids?: string[];
  sources_detail?: { url: string; title?: string | null }[];
}
```

Release-specific shapes (Manifest, AreaInfo, GraphData, ClientIndex) extend the contracts. This is where the "one definition, three artifacts" promise pays off: the frontend checks its data against the same types the backend produces.

### 3.3 Search (`search.ts`)

A small client-side inverted-ish index with BM25-like scoring by hand:

```ts
export function normalizeText(s: string): string {
  return (s || '').toLowerCase().normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')     // strip accents
    .replace(/\s+/g, ' ').trim();
}
export function tokenize(q: string): string[] {
  return normalizeText(q).split(/[^a-z0-9]+/).filter((t) => t.length > 1);
}
```

The index is built from `release.json` (titles) plus `client-index.json` (chunk text, 200-char snippets), grouped by section:

```ts
const body = ch.text.replace(HEADER_RE, '');   // drop "Concepto: ... | Seccion: ..."
map.set(ch.section, (map.get(ch.section) ?? '') + ' ' + normalizeText(body));
```

Scoring per term:

| Match | Points |
|---|---|
| title equals the term | 40 |
| title starts with the term | 22 |
| title contains the term | 14 |
| term appears in body | 4 |
| term appears in a section | +1 each |
| multi-term query fully in title | +12 |

A document is kept only if **every** term matched somewhere (soft AND) and the score is positive. Results sort by score, then title, and are limited (20 by default).

### 3.4 Wikilinks (`wikilinks.ts`)

The vault stores Obsidian links; the site needs real routes.

```ts
export function normalizeWikiTarget(target: string): string {
  let t = target.split('#')[0].split('|')[0].trim();
  t = t.replace(/\\/g, '/');
  if (t.includes('/')) t = t.split('/').pop() ?? t;
  t = t.replace(/\.md$/i, '');
  t = t.replace(/^\d+\s*-\s*/, '');
  return normalizeText(t);
}
```

`05 - Networking & Internet/02 - IP` becomes `ip`, matching the concept title index. `buildTitleIndex` maps normalized titles to concept entries (first wins on duplicates).

`wikilinksToMarkdown` converts `[[dest|alias]]` into `[label](ikm://encoded)`; the Markdown renderer later resolves `ikm://` against the release. Unresolved links are rendered struck-through, never as fake links.

`cleanExplanationText` turns a raw quoted explanation into readable prose: strips the `[Relacionados]` prefix, unwraps links to their alias/last path segment, removes emphasis markers.

### 3.5 Formatting (`format.ts`)

The presentation constants: the 10 section labels and hints, area colors from CSS variables (`rgb(var(--area-backend))`), mark labels, and `canonicalSectionKey` which normalizes a human heading ("Estado actual") to a contract key (`estado_actual`).

`relationTypeLabel` is worth attention: it knows `untyped`, `prerequisite`, `builds_on`, `alternative_to`, `part_of`, `uses`, `contrasts_with`, `evolves_to`. The backend enum defines `depends_on`, `uses`, `implements`, `communicates_with`, `complements`, `prerequisite`, `specializes`, `applied_in`, `untyped`. The two lists do not match: some labels are never produced, and some types fall back to their raw name. Not a bug in rendering (the fallback works), but a contract drift to fix.

### 3.6 Theme (`theme.ts`)

The theme is a `dark` class on `<html>`, persisted in localStorage, and applied **before paint** by a small inline script in `index.html` (otherwise the page flashes the wrong theme). The hook only toggles and persists.

### 3.7 Exploration state (`state/exploration.ts` + hook)

The design keeps exploration history in the browser, with no account:

```ts
export interface ExplorationState { version: 1; history: ExplorationEntry[]; }
```

- `appendView`: adds an entry, deduplicating an identical consecutive view, capped at 50 (oldest dropped).
- `pruneUnknown`: drops entries whose uid/area no longer exists in the release (a new release can remove concepts). It returns how many were removed so the UI can say so.
- `load/save/clear`: IndexedDB, object store `exploration`. Every failure is caught: without IndexedDB the app keeps working in memory.

The hook wraps it: load on mount, prune, persist if pruned, expose `recent` (last 8, reversed) and `record`/`clear`.

### 3.8 API client (`services/api.ts`)

The only backend-aware part:

- `probeChatAvailability`: GET `/health` with a 2.5 s timeout; maps to `disponible`, `degradado` (health says `llm_disponible: false`) or `no-disponible`.
- `sendChat`: POST `/api/chat` with a 60 s timeout, `credentials: 'include'`, last 10 turns as history.
- HTTP errors map to typed `ChatApiError`s (`requiere-login` for 401/403, `limite` for 429, `http` otherwise).
- The response parser accepts the real orchestrator shape (`blocks` with `basis` + `sources`) and older shapes (`reply`, `text`, `provenance`).
- If no provenance labels are present, it does not pretend: it returns a `general` label plus a note that the backend is still in development.

---

## 4. Why this way and not another

**Why read the release from static files instead of the API?** Because the site must survive the backend being down. A static release is CDN-friendly, cacheable and free to serve.

**Why TanStack Query?** Caching, deduplication, loading/error states per artifact, and lazy queries (`enabled`) with almost no custom code.

**Why client-side search instead of a server endpoint?** Latency and availability: the index is small, the search is instant, and it works offline-ish (no round trip per keystroke).

**Why IndexedDB instead of localStorage for history?** Structured, larger, asynchronous, and the right place for versioned state. localStorage would work but is synchronous and string-only.

**Why prune history against the release?** Releases change; a saved uid may no longer exist. Pruning at load prevents dead routes from the history.

**Why does the chat client accept several response shapes?** The backend evolved (stub → orchestrator). A tolerant parser keeps the UI working across both and lets it label what it cannot verify.

---

## 5. Pseudocode

```text
search(index, query):
    terms = tokenize(query)
    if no terms: return []
    for doc in index.docs:
        if area filter and doc.area != filter: continue
        score = 0; matched_all = true
        for term in terms:
            s = 0
            if title == term: s += 40
            else if title starts term: s += 22
            else if title contains term: s += 14
            if body contains term:
                s += 4
                for section containing term: s += 1 (remember first)
            if s == 0: matched_all = false
            score += s
        if not matched_all or score == 0: continue
        if len(terms) > 1 and title contains whole query: score += 12
        results.push({doc, score, snippet from best section})
    sort by score desc, title
    return first limit

exploration.record(view, label):
    if last entry has identical view: return same state
    entry = {id, view, label, at: now}
    history = append(entry).keepLast(50)
    persist to IndexedDB (ignore failure)

exploration.load():
    try read IndexedDB
    if version != 1 or not a history: return empty
    pruned = history.filter(uids and areas still exist)
    persist if changed
    return pruned
```

---

## 6. Annotated real code

The error that tells you what to do, not just that something failed:

```tsx
// ikm/web/src/lib/release.tsx
<p className="text-sm text-muted mb-4">
  {error instanceof Error ? error.message : 'Error desconocido'}. Verificá que
  <code className="mx-1">npm run sync:release</code> haya copiado el release a
  <code className="mx-1">public/release/</code>.
</p>
```

The dedupe of consecutive identical views:

```ts
// ikm/web/src/state/exploration.ts
const last = state.history[state.history.length - 1];
if (last && JSON.stringify(last.view) === JSON.stringify(view)) {
  return state;
}
```

The honest fallback of the chat client:

```ts
// ikm/web/src/services/api.ts
if (provenance.length === 0) {
  return {
    text,
    provenance: [{ kind: 'general' }],
    degraded: true,
    note: 'Respuesta sin etiquetas de procedencia: el backend de chat aún está en desarrollo.',
  };
}
```

---

## 7. Edge cases and failure modes

- **Missing release folder**: startup error with instructions; nothing renders.
- **`staleTime` not configured**: despite the comment, queries may refetch on focus. Cheap but noisy.
- **Duplicate concept titles**: `buildTitleIndex` keeps the first; a wikilink to a duplicated title resolves to one of them (same ambiguity as C3).
- **Accent-only difference**: normalized away, so "Lógica" and "logica" match.
- **IndexedDB unavailable** (private mode, storage denied): history works in memory for the session.
- **Two tabs**: each has its own in-memory state; last write wins in IndexedDB.
- **localStorage unavailable**: theme falls back to in-memory.
- **Release changes while open**: queries are keyed by release path, not release id; a redeploy requires a reload. The `manifest.release_id` is available to detect it if needed.
- **Truncated client index**: search snippets only show the first 200 chars of a chunk.
- **`relationTypeLabel` drift**: unknown types are displayed raw.

---

## 8. How to verify it yourself

```powershell
cd ikm/web
npm test          # search, wikilinks, exploration, format tests
npm run dev       # with the backend OFF: everything except chat must work
```

To test the "backend off" promise: stop the API, open the site, navigate KB and graph. Only the chat chip should say `no-disponible`.

---

## 9. What this means for the product

**What it protects:** availability and privacy. The site needs no server and remembers nothing outside the browser.

**What to watch when changing it:**
- Keep the release read path static; the backend must remain optional.
- Regenerate the TS contracts when the backend models change (the drift in relation labels is a warning).
- Keep normalization shared between search, wikilinks and chat bridge so "HTTP" matches everywhere the same way.

**Known limits:**
- Search is title/body substring-based, not semantic.
- Exploration history is per browser, not synced.
- The chat client is tolerant of several backend shapes by design, which can hide drift.
