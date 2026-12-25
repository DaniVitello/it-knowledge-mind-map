/** Typed wrapper of Obsidian's force worker (`public/sim.js`, extracted from the
 * Obsidian 1.15.1 asar with REA).
 *
 * Protocol (Obsidian side):
 * - Input: `{ nodes: { [id]: [x, y] }, links: [[source, target]],
 *   forces?: { centerStrength, linkStrength, linkDistance, repelStrength },
 *   forceNode?: { id, x, y }, alpha?, alphaTarget?, run? }`.
 * - Output per tick: `{ id: string[], buffer, v }`, where `buffer` is a
 *   `Float32Array` of x,y pairs in the order of `id`. With SharedArrayBuffer the
 *   last `uint32` is a version counter and old ticks must be discarded.
 *
 * The worker carries Obsidian's WASM simulation kernel and a d3-force JS
 * fallback. It is 2D: Graph3D (three.js) cannot use it.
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

/** Position tick: ids in buffer order and Float32 x,y pairs. */
export interface GraphWorkerTick {
  ids: string[];
  buffer: ArrayBufferLike;
}

/**
 * Message exactly as `sim.js` sends it: the ids field is called `id` (singular).
 * Careful: this is where the bug that froze the graph on the seeds came from — the
 * handler read `msg.ids` (undefined) and `decodeTick` blew up on every tick.
 */
export type GraphWorkerMessage =
  | { ignore: true; shared?: SharedArrayBuffer }
  | { ignore?: false; id: string[]; buffer: ArrayBufferLike; v?: number };

/**
 * Decodes the worker's RAW tick (`{ id, buffer }` from sim.js) into a Map.
 * If the message has no valid `id`/`buffer`, it returns the Map untouched (without
 * throwing): a malformed tick must not break the message loop.
 */
export function decodeRawTick(
  msg: { id?: unknown; buffer?: unknown; v?: unknown },
  into: Map<string, GraphWorkerPosition> = new Map(),
): Map<string, GraphWorkerPosition> {
  const buf = msg.buffer;
  const isBuf = buf instanceof ArrayBuffer
    || (typeof SharedArrayBuffer !== 'undefined' && buf instanceof SharedArrayBuffer);
  if (!Array.isArray(msg.id) || !isBuf) return into;
  return decodeTick({ ids: msg.id as string[], buffer: buf as ArrayBufferLike }, into);
}

/** Decodes a tick into an id -> position Map, reusing the previous Map. */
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

/** Client of Obsidian's worker: data, forces, drag pin and positions. */
export class GraphWorkerSim {
  private readonly worker: Worker;
  private readonly listeners = new Set<(positions: Map<string, GraphWorkerPosition>) => void>();
  private positions = new Map<string, GraphWorkerPosition>();

  constructor(url = '/sim.js') {
    this.worker = new Worker(url, { name: 'Graph Worker' });
    this.worker.onmessage = (event: MessageEvent<GraphWorkerMessage>) => {
      const msg = event.data;
      if (!msg || msg.ignore) return;
      // ArrayBuffer is transferred on every tick; SharedArrayBuffer is reused and
      // carries a version counter at the end.
      if (msg.buffer instanceof ArrayBuffer) {
        this.apply(msg);
        return;
      }
      const version = new Uint32Array(msg.buffer, msg.buffer.byteLength - 4, 1);
      if (msg.v === version[0]) return;
      msg.v = version[0];
      this.apply(msg);
    };
  }

  private apply(msg: { id: string[]; buffer: ArrayBufferLike }) {
    this.positions = decodeRawTick(msg, this.positions);
    for (const listener of this.listeners) listener(this.positions);
  }

  /** Subscribes to every simulated tick. Returns the unsubscribe function. */
  onPositions(listener: (positions: Map<string, GraphWorkerPosition>) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** Loads (or updates) nodes with their initial position and the edges. */
  setData(nodes: GraphWorkerNodeSeed[], links: Array<[string, string]>): void {
    const payload: Record<string, [number, number]> = {};
    for (const n of nodes) payload[n.id] = [n.x, n.y];
    this.worker.postMessage({ nodes: payload, links });
  }

  setForces(forces: GraphWorkerForces): void {
    this.worker.postMessage({ forces, alpha: 0.3, run: true });
  }

  /** Pins a node while it is being dragged (like Obsidian). */
  pinNode(id: string, x: number, y: number): void {
    this.worker.postMessage({ alpha: 0.3, alphaTarget: 0.3, run: true, forceNode: { id, x, y } });
  }

  /** Releases the pinned node and lets the simulation cool down. */
  releaseNode(id: string): void {
    this.worker.postMessage({ alphaTarget: 0, forceNode: { id, x: null, y: null } });
  }

  /**
   * Reheats the simulation and lets it cool down (alphaTarget 0, like Obsidian's
   * `setData`). CAREFUL: alphaTarget 0.3 is only for dragging (pinNode); leaving it
   * set means `alpha` never drops below the minimum and the worker ticks forever at
   * high energy.
   */
  reheat(alpha = 0.3): void {
    this.worker.postMessage({ alpha, alphaTarget: 0, run: true });
  }

  destroy(): void {
    this.listeners.clear();
    this.worker.terminate();
  }
}
