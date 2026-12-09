/** Envoltorio tipado del worker de fuerzas de Obsidian (`public/sim.js`,
 * extraído del asar de Obsidian 1.15.1 con REA).
 *
 * Protocolo (lado Obsidian):
 * - Entrada: `{ nodes: { [id]: [x, y] }, links: [[source, target]],
 *   forces?: { centerStrength, linkStrength, linkDistance, repelStrength },
 *   forceNode?: { id, x, y }, alpha?, alphaTarget?, run? }`.
 * - Salida por tick: `{ id: string[], buffer, v }`, donde `buffer` es un
 *   `Float32Array` de pares x,y en el orden de `id`. Con SharedArrayBuffer el
 *   último `uint32` es un contador de versión y hay que descartar ticks viejos.
 *
 * El worker trae el kernel WASM de simulación de Obsidian y un fallback
 * d3-force en JS. Es 2D: Graph3D (three.js) no puede usarlo.
 */

export interface GraphWorkerForces {
  centerStrength?: number;
  linkStrength?: number;
  linkDistance?: number;
  repelStrength?: number;
}

export interface GraphWorkerNodeSeed {
  id: string;
  x: number;
  y: number;
}

export interface GraphWorkerPosition {
  x: number;
  y: number;
}

/** Tick de posiciones: ids en el orden del buffer y pares Float32 x,y. */
export interface GraphWorkerTick {
  ids: string[];
  buffer: ArrayBufferLike;
}

export type GraphWorkerMessage =
  | { ignore: true; shared?: SharedArrayBuffer }
  | { ignore?: false; ids: string[]; buffer: ArrayBufferLike; v?: number };

/** Decodifica un tick a un Map id -> posición, reusando el Map previo. */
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

/** Cliente del worker de Obsidian: datos, fuerzas, pin de arrastre y posiciones. */
export class GraphWorkerSim {
  private readonly worker: Worker;
  private readonly listeners = new Set<(positions: Map<string, GraphWorkerPosition>) => void>();
  private positions = new Map<string, GraphWorkerPosition>();

  constructor(url = '/sim.js') {
    this.worker = new Worker(url, { name: 'Graph Worker' });
    this.worker.onmessage = (event: MessageEvent<GraphWorkerMessage>) => {
      const msg = event.data;
      if (!msg || msg.ignore) return;
      // ArrayBuffer se transfiere en cada tick; SharedArrayBuffer se reusa y
      // trae un contador de versión al final.
      if (msg.buffer instanceof ArrayBuffer) {
        this.apply(msg.ids, msg.buffer);
        return;
      }
      const version = new Uint32Array(msg.buffer, msg.buffer.byteLength - 4, 1);
      if (msg.v === version[0]) return;
      msg.v = version[0];
      this.apply(msg.ids, msg.buffer);
    };
  }

  private apply(ids: string[], buffer: ArrayBufferLike) {
    this.positions = decodeTick({ ids, buffer }, this.positions);
    for (const listener of this.listeners) listener(this.positions);
  }

  /** Suscripción a cada tick simulado. Devuelve el unsubscribe. */
  onPositions(listener: (positions: Map<string, GraphWorkerPosition>) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** Carga (o actualiza) nodos con su posición inicial y las aristas. */
  setData(nodes: GraphWorkerNodeSeed[], links: Array<[string, string]>): void {
    const payload: Record<string, [number, number]> = {};
    for (const n of nodes) payload[n.id] = [n.x, n.y];
    this.worker.postMessage({ nodes: payload, links });
  }

  setForces(forces: GraphWorkerForces): void {
    this.worker.postMessage({ forces, alpha: 0.3, run: true });
  }

  /** Fija un nodo mientras se arrastra (como Obsidian). */
  pinNode(id: string, x: number, y: number): void {
    this.worker.postMessage({ alpha: 0.3, alphaTarget: 0.3, run: true, forceNode: { id, x, y } });
  }

  /** Suelta el nodo fijado y deja enfriar la simulación. */
  releaseNode(id: string): void {
    this.worker.postMessage({ alphaTarget: 0, forceNode: { id, x: null, y: null } });
  }

  /** Recalienta la simulación (p. ej. al cambiar fuerzas). */
  reheat(alpha = 0.3): void {
    this.worker.postMessage({ alpha, alphaTarget: 0.3, run: true });
  }

  destroy(): void {
    this.listeners.clear();
    this.worker.terminate();
  }
}
