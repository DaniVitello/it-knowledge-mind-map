# HANDOFF — Grafo 2D modo Obsidian: la física del worker no da el resultado esperado

> Prompt para una sesión nueva: "Leé `ikm/HANDOFF_graph_obsidian_mode.md` en
> `C:/Users/DGVit/Proyectos/IT Career` y solucioná el grafo 2D en modo Obsidian.
> Sitio vivo: https://it-knowledge-map-v2.vercel.app. No imprimas claves."

## 1. Qué se pidió

Que la vista **2D del grafo en modo Obsidian** (`/graph?view=2d&mode=obsidian`)
se vea como el **Graph View real de Obsidian** sobre el vault `IT-Mind-Map`.
Se decidió reutilizar el código real de Obsidian: su worker de simulación
`sim.js` (extraído del ASAR 1.15.1 con REA), en lugar de la simulación
`d3-force-3d` que corría en el hilo principal.

Referencia visual (capturas que envió el usuario):

- **Izquierda**: Obsidian real sobre el vault. Nube amplia, puntos chicos, hub
  central grande, clusters orgánicos.
- **Derecha**: el proyecto antes de la última corrección. Anillo ("donut") de
  blobs superpuestos, nodos enormes, solo labels de áreas visibles.

## 2. Estado actual (2026-12-09)

- Repo: `C:/Users/DGVit/Proyectos/IT Career`, rama `v2/c1-c6-fixes`.
- Commits de este trabajo: `d05633d` (integración del worker) y `b4f2e91`
  (corrección de fuerzas + escalado de nodos).
- Deployado en producción: https://it-knowledge-map-v2.vercel.app
  (deployment `d08egwspb`, estado READY, incluye `b4f2e91`).
- **El usuario reporta que sigue sin funcionar.** El agente que escribe esto
  NO vio todavía la captura posterior a `b4f2e91`: el síntoma exacto hay que
  confirmarlo reproduciendo. Lo que sí dijo el usuario: **"antes de la
  corrección, el resultado era mejor"** (la versión d3 se veía mejor que la
  del worker).

## 3. Archivos involucrados

