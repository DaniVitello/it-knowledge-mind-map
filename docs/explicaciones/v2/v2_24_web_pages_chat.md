# v2_24 — Web pages and chat client: the site a human actually uses

> `ikm/web/src/app/App.tsx`, `components/layout/Shell.tsx`,
> `routes/*`, `components/ui/Markdown.tsx`, `components/features/RelationCard.tsx`,
> `components/features/CommandPalette.tsx`, `routes/Chat.tsx`,
> `services/chatBridge.ts`, `services/api.ts`.

---

## 1. What it is for

Everything so far produces data and answers. This layer is the interface: routes, navigation, concept pages, the command palette and the chat client with its "activate the graph" bridge.

The rule that shapes every component: **the site is navigable without the backend, and the chat never pretends to be available when it is not**.

---

## 2. When it runs

Always, as the single-page app:

```
main.tsx ─► QueryClientProvider ─► ReleaseProvider ─► App (Routes) ─► Shell
                                                                     └─ page
```

---

## 3. How it is resolved

### 3.1 Routing (`App.tsx`)

| Route | Page | Loading |
|---|---|---|
| `/` | Home | eager |
| `/concepts` | Concepts | eager |
| `/kb`, `/kb/:area` | KB index / area | eager |
| `/kb/c/:uid/:slug` | Concept ficha | lazy |
| `/graph`, `/graph/view/:uid` | GraphPage | lazy |
| `/journey`, `/journey/r/:uid/:slug` | Journey / record | lazy |
| `/tours/:id` | Tours | lazy |
| `/chat` | Chat | lazy |
| `/privacy` | Privacy | eager |
| `*` | NotFound | eager |

Heavy views (graph, markdown ficha, chat, journey) are lazy-loaded behind a `Suspense` skeleton, protecting the initial JS budget (< 250 KB gz; measured ~120 KB).

### 3.2 Shell (`Shell.tsx`)

- Desktop sidebar: main nav + the 10 areas with counts and color dots.
- Mobile: drawer menu + bottom tab bar.
- Topbar: global search button (Ctrl+K), theme toggle.
- Skip link ("Saltar al contenido") for keyboard users.
- Route transitions with Framer Motion, and scroll-to-top on navigation.
- `ExplorationProvider` wraps everything, so any page can record a view.

### 3.3 Concept page (`routes/Concept.tsx`)

- Loads the ficha (`concepts/<uid>.json`) and relations on demand.
- Canonical URL: if the slug in the URL differs from the release slug, it redirects (`<Navigate replace>`). The uid is identity; the slug is cosmetic.
- Renders the 10 sections in contract order, with a sticky section nav.
- Verification marks are grouped by canonical section and shown as badges next to each section.
- `preguntas_repaso` is collapsed in a `<details>`: it is explicitly outside the answer corpus.
- Sidebar: relations (with quoted explanations), sources, prev/next siblings within the area.

### 3.4 Safe markdown (`Markdown.tsx`)

```tsx
<ReactMarkdown
  remarkPlugins={[remarkGfm]}
  components={{ a: ({href, children}) => { ... } }}
/>
```

- No `rehype-raw`: raw HTML in the vault is never rendered, which removes the XSS vector.
- `[[links]]` are converted to `ikm://` markdown first, then resolved against the title index:
  - resolved → React Router `<Link>`,
  - unresolved → struck-through text with a title, **never a fake link**.
- External links get `target="_blank" rel="noopener noreferrer"`.

### 3.5 Relation card (`RelationCard.tsx`)

Shows a relation from a perspective: the other concept, the type label, a `cross-área` chip, and the cleaned quoted explanation. It is the UI embodiment of the provenance rule: the explanation is cited, not generated.

### 3.6 Command palette (`CommandPalette.tsx`)

Ctrl+K opens a dialog with:

- empty query → recent exploration entries + static actions (graph, KB, journey, chat, privacy),
- typing → search results (max 9), matching areas (max 3), matching actions,
- full keyboard control (↑↓, Enter, Esc), focus restored on close, `role="dialog"`/`listbox`/`option`.

It is the keyboard-first navigation path, and it doubles as the "recently visited" surface.

### 3.7 Chat page (`Chat.tsx`)

State machine:

```
comprobando ──► disponible | degradado | no-disponible
```

- On mount, `probeChatAvailability()` checks `/health`.
- The chip shows the state, with a retry button when unavailable.
- Sending:
  1. `linkEntities(message, concepts, areas)` + `deriveAction(...)` run **in the client**, so the graph activates even if the backend is down.
  2. If unavailable: show an explanatory error, keep the graph action.
  3. Else POST, append turns, show provenance badges per block, a `degradado` chip, and any note.
- The right panel shows the 3D graph with the derived highlights (path, areas, neighborhood).
- Suggestions are example questions that exercise the bridge ("How do Frontend and Backend relate?", "Path between HTTP and DNS").

### 3.8 The chat↔graph bridge (`chatBridge.ts`)

```ts
function phraseInText(normText: string, phrase: string): boolean {
  const p = normalizeText(phrase);
  if (p.length < 2) return false;
  const re = new RegExp(`(^|[^a-z0-9])${escapeRe(p).replace(/\s+/g, '\\s+')}([^a-z0-9]|$)`, 'i');
  return re.test(normText);
}
```

