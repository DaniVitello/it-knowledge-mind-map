# v2_23b — Web graph 2D: from main-thread d3-force to Obsidian's `sim.js` worker

> `ikm/web/public/sim.js`, `ikm/web/src/lib/graphWorker.ts`,
> `ikm/web/src/lib/graphWorker.test.ts`, `ikm/web/src/components/GraphCanvas.tsx`.
> Companion of [v2_23](v2_23_web_graph.md) (graph overview).

---

## 1. What changed

| File | Before | After |
| --- | --- | --- |
| `public/sim.js` | — | Obsidian 1.15.1's force worker, byte-for-byte (17,868 bytes) |
| `src/lib/graphWorker.ts` | — | Typed wrapper around the worker protocol |
| `src/lib/graphWorker.test.ts` | — | 3 tests for buffer decoding |
| `src/components/GraphCanvas.tsx` | Obsidian mode simulated with `d3-force-3d` on the main thread | Obsidian mode simulated by the `sim.js` worker; the canvas only draws |

Only the **Obsidian mode** (`obsidian` prop, URL `?mode=obsidian`) changed its
physics. The area-clustered map and `Graph3D` are untouched.

The short version: before, every frame the browser did two jobs on the same
thread — run the force simulation and paint the canvas. Now the simulation runs
in a Web Worker (Obsidian's own engine, with its WASM kernel) and the main
thread only consumes positions and draws.

---

## 2. Theory

### 2.1 Force-directed layout

A force-directed layout treats the graph as a physical system:

- every **node** is a particle with position `p`, velocity `v` and mass;
- every **edge** is a spring that pulls its endpoints to a target distance;
- every pair of nodes repels each other, so disconnected parts do not overlap;
- a **centering** force keeps the whole system near the origin;
- **collision** prevents circles from overlapping.

Each tick applies the forces to velocities (Euler integration), damps the
velocity and adds it to the position:

```
for each tick:
    for each force: force.apply(nodes, links, alpha)
    for each node:
        v *= velocityDecay      # friction
        p += v                  # integrate
```

The equilibrium of springs (attraction) and repulsion is what produces the
characteristic Obsidian look: dense hubs, leaves pushed to the periphery.

### 2.2 The four forces in this graph

| Force | Model | Parameter |
| --- | --- | --- |
| Link | Spring toward `linkDistance` | `linkStrength`, `linkDistance` |
| Many-body | Repulsion between all pairs (Coulomb-like) | `repelStrength` |
| Collide | Short-range circle separation | fixed radius, strength |
| Center | Gravity toward `(0, 0)` | `centerStrength` |

In `sim.js` the link strength is not constant: by default it is
`1 / min(degree(source), degree(target))`. A hub with 265 edges therefore gets
very weak individual springs, while a leaf with one edge gets a strong one.
This is what keeps a high-degree root from collapsing the layout into a point.

### 2.3 Alpha: the "temperature"

`alpha` is a global multiplier applied to every force. It starts at 1 and decays
each tick toward `alphaTarget` (0 by default):

```
alpha += (alphaTarget - alpha) * alphaDecay
```

While `alpha` is high the layout explores; as it approaches 0 it freezes.
Dragging a node sets `alphaTarget = 0.3`, which keeps the system warm while the
user moves things, and releases it back to 0 afterwards.

The two engines use different constants:

| | d3-force (old) | `sim.js` (new) |
| --- | --- | --- |
| `alphaDecay` | 0.028 (configured) | `1 - 0.001^(1/300) ≈ 0.0228` (fixed) |
| `velocityDecay` | 0.4 (configured) | 0.6 (fixed) |
| ticks to alphaMin | ~205 (`alphaMin 0.003`) | ~300 (`alphaMin 0.001`) |

Lower damping (`0.4` vs `0.6`) means more oscillation and a livelier motion;
`sim.js` is stiffer and settles more calmly.

### 2.4 Barnes-Hut approximation

Naive repulsion is `O(n²)` per tick. Both engines use a **quadtree** and the
Barnes-Hut criterion `theta` (0.9): far-away clusters are approximated by their
center of mass, near neighbors are visited individually. That makes a tick
`O(n log n)`. The old d3 path also did this in JS; the difference is where it
runs and how it is implemented (see 2.6).

### 2.5 Main thread vs Web Worker

A browser tab has one **main thread** that runs JavaScript, style, layout,
paint and input handling. A frame has ~16.7 ms at 60 Hz. If the simulation tick
takes 8 ms, drawing and React have the remaining 8.6 ms; if it spikes, frames
drop and the UI (hover, drag, scroll) stutters.

A **Web Worker** is a second thread with its own JS environment. It cannot
touch the DOM, but it can run CPU-only work in parallel with the main thread.
Data crosses via `postMessage`, either by **structured clone** (a copy) or by
**transfer/shared memory** (no copy).

### 2.6 WASM kernel

`sim.js` embeds a small WebAssembly module as a base64 string. `simulate(...)`
does the force math over flat typed arrays, which is cache-friendly and avoids
JS object overhead. If WASM cannot be instantiated, the worker logs
`Using fallback d3 simulator` and runs the pure JS d3-force port instead. Either
way the protocol and the output are the same.

### 2.7 Sending positions: transferable vs shared buffer

The worker produces `N` node positions per tick. Two ways to deliver them:

- **Transferable `ArrayBuffer`** (default): the worker allocates a buffer,
  writes `x, y` as `Float32`, and transfers ownership. Zero-copy, but a new
  allocation every tick.
- **`SharedArrayBuffer`** (when the page is cross-origin isolated): one memory
  region is shared by both threads. The worker writes in place and bumps a
  `uint32` version counter in the last 4 bytes; the reader skips the frame if
  the version did not change.

```
offset:  0        4        8            8N-8     8N
         [x0][y0][x1][y1] ... [xN-1][yN-1][version]   <- version only with SAB
         \_____________ Float32 pairs __________/
```

The version counter is a freshness heuristic, not a lock: it prevents
re-playing an already consumed frame, and a torn read is at worst one node with
mixed coordinates for one frame, which is invisible.

---

## 3. Old implementation (d3-force in the main thread)

### 3.1 Actual code (Obsidian branch, before)

```ts
if (obsidian) {
  // Mind-map jerárquico: fuerza pura, raíz fija al centro. El grado alto de
  // la raíz la lleva al centro; las áreas quedan alrededor y las hojas en la
  // periferia (como Obsidian). Sin cabezas fijadas por área.
  const simNodes: SimNode2[] = nodes.map((n, i) => {
    const a = i * GOLDEN;
    const rr = n.uid === ROOT_UID ? 0 : 30 + 14 * Math.sqrt((i % 60) + 1);
    return { uid: n.uid, area_uid: n.area_uid, grado: n.grado, isRoot: n.uid === ROOT_UID, x: Math.cos(a) * rr, y: Math.sin(a) * rr, vx: 0, vy: 0 };
  });
  const byUid = new Map(simNodes.map((sn) => [sn.uid, sn]));
  for (const sn of simNodes) if (sn.isRoot) { sn.fx = 0; sn.fy = 0; }
  const links = edges.map((e) => ({ source: e.source, target: e.target }));
  const sim = forceSimulation(simNodes as any, 2)
    .force('link', forceLink(links as any).id((d: any) => d.uid).distance(55).strength(0.2))
    .force('charge', forceManyBody().strength(-55))
    .force('collide', forceCollide().radius((d: any) => obsR(d.grado) + 2).strength(0.85).iterations(2))
    .force('x', forceX(0).strength(0.03))
    .force('y', forceY(0).strength(0.03))
    .alpha(1).alphaDecay(0.028).velocityDecay(0.4).alphaMin(0.003)
    .stop();
  const pre = isReduced ? 300 : 14;
  for (let i = 0; i < pre; i++) sim.tick();
  return { sim, simNodes, byUid, heads: computeHeads(nodes) };
}
```

The animation loop ticked it inside `requestAnimationFrame`:

```ts
if (!reduced.current && simData.sim.alpha() > simData.sim.alphaMin()) {
  simData.sim.tick();
  dirty.current = true;
}
```

Dragging wrote the fixed position directly on the node:

```ts
dragNode.current = n;
n.fx = n.x; n.fy = n.y;
simData.sim.alphaTarget(0.3);
simData.sim.alpha(Math.max(simData.sim.alpha(), 0.3));
// pointermove: dragNode.current.fx = w.x; dragNode.current.fy = w.y;
// pointerup:   dn.fx = null; dn.fy = null; simData.sim.alphaTarget(0);
```

### 3.2 Pseudocode

```
on data change:
    nodes = seed positions on a golden-angle spiral
    root.fx = root.fy = 0                 # pinned
    sim = d3.simulation(nodes, links)
        .link(distance=55, strength=0.2)
        .charge(-55).collide(radius=size).center(0,0, strength=0.03)
        .alpha(1).alphaDecay(0.028).velocityDecay(0.4)
    repeat 14 times: sim.tick()           # synchronous pre-tick

every frame:
    if alpha > alphaMin: sim.tick()       # main thread
    draw(canvas)                         # main thread

on drag:
    node.fx = node.x; node.fy = node.y
    alphaTarget = 0.3; alpha = max(alpha, 0.3)
```

### 3.3 Consequences

- The tick and the draw share one thread and one frame budget.
- The engine is generic d3: constant link strength, node-size-aware collision.
- Positions are plain object fields, read synchronously by the renderer and by
  hit testing.
- The root is permanently pinned at `(0, 0)`.
- `prefers-reduced-motion` pre-ticks 300 times and never animates.

---

## 4. New implementation (Obsidian's worker)

### 4.1 Provenance

`sim.js` is the exact file shipped inside Obsidian 1.15.1's ASAR
(`sha256 42bf7f34...`), extracted with REA. It is minified and must be treated
as a vendored binary asset: do not edit it by hand. Its behavior is documented
here and in the wrapper.

### 4.2 The wrapper (`lib/graphWorker.ts`)

```ts
export function decodeTick(
  tick: GraphWorkerTick,
  into: Map<string, GraphWorkerPosition> = new Map(),
): Map<string, GraphWorkerPosition> {
  const coords = new Float32Array(tick.buffer);
  for (let i = 0; i < tick.ids.length; i++) {
    into.set(tick.ids[i], { x: coords[i * 2], y: coords[i * 2 + 1] });
  }
  return into;
}

export class GraphWorkerSim {
  private readonly worker: Worker;
  private readonly listeners = new Set<(positions: Map<string, GraphWorkerPosition>) => void>();
  private positions = new Map<string, GraphWorkerPosition>();

  constructor(url = '/sim.js') {
    this.worker = new Worker(url, { name: 'Graph Worker' });
    this.worker.onmessage = (event: MessageEvent<GraphWorkerMessage>) => {
      const msg = event.data;
      if (!msg || msg.ignore) return;
      if (msg.buffer instanceof ArrayBuffer) { this.apply(msg.id, msg.buffer); return; }
      const version = new Uint32Array(msg.buffer, msg.buffer.byteLength - 4, 1);
      if (msg.v === version[0]) return;
      msg.v = version[0];
      this.apply(msg.id, msg.buffer);
    };
  }

  onPositions(listener) { /* subscribe */ }
  setData(nodes, links) { this.worker.postMessage({ nodes: payload, links }); }
  setForces(forces) { this.worker.postMessage({ forces, alpha: 0.3, run: true }); }
  pinNode(id, x, y) { this.worker.postMessage({ alpha: 0.3, alphaTarget: 0.3, run: true, forceNode: { id, x, y } }); }
  releaseNode(id) { this.worker.postMessage({ alphaTarget: 0, forceNode: { id, x: null, y: null } }); }
  reheat(alpha = 0.3) { this.worker.postMessage({ alpha, alphaTarget: 0, run: true }); } // 0.3 solo al arrastrar (pinNode)
  destroy() { this.listeners.clear(); this.worker.terminate(); }
}
```

### 4.3 Wiring in `GraphCanvas.tsx`

The Obsidian branch no longer builds a d3 simulation:

```ts
if (obsidian) {
  // Mind-map jerárquico con la física real de Obsidian (worker sim.js):
  // el worker corre su kernel WASM de simulación y devuelve posiciones.
  // Seeds at Obsidian scale (linkDistance 250, collision 60): root at 0, area
  // heads on a ring, each concept beside its area head (golden-angle jitter).
  // The old tiny modulo spiral (radius <= ~140) exploded on tick 1. See §6.13.
  const simNodes: SimNode2[] = nodes.map((n) => { /* … */ });
  const byUid = new Map(simNodes.map((sn) => [sn.uid, sn]));
  return { sim: null, simNodes, byUid, heads: computeHeads(nodes), worker: true };
}
```

A dedicated effect owns the worker's lifetime:

```ts
useEffect(() => {
  if (!simData.worker) return;
  const ws = new GraphWorkerSim();
  workerSim.current = ws;
  ws.setData(
    simData.simNodes.map((n) => ({ id: n.uid, x: n.x, y: n.y })),
    edges.map((e) => [e.source, e.target] as [string, string]),
  );
  // Sin setForces: el worker arranca con los defaults de Obsidian
  // (centro 0.1, link 1/250, repulsión 1000, colisión 60), que son los que
  // producen el layout real de Obsidian. Pisarlos con valores de d3 rompía
  // el equilibrio (la colisión fija de 60 dominaba y colapsaba todo).
  ws.reheat(1);
  let ticks = 0;
  const off = ws.onPositions((positions) => {
    for (const n of simData.simNodes) {
      const p = positions.get(n.uid);
      if (p) { n.x = p.x; n.y = p.y; }
    }
    dirty.current = true;
    // El layout se expande al asentarse: re-encuadrar una vez (~1 s).
    if (++ticks === 60) fitView(true);
  });
  return () => { off(); ws.destroy(); workerSim.current = null; };
}, [simData, edges, fitView]);
```

The animation loop now only ticks d3 when the worker is not in charge:

```ts
const d3sim = simData.sim;
if (!simData.worker && !reduced.current && d3sim && d3sim.alpha() > d3sim.alphaMin()) {
  d3sim.tick();
  dirty.current = true;
}
```

Dragging talks to the worker instead of writing `fx/fy`:

```ts
if (simData.worker) {
  workerSim.current?.pinNode(n.uid, n.x, n.y);
} else {
  n.fx = n.x; n.fy = n.y;
  const sim = simData.sim;
  if (sim) {
    sim.alphaTarget(0.3);
    sim.alpha(Math.max(sim.alpha(), 0.3));
  }
}
```

`pointermove` calls `workerSim.current?.pinNode(uid, w.x, w.y)` (or writes
`fx/fy` in d3 mode) and `pointerup` calls `releaseNode(uid)` (or restores the
anchor and `alphaTarget(0)`).

### 4.4 Worker protocol

**To the worker**

| Field | Shape | Meaning |
| --- | --- | --- |
| `nodes` | `{ [id]: [x, y] \| false }` | Upsert; missing ids are removed |
| `links` | `[[source, target], ...]` | Replaces the links |
| `forces` | `{ centerStrength, linkStrength, linkDistance, repelStrength }` | Live tuning |
| `forceNode` | `{ id, x, y }` | Pin one node (`null` unpins) |
| `alpha`, `alphaTarget`, `run` | number/bool | Heat and start |

**From the worker**

```ts
// startup probe
{ ignore: true, shared?: SharedArrayBuffer }
// every tick
{ id: string[], buffer: ArrayBuffer | SharedArrayBuffer, v: number }
```

### 4.5 Pseudocode

```
on mount / data change:
    worker = new Worker('/sim.js')
    worker.post({ nodes: seeds, links })
    worker.post({ forces, alpha: 1, run: true })

on worker message:
    if probe: ignore
    if ArrayBuffer:                 decode and store
    else if version changed:        decode and store
    for each node: simNode.x/y = decoded
    dirty = true
    if tick == 60: fitView(animated)

every frame:
    if worker mode: nothing to tick   # positions already updated
    draw(canvas)                      # main thread

on drag:
    worker.post({ forceNode: { id, x, y }, alphaTarget: 0.3, run: true })
on release:
    worker.post({ forceNode: { id, x: null, y: null }, alphaTarget: 0 })
```

---

## 5. Side-by-side

| Aspect | Old (d3-force) | New (`sim.js`) |
| --- | --- | --- |
| Thread | Main | Worker |
| Engine | d3-force-3d (JS) | Obsidian kernel (WASM, JS fallback) |
| Tick source | `requestAnimationFrame` | Worker `setTimeout(1000/60)` |
| Position delivery | Object fields, synchronous | Message buffer (transfer or shared) |
| Link strength | Constant `0.2` | `1 / min(deg(source), deg(target))` (worker default) |
| Collision radius | `obsR(grado) + 2` (node sized) | Fixed 60 |
| Alpha decay | `0.028` | `0.0228` (fixed) |
| Velocity decay | `0.4` | `0.6` (fixed) |
| Root | Pinned `fx=fy=0` | Not pinned; center force |
| Pre-tick | 14 synchronous ticks | None (worker starts from seeds) |
| Drag | Write `fx/fy` | `forceNode` message |
| Node radius on screen | `r · k` | `r · √k` (Obsidian's `nodeScale`)
| `prefers-reduced-motion` | 300 ticks, static | Not specially handled (see §8) |
| Modes covered | Obsidian + area map | Obsidian only |
| 3D | `Graph3D` (three.js) | Not applicable (2D worker) |

---

## 6. Why each change, and how it modifies behavior

### 6.1 Physics moves off the main thread

**Why.** The tick is pure computation over the full mind-map (~266 nodes: 255
concepts plus root and 10 areas, and their edges). On the main thread it
competes with React, canvas drawing, input and style work for the same 16.7 ms
frame.

**How it modifies behavior.** The main thread no longer spends time simulating;
hover, drag and scrolling stay responsive while the layout settles. Drawing now
happens only when a worker frame arrives (`dirty` flag), so the canvas refresh
rate follows the worker rate instead of `requestAnimationFrame`.

### 6.2 The engine is Obsidian's own

**Why.** The goal is literally Obsidian's graph behavior, not an approximation.

**How it modifies behavior.** The force constants, integration order, quadtree
theta, and the WASM kernel are Obsidian's. Results will not be bit-identical to
the old d3 run (different damping and decay), but they are the same computation
Obsidian performs. If WASM is unavailable, the worker silently falls back to its
d3 port; the visual result stays close.

### 6.3 Link strength is degree-weighted

**Why.** In Obsidian a hub should not collapse its neighborhood.

**How it modifies behavior.** Old: every edge pulled with `0.2`. New: an edge
between nodes of degree `d1`, `d2` pulls with `1 / min(d1, d2)` (the worker's
default). The root's ~275 hierarchical edges are individually hundreds of times
weaker than a leaf edge, so the root becomes a soft center instead of a black
hole. Clusters breathe more evenly.

### 6.4 Collision radius is fixed

**Why.** It is hard-coded in the shipped worker (radius 60, strength 0.5).

**How it modifies behavior.** Small leaves now keep a 60-unit separation, so
the settled graph is more spread out than the old size-aware collision. That is
Obsidian's own spacing; it is also the main visual difference you will notice.
Changing it would require patching the minified worker, which is not
recommended.

### 6.5 Alpha and damping differ

**Why.** Not configurable: `sim.js` fixes `alphaDecay ≈ 0.0228` and
`velocityDecay = 0.6`.

**How it modifies behavior.** The layout takes ~300 ticks to cool instead of
~200, and the stiffer damping makes it settle with less oscillation. Dragging
still reheats through `alphaTarget = 0.3`.

### 6.6 Dragging goes through the worker

**Why.** The worker owns the authoritative positions; writing `fx/fy` on the
React-side objects would be overwritten by the next buffer.

**How it modifies behavior.** `pointerdown` pins the node in the worker,
`pointermove` streams its position, `pointerup` releases it. The visual result
is the same as before; the ownership moved. Because only one node can be pinned
at a time in the worker protocol, multi-touch pinch releases the dragged node
explicitly.

### 6.7 The root is no longer pinned

**Why.** The worker's pin is a single-node drag mechanism, not a permanent
anchor; pinning the root would conflict with dragging other nodes. Obsidian
itself does not pin the root.

**How it modifies behavior.** The root stays central because of its huge degree
plus the centering force, not because it is fixed. It can now drift slightly
while the graph settles.

### 6.8 Positions arrive asynchronously

**Why.** The buffer is produced in another thread.

**How it modifies behavior.** `SimNode2.x/y` are updated from the decoded
buffer. Hit testing, labels and the camera read the same fields as before, so
all downstream code is unchanged; the only difference is a frame of latency
between simulation and draw.

### 6.9 One re-fit after settling

**Why.** The old code pre-ticked synchronously and then fit the camera
immediately. The worker's layout keeps expanding for the first second, so an
immediate fit would leave the graph half out of view.

**How it modifies behavior.** At tick 60 (~1 s) the camera animates to the
current bounds. Trade-off: if the user pans during that first second, the fit
overrides it.

### 6.10 The area mode keeps d3

**Why.** The worker's centering force is global (`forceX(0)` / `forceY(0)`);
there is no way to express "this head belongs at its area centroid". The area
map depends on per-head anchors and per-node anchor gravity.

**How it modifies behavior.** Nothing changes for the area map: same forces,
same synchronous d3 tick. `simData.sim` is `null` in Obsidian mode and a d3
simulation otherwise, so every consumer guards accordingly.

### 6.11 Force values must respect the engine's collision radius

**Why.** The first integration reused the old d3 numbers
(`center 0.03, link 0.2/55, repel 55`) through `setForces`. In `sim.js` the
collision radius is fixed at 60, so the collision diameter is 120 while the
link distance was 55: every spring asked nodes to be closer than collision
allows. Collision won, the center force squeezed the rest, and the result was
a shell of overlapping blobs (the "donut"). The worker's own defaults
(`center 0.1, link 1/250, repel 1000`) are the values Obsidian tunes for its
renderer.

**How it modifies behavior.** The integration no longer overrides the forces:
the layout is exactly what Obsidian would produce for the same graph. Tuning is
still possible through `GraphWorkerSim.setForces`, but link distance should
stay above the collision diameter.

### 6.12 Node radius scales with √zoom

**Why.** Obsidian renders nodes in world units with
`nodeScale = 1 / √scale`, so their on-screen size is `size · √scale`. Our canvas
drew radius `· scale` (linear): when the worker layout was compact and
`fitView` zoomed in, nodes ballooned.

**How it modifies behavior.** `screenRadius()` now returns
`obsR(grado) · √k` for Obsidian mode (and keeps the linear scaling for the area
map). Zooming still enlarges nodes, but at the same rate as Obsidian, and hit
testing uses the same radius as drawing.

### 6.13 Correction (2026-12-09): the worker tick field is `id`, not `ids`

**Why it stayed broken.** `sim.js` posts each tick as `{ id, buffer, v }`
(singular `id`). The wrapper read `msg.ids`, got `undefined`, and
`decodeTick` threw `Cannot read properties of undefined (reading 'length')`
on every tick. Positions were never applied, so the canvas drew the seed
positions forever and `fitView` framed the tiny seed cloud: giant root,
spiral arms of overlapping blobs (the golden-angle phyllotaxis seeds with
`i % 60` radius are literally visible in the bad screenshot). The physics,
the synthetic hierarchy and the fit timing were all fine — verified by
running the real `sim.js` in a Node worker with the same graph: bounds
~2200×2150 and zero overlaps already at tick 60.

**Fix.** Read `msg.id` (via the new `decodeRawTick`, which also ignores
malformed ticks instead of throwing), plus three faithfulness fixes found
while measuring: `reheat` now sends `alphaTarget: 0` (0.3 is drag-only;
fixed, the worker could never cool below alphaMin), node size is Obsidian's
exact `getSize()` (`max(8, min(√(grado+1)·3, 30))`, was capped at 60), and
seeds are area-clustered at simulation scale (§4.3). Regression tests feed
`decodeRawTick` the exact raw shape `{ id, buffer, v }` and the old wrong
shape. The vault's real graph was checked read-only: master → all concepts
and area → concepts are real links there too, so `buildObsidianGraph`'s
hierarchy is faithful and was kept.

---

## 7. What did not change

- The renderer: canvas drawing, palette from CSS tokens, labels, hover focus,
  hit testing, camera pan/zoom/pinch, keyboard navigation.
- All graph data helpers (`graph.ts`, `obsidianGraph.ts`, `forceLayout.ts`).
- `Graph3D` (three.js) and the area-clustered 2D layout.
- Public props of `GraphCanvas`.

---

## 8. Limitations and risks

1. **`prefers-reduced-motion` is not honored in worker mode.** The old path
   pre-ticked 300 times and rendered statically; the worker always animates
   (~5 s to cool). A follow-up should suppress intermediate draws when reduced
   motion is requested.
2. **2D only.** `sim.js` has no `z` axis; `Graph3D` cannot use it.
3. **Fixed collision radius** (60) and non-configurable damping/decay.
4. **`SharedArrayBuffer` requires cross-origin isolation** (`COOP`/`COEP`).
   Without it the worker transfers an `ArrayBuffer` per tick, which works but
   allocates more.
5. **Proprietary code.** `sim.js` is Obsidian's. Keep it as a local reference /
   integration for a private project and check Obsidian's license before
   redistributing it. The open-source alternative is `d3-force` (ISC) +
   your own worker wrapper.
6. **Minified, no source maps.** The file cannot be meaningfully patched or
   reviewed line by line.

---

## 9. Verification

- `npx tsc --noEmit` → clean.
- `npm test` → 14 files, 76 tests passing, including the `graphWorker.test.ts`
  tests (Float32 decoding, Map reuse, `SharedArrayBuffer`, raw `{ id, buffer, v }`
  tick shape and malformed-tick tolerance).
- `npm run build` → succeeds; `dist/sim.js` is emitted from `public/`.

---

## 10. References

- `ikm/web/public/sim.js` — worker (Obsidian 1.15.1, ASAR `sha256 42bf7f34...`).
- `ikm/web/src/lib/graphWorker.ts` — wrapper and protocol types.
- `ikm/web/src/components/GraphCanvas.tsx` — integration.
- [v2_23](v2_23_web_graph.md) — graph overview.
- d3-force documentation (spring/charge/collide/center forces, alpha model):
  <https://d3js.org/d3-force>
