# v2_23 — Web graph: 2D, 3D and Obsidian mode

> `ikm/web/src/lib/graph.ts`, `forceLayout.ts`, `obsidianGraph.ts`,
> `obsidianColors.ts`, `components/GraphCanvas.tsx`,
> `components/features/Graph3D.tsx`, `routes/GraphPage.tsx`.

---

## 1. What it is for

The graph is the centerpiece of the site: the vault as a navigable network instead of a list. It must support three complementary views:

- **Map 2D** (`GraphCanvas`): a live force layout, Obsidian-like, draggable, keyboard accessible.
- **Map 3D** (`Graph3D`): the same data in space, with bloom, for exploration.
- **Obsidian mode**: a hierarchical mind-map (root → areas → concepts) that reproduces the vault's own structure.

Plus the pure operations behind them: adjacency, neighbors, shortest path, neighborhood subgraphs.

---

## 2. When it runs

`/graph`, `/graph/view/:uid`, and the live panel in `/chat`. The URL is the state:

```
/graph?view=2d&area=backend&from=c_A&to=c_B
/graph/view/<uid>
/graph?mode=obsidian
```

Every toggle (`2D/3D`, area filter, path endpoints, Obsidian mode) writes to the query string, so a view is shareable and reloadable.

---

## 3. How it is resolved

### 3.1 Pure graph operations (`graph.ts`)

- `buildAdjacency`: directed edges become an undirected neighbor list, each neighbor keeping `edgeUid`, `type`, `crossArea`, `hasExplanation` and its `direction` (`out`/`in`). Sorted by uid for determinism.
- `neighborsOf`: lookup.
- `shortestPath`: BFS over the undirected adjacency, returning the uid chain.
- `subgraphAround`: BFS depth N around a uid (used by the context view).
- `edgesAlongPath`: which edges belong to a path (both orientations).

No React, no global state: fully testable.

### 3.2 Force layout helpers (`forceLayout.ts`)

- `computeHeads`: for each area, its most connected concept (`grado` desc, title asc as tie-break); plus the global head.
- `areaCentroids`: area centers on a Fibonacci sphere (equal spacing).
- `nodeRadius(grado, isHead)`: `5 + sqrt(grado) * 1.6`, heads `* 2.1 + 10`.
- `initialPositions`: heads at their centroid, members scattered by a deterministic golden-angle spiral (no `Math.random`).

Determinism matters: the same release always starts the simulation from the same state, so screenshots and debugging are reproducible.

### 3.3 2D canvas (`GraphCanvas.tsx`, 739 lines)

The core decisions:

- **Live simulation**: `d3-force-3d` in 2 dimensions with `forceLink`, `forceManyBody`, `forceCollide`, `forceX/Y` anchored to area heads. The d3 internal timer is stopped (`.stop()`) and ticked inside `requestAnimationFrame`, so rendering and simulation share one loop.
- **Head anchoring**: each area head is pinned (`fx/fy`) at its area centroid; members are pulled toward their head with weaker gravity (`0.25` vs `0.5`) and weak links (`0.06`). Result: visible clusters with a recognizable center.
- **Obsidian mode**: no pinned heads; pure forces with the root pinned at `(0,0)`; the high-degree root naturally sits in the center.
- **Camera**: pan/zoom stored in a ref (`{tx, ty, k}`), with eased tweens for fit/focus; wheel zoom centered on the cursor; pinch on touch.
- **Dragging nodes**: pin the node (`fx/fy`), reheat the simulation (`alphaTarget(0.3)`), release on pointer up (heads return to their anchor).
- **Hit testing**: against the **live** simulated positions, with a radius adapted to zoom.
- **Labels**: structural ones (area heads) always; the rest on hover/selection/path. Font and background adapt to theme.
- **Reduced motion**: the simulation is pre-ticked 300 times and rendered statically; no continuous animation.
- **Palette from CSS**: canvas cannot read CSS variables directly, so colors are resolved with `getComputedStyle` and refreshed when the `dark` class changes (MutationObserver).
- **First synchronous paint**: a `useLayoutEffect` measures, fits and draws immediately, because background tabs throttle rAF and the graph must not be blank on mount.

### 3.4 3D (`Graph3D.tsx`)

- Three.js scene with `InstancedMesh` for 255 spheres (one draw call for all nodes) and a `LineSegments` buffer for edges.
- Bloom post-processing (`UnrealBloomPass`) over an MSAA + HalfFloat render target; `antialias:false` because the composer already resolves MSAA (avoiding double AA).
- CSS2D labels: DOM elements positioned in 3D, only shown for hover/selection/neighbors/heads.
- The simulation is the same `d3-force-3d` in 3 dimensions, with area centroids on a Fibonacci sphere and heads pinned.
- Raycasting for node and edge picking; `OrbitControls` with damping and idle auto-rotation (paused after 3.5 s of no pointer or when something is selected/hovered).
- Theme colors resolved from CSS variables, refreshed on theme change.
- Full disposal on unmount (geometries, materials, composer, renderer, labels) to avoid GPU leaks when toggling 2D/3D.

### 3.5 Obsidian mode (`obsidianGraph.ts`, `obsidianColors.ts`)

`buildObsidianGraph` augments the concept graph with the vault hierarchy:

```
root ("Mercado IT")
 ├─ area nodes (10)
 └─ concepts (255)
area ──► its concepts
concepts keep their real relations
```

Degrees are then recomputed over all edges, so the root ends up with ~265 connections, each area ~26, leaves few: exactly the visual hierarchy of an Obsidian graph.

Colors are a single uniform color by default, editable globally and per area, persisted in localStorage (`ikm-obsidian-colors-v2`).