Unlike the backend entity linker, this one uses word boundaries, so "UI" does not match inside "build". Concepts are sorted by title length (the most specific match wins) and deduplicated.

`deriveAction` priority:

1. two areas → highlight both,
2. two concepts → shortest path,
3. one concept → its neighborhood,
4. one area → highlight the area.

`actionToUrl` turns each action into a graph URL, so the chat can hand off to the full graph. The `RELATIONAL` regex is exported but `deriveAction` ignores the text (`_text` is unused): the intent currently comes only from the matched entities.

### 3.9 Honest empty states

`Journey`, `JourneyRecord` and `Tours` render empty states until the corresponding release content exists (Journey records are curated in Entrega 2). They do not invent content.

---

## 4. Why this way and not another

**Why URL as state for views?** Shareable, reloadable, browser history works. The chat page keeps its turns in memory, which is fine for a session.

**Why lazy routes?** The first paint must be fast; the graph and chat bundles are heavy. Splitting keeps the initial payload small.

**Why no raw HTML in markdown?** The vault is trusted today, but the release is public data. Not rendering HTML removes a whole XSS class at zero cost.

**Why struck-through broken wikilinks instead of hiding them?** The reader sees that a link existed but does not resolve in this release: honest, and useful for finding vault errors.

**Why does the bridge run client-side?** So the graph exploration works with the backend off. It is also cheap: matching titles against a message is a few hundred comparisons.

**Why explicit chat states?** Because a chat that silently fails is worse than one that says "not available". The site remains useful either way.

---

## 5. Pseudocode

```text
Chat.submit(message):
    entities = linkEntities(message, concepts, areas)
    action = deriveAction(entities)
    if action: show graph action + open graph panel

    if availability == no-disponible:
        show error "backend not running, graph works below"
        return

    turns += user(message)
    try:
        reply = POST /api/chat {message, history: last 10}
        turns += assistant(reply.text, provenance, degraded, note)
    catch ChatApiError e:
        show e.message
        if e.code == red: availability = no-disponible
    finally: sending = false

linkEntities(text, concepts, areas):
    norm = normalize(text)
    areas = [a for a in areas if phrase(norm, a.name) or phrase(norm, a.uid)]
    concepts = [c for c in concepts if phrase(norm, c.title)]
    concepts.sort(by title length desc); dedupe by uid
    return {concepts, areas}

deriveAction({concepts, areas}):
    if areas >= 2: return areas(highlight)
    if concepts >= 2: return path(concepts[0], concepts[1])
    if concepts == 1: return neighborhood(concepts[0])
    if areas == 1: return area(areas[0])
    return null
```

---

## 6. Annotated real code

The canonical redirect that keeps identity and presentation separate:

```tsx
// ikm/web/src/routes/Concept.tsx
if (slug !== ficha.slug) {
  return <Navigate to={`/kb/c/${ficha.uid}/${ficha.slug}`} replace />;
}
```

The broken link that is not a link:

```tsx
// ikm/web/src/components/ui/Markdown.tsx
return (
  <span className="text-faint line-through decoration-dotted" title="Link no resuelto en este release">
    {children}
  </span>
);
```

The word-boundary match that the backend lacks:

```ts
// ikm/web/src/services/chatBridge.ts
const re = new RegExp(`(^|[^a-z0-9])${escapeRe(p).replace(/\s+/g, '\\s+')}([^a-z0-9]|$)`, 'i');
```

---

## 7. Edge cases and failure modes

- **Backend down**: chat chip says so; graph actions still work; the rest of the site is unaffected.
- **Health says available but chat fails**: the send catch handles it and can flip the state to unavailable.
- **No provenance in the reply**: labeled `general` with an explicit note (never silently trusted).
- **Duplicate concept titles**: the title index resolves to the first.
- **Wikilink with alias/heading**: normalized to the base target.
- **Journey/Tours with no content**: honest empty state.
- **Reload on /chat**: turns are lost (no persistence).
- **Very long chat history**: only the last 10 turns are sent.
- **No login UI**: auth endpoints exist, but the client does not offer a login flow yet; a 401 shows "requires login".
- **`RELATIONAL` regex unused**: intent detection is entity-only today.

---

## 8. How to verify it yourself

```powershell
cd ikm/web
npm test
npm run dev
```

Manual checklist:

1. With the backend off: `/`, `/kb`, a concept, `/graph` all work; `/chat` shows `no-disponible`.
2. In `/chat`, type "relación entre Frontend y Backend": the graph panel highlights both areas even without a backend.
3. Ctrl+K, type "http": results appear; Enter opens the concept.
4. Open a concept URL with a wrong slug: it redirects to the canonical one.
5. Toggle theme: no flash on reload (the inline script in index.html applies it before paint).

---

## 9. What this means for the product

**What it protects:** usability and honesty. The site is useful alone; the chat states what it can and cannot do; links never lie.

**What to watch when changing it:**
- Keep raw HTML unrendered.
- Keep the chat's unavailable state explicit.
- Keep the bridge client-side so exploration survives a dead backend.
- Align the relation type labels with the backend enum.

**Known limits:**
- No chat persistence or login UI.
- The bridge ignores intent words (the regex is unused).
- Journey/Tours are placeholders until the content exists.