| Archivo | Rol |
| --- | --- |
| `ikm/web/src/components/GraphCanvas.tsx` | Grafo 2D en canvas. `screenRadius` L73, rama `simData` modo Obsidian L136, efecto del worker L253, dibujo de nodos L426, labels L473, `hitNode` L575, arrastre L625/L674/L713 |
| `ikm/web/src/lib/graphWorker.ts` | Wrapper tipado del worker: protocolo, `decodeTick`, `pinNode`/`releaseNode`/`setForces`/`reheat` |
| `ikm/web/public/sim.js` | Worker de Obsidian 1.15.1 (17.868 bytes, minificado). **No editar a mano** |
| `ikm/web/src/lib/obsidianGraph.ts` | `buildObsidianGraph`: agrega raíz + áreas + conceptos y aristas sintéticas de jerarquía |
| `ikm/web/src/lib/forceLayout.ts` | `computeHeads`, `areaCentroids`, `nodeRadius`, `initialPositions` |
| `ikm/web/src/routes/GraphPage.tsx` | Toggle `?mode=obsidian`, `?view=2d`, colores, filtros |
| `ikm/web/public/release/*.json` | Datos del release (`graph.json`, `release.json`, `areas.json`); se copian con `npm run sync:release` |
| `docs/explicaciones/v2/v2_23b_web_graph_obsidian_worker.md` | Teoría completa del cambio, comparación viejo/nuevo y protocolo |
| `C:\Users\DGVit\Proyectos\obsidian-graph-extract\` | Material extraído de Obsidian: `sim.js`, renderer/data engine/opciones (beautificados), `README.md` con el protocolo |

## 4. Versión vieja (baseline que se veía mejor)

`GraphCanvas.tsx` antes de `d05633d`: `d3-force-3d` en 2 dimensiones, en el
hilo principal.

```ts
if (obsidian) {
  const simNodes: SimNode2[] = nodes.map((n, i) => { /* espiral ángulo áureo */ });
  const byUid = new Map(simNodes.map((sn) => [sn.uid, sn]));
  for (const sn of simNodes) if (sn.isRoot) { sn.fx = 0; sn.fy = 0; }   // raíz fija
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
// loop rAF: if (alpha > alphaMin) { sim.tick(); dirty = true; }
// drag: node.fx = x; node.fy = y; sim.alphaTarget(0.3); sim.alpha(max(alpha, 0.3));
```

## 5. Versión nueva (worker)

```ts
// GraphCanvas.tsx (rama del memo)
if (obsidian) {
  const simNodes: SimNode2[] = nodes.map((n, i) => { /* mismas semillas */ });
  const byUid = new Map(simNodes.map((sn) => [sn.uid, sn]));
  return { sim: null, simNodes, byUid, heads: computeHeads(nodes), worker: true };
}

// efecto (L253): crea el worker, carga datos y se suscribe a posiciones
const ws = new GraphWorkerSim();
ws.setData(simNodes.map((n) => ({ id: n.uid, x: n.x, y: n.y })), edges.map((e) => [e.source, e.target]));
// OJO: ya NO se llama setForces; se usan los defaults de Obsidian.
ws.reheat(1);
const off = ws.onPositions((positions) => {
  for (const n of simData.simNodes) { const p = positions.get(n.uid); if (p) { n.x = p.x; n.y = p.y; } }
  dirty.current = true;
  if (++ticks === 60) fitView(true);   // re-encuadre único ~1 s
});
// cleanup: off(); ws.destroy();
```

```ts
// screenRadius (L73): en modo Obsidian el radio en pantalla crece con sqrt(k)
// porque el renderer de Obsidian usa nodeScale = 1/sqrt(scale).
const base = obsidian ? obsR(grado) : nodeR(grado, isHead);
return Math.max(obsidian ? base * Math.sqrt(k) : base * k, 1.6);
```

`obsR(grado) = min(3 + sqrt(grado) * 2.8, 60)` y el renderer real de Obsidian
usa `getSize() = max(8, min(sqrt(weight + 1) * 3, 30))`.

## 6. Protocolo del worker (`sim.js`)

Mensajes **al** worker:

| Campo | Forma | Significado |
| --- | --- | --- |
| `nodes` | `{ [id]: [x, y] \| false }` | Upsert; los ids ausentes se eliminan |
| `links` | `[[source, target], ...]` | Reemplaza las aristas |
| `forces` | `{ centerStrength, linkStrength, linkDistance, repelStrength }` | Ajuste en vivo |
| `forceNode` | `{ id, x, y }` | Fija un nodo (`null` lo suelta); **solo uno a la vez** |
| `alpha`, `alphaTarget`, `run` | number/bool | Calor y arranque |

Mensajes **desde** el worker:

```ts
{ ignore: true, shared?: SharedArrayBuffer }              // probe inicial
{ id: string[], buffer: ArrayBuffer | SharedArrayBuffer, v: number }  // por tick
```

`buffer` son pares `Float32` x,y en el orden de `id`; con SAB el último
`uint32` es un contador de versión.

Constantes internas del worker: colisión **radio fijo 60** (strength 0.5),
`alphaDecay = 1 - 0.001^(1/300) ≈ 0.0228`, `velocityDecay = 0.6`,
link strength por defecto `1 / min(grado(source), grado(target))`,
link distance 250, repulsión many-body 1000, centro 0.1 (forceX/Y a 0).

## 7. Datos del modo Obsidian

```ts
// obsidianGraph.ts
nodes.push({ uid: 'root', ... });
for (const a of areas) nodes.push({ uid: `area:${a.uid}`, ... });
for (const n of graph.nodes) nodes.push({ ...n });

for (const a of areas) edges.push(hEdge(`h-root-${a.uid}`, 'root', `area:${a.uid}`));
for (const n of graph.nodes) {
  edges.push(hEdge(`h-root-${n.uid}`, 'root', n.uid));           // raíz -> TODOS
  if (n.area_uid) edges.push(hEdge(`h-area-${n.uid}`, `area:${n.area_uid}`, n.uid));
}
for (const e of graph.edges) edges.push(e);                        // relaciones reales
```

Es un grafo **radial por construcción**: la raíz queda con grado ~275 y cada
hoja con uno o dos enlaces a hubs. Eso condiciona la física: con
`strength = 1/min(grado)`, el enlace hoja-raíz tiene fuerza 1 (máxima).

## 8. Hipótesis a investigar (en orden)

1. **El problema son los datos sintéticos, no solo la física.** root→255
   conceptos + área→conceptos arma un grafo radial; con la colisión fija de 60
   del worker, las hojas se acomodan en una cáscara alrededor del centro
   (el "donut"). Verificar cuántos enlaces directos tiene realmente el índice
   maestro del vault (leer `IT-Mind-Map/` **solo lectura**) y comparar con lo
   que sintetiza `buildObsidianGraph`. Opciones: derivar el grafo del vault
   real, o jerarquía mínima (root→áreas, área→sus conceptos) sin root→todos.
2. **Tamaño de nodo y labels**: `obsR` (cap 60) no coincide con Obsidian
   (cap 30); los labels de conceptos casi no aparecen.
3. **Fit de cámara prematuro**: el re-fit único al tick 60 puede quedar corto o
   largo; el layout sigue ~300 ticks.
4. **Semillas iniciales** (espiral chica) y `MIN_K`/`MAX_K` de la cámara.
5. **Si nada converge**: volver al baseline d3 (que se veía mejor) y mejorarlo
   ahí, dejando documentado que el worker no reprodujo la calidad visual.

## 9. Restricciones

- `IT-Mind-Map/` es **solo lectura**; no tocar `.venv/`, `node_modules/`, `.git/`.
- No tocar `Graph3D` ni el modo por áreas: siguen con d3 (el worker no expresa
  anclajes por área; su fuerza de centro es global).
- No editar `public/sim.js` a mano (minificado, propietario).
- El working tree tiene cambios sin commitear de **otras** tareas: no
  revertirlos ni incluirlos en el commit.
- No commitear ni pushear sin confirmación. Rama por lote + commit local.
- Verificar con `npx tsc --noEmit`, `npm test` (hoy 74/74) y `npm run build`.

## 10. Comandos

```powershell
cd "C:\Users\DGVit\Proyectos\IT Career\ikm\web"
npm run dev          # http://localhost:5173/graph?view=2d&mode=obsidian
npx tsc --noEmit
npm test
npm run build
```

Deploy (el script `ikm/_deploy_vercel.ps1` falla en `vercel link` porque
PowerShell trata el stderr de Vercel como error con `ErrorActionPreference Stop`).
Workaround usado: copiar `ikm/web/.vercel/project.json` a una carpeta temporal
con el frontend y correr `vercel --prod --yes` desde ahí.

## 11. Criterio de aceptación

- A ojo, el grafo 2D en modo Obsidian se parece al Graph View real: hub central,
  clusters por área, nodos pequeños, labels legibles, sin anillo de blobs.
- Sin regresiones: `tsc` limpio, 74/74 tests, build OK; el mapa por áreas y el
  3D se ven igual que antes.
- Comparación con captura del Obsidian real incluida en el commit/handoff.