### 3.6 The page (`GraphPage.tsx`)

- Full graph, context view (`/graph/view/:uid` = 1-hop neighborhood), or Obsidian graph.
- Path mode: pick two concepts, BFS shortest path, highlight nodes and edges, frame them.
- Area filter and multi-area highlight from the URL.
- Selected node panel: concept card, its relations (quoted), neighbors.
- Selected edge panel: the relation card.
- Accessible concept list below the canvas: keyboard navigation without the canvas.

---

## 4. Why this way and not another

**Why precompute positions (C8) and then run forces in the browser?** The precomputed layout gives a stable, instant first frame; the live simulation makes the graph feel explorable and lets dragging reorganize it.

**Why pin area heads?** Without anchors, areas smear into one blob. With heads pinned at centroids and weak member gravity, each area keeps an identity while still being connected to the others.

**Why instanced 3D?** 255 individual meshes would mean 255 draw calls per frame. Instancing keeps the 3D view at 60 fps and ~131 KB gz lazy chunk.

**Why URL state?** Shareability, back/forward, and reloading a view exactly. No global store needed.

**Why a canvas instead of SVG for 2D?** Hundreds of nodes and edges with continuous simulation: canvas wins on redraw cost. The accessible list provides the keyboard/SVG-equivalent path.

**Why Obsidian mode?** It mirrors how the user already thinks about the vault, and it validates the graph against a known reference image.

---

## 5. Pseudocode

```text
GraphPage:
    parse URL: focus, area, from, to, view(2d/3d), mode(obsidian), areas
    graph = obsidian ? buildObsidianGraph(graph, areas)
            : contextual ? subgraphAround(uid, 1)
            : full graph
    adjacency = buildAdjacency(visible graph)
    path = from && to ? BFS(adjacency, from, to) : null
    render:
        toolbar (filters, path mode, 2D/3D, Obsidian, fit)
        if 3d: Graph3D(nodes, edges, highlights, selected, ...)
        else:  GraphCanvas(same props)
        side panel if selection/path
        accessible concept list

GraphCanvas:
    build sim nodes:
        heads at area centroid, pinned
        members near head + golden spiral
    sim = d3.forceSimulation(2D) with link/charge/collide/gravity
    sim.stop()
    pre-tick 14 (or 300 if reduced motion)

    loop(rAF):
        if not reduced and alpha > min: sim.tick(); dirty = true
        animate camera tween if any
        if dirty: draw()

    draw:
        clear; apply camera transform
        edges (alpha by highlight/area/path/focus)
        nodes (radius by degree; ring for heads; color by area)
        labels (structural or revealed)
```

---

## 6. Annotated real code

Pinning heads at their area centroid:

```tsx
// ikm/web/src/components/GraphCanvas.tsx
if (sn.isHead) { sn.anchor = seeds.get(sn.area_uid ?? '') ?? { x: 0, y: 0 }; sn.headRef = null; sn.fx = sn.anchor.x; sn.fy = sn.anchor.y; }
else { const hu = heads.heads.get(sn.area_uid ?? ''); sn.headRef = hu ? byUid.get(hu) ?? null : null; }
```

The zero-jitter deterministic seed:

```ts
const a = i * 2.399963; // golden angle
```

The 3D single-draw-call design:

```tsx
// ikm/web/src/components/features/Graph3D.tsx
const nodesMesh = new THREE.InstancedMesh(sphere, nodeMat, props.nodes.length);
nodesMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
```

The accessibility escape hatch, stated in the aria-label:

```tsx
aria-label="... Usá las flechas para moverte, más y menos para zoom, 0 para encuadrar. La lista de conceptos debajo ofrece navegación por teclado completa."
```

---

## 7. Edge cases and failure modes

- **Empty graph**: `Graph3D` returns early if there are no nodes; the 2D canvas handles an empty simulation.
- **Area with no concepts**: no centroid; members fall back to `(0,0)`.
- **`prefers-reduced-motion`**: simulation resolved statically; camera tweens disabled.
- **Large neighborhood**: the subgraph grows with depth; depth is 1 by design.
- **Dragging a head**: it returns to its anchor on release.
- **Theme change**: palette refresh via MutationObserver; 3D re-resolves colors.
- **Unmount**: both views clean up listeners, observers and GPU resources.
- **Debug hook**: `GraphCanvas` writes to `#ikm-dbg` if that element exists. Harmless, but it is production code reading a debug element.
- **Path between disconnected concepts**: `shortestPath` returns null; the panel says there is no path.
- **Duplicate relation pairs**: after the C4 collapse, edges are unique; if not, adjacency would contain duplicates.

---

## 8. How to verify it yourself

```powershell
cd ikm/web
npm test                      # graph, forceLayout, obsidianGraph tests
npm run dev                   # open /graph, /graph?view=2d, /graph?mode=obsidian
```

Try: filter by area, path mode between two concepts, drag a node, toggle 2D/3D, toggle Obsidian mode, change a color, reload (URL restores the view).

---

## 9. What this means for the product

**What it protects:** the value of the map. A list of 255 concepts is a dictionary; a graph with neighborhoods, paths and explanations is a map.

**What to watch when changing it:**
- Keep positions deterministic at start; the force simulation is the only nondeterministic-looking part, and it is seeded.
- Keep both views behind the same props interface so toggling does not change semantics.
- Measure performance before adding per-node meshes or per-frame allocations.

**Known limits:**
- The live force layout means node positions differ slightly between visits.
- The 3D labels are DOM elements: hundreds visible at once would be slow, hence the reveal policy.
- Obsidian mode is an approximation of the vault hierarchy, not a re-parse of it.
