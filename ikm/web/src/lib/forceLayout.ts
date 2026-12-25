/** Force layout (client-side, d3-force-3d) with hierarchy by area.
 * Testable pure functions: head of each area (highest degree), centroids on a
 * Fibonacci sphere / circle, and node radius by degree + head highlight.
 * The simulation lives in Graph3D / GraphCanvas.
 */
import type { GraphNode } from './types';

export interface Vec3 { x: number; y: number; z: number }

export interface HeadInfo {
  /** area_uid -> uid of its head (the area's most connected concept). */
  heads: Map<string, string>;
  /** uids of all the area heads. */
  headSet: Set<string>;
  /** uid of the most connected node of the whole map (head of heads). */
  globalHead: string | null;
  globalHeadArea: string | null;
}

/** Head of each area = highest degree (ties broken alphabetically by title, deterministic). */
export function computeHeads(nodes: GraphNode[]): HeadInfo {
  const byArea = new Map<string, GraphNode[]>();
  for (const n of nodes) {
    const a = n.area_uid ?? '';
    if (!byArea.has(a)) byArea.set(a, []);
    byArea.get(a)!.push(n);
  }
  const heads = new Map<string, string>();
  const headSet = new Set<string>();
  for (const [area, ns] of byArea) {
    const sorted = [...ns].sort((a, b) => (b.grado - a.grado) || a.title.localeCompare(b.title));
    if (sorted[0]) {
      heads.set(area, sorted[0].uid);
      headSet.add(sorted[0].uid);
    }
  }
  const sortedAll = [...nodes].sort((a, b) => (b.grado - a.grado) || a.title.localeCompare(b.title));
  const globalHead = sortedAll[0]?.uid ?? null;
  const globalHeadArea = sortedAll[0]?.area_uid ?? null;
  return { heads, headSet, globalHead, globalHeadArea };
}

/** Area centroids distributed on a sphere (Fibonacci spiral). */
export function areaCentroids(areaUids: string[], radius = 460): Map<string, Vec3> {
  const uids = [...areaUids].sort();
  const n = Math.max(uids.length, 1);
  const golden = Math.PI * (3 - Math.sqrt(5));
  const out = new Map<string, Vec3>();
  uids.forEach((uid, i) => {
    const y = 1 - (i / Math.max(n - 1, 1)) * 2; // 1 .. -1
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i;
    out.set(uid, {
      x: Math.cos(theta) * r * radius,
      y: y * radius,
      z: Math.sin(theta) * r * radius,
    });
  });
  return out;
}

/** Node radius in world units, according to degree; heads are highlighted. */
export function nodeRadius(grado: number, isHead = false): number {
  const base = 5 + Math.sqrt(Math.max(grado, 0)) * 1.6;
  return isHead ? base * 2.1 + 10 : base;
}

export interface SimNode extends GraphNode {
  x: number; y: number; z: number;
  vx?: number; vy?: number; vz?: number;
  index?: number;
  radius: number;
  isHead?: boolean;
  /** Fixed anchor of the head (centroid of its area). */
  anchor?: Vec3;
  /** Live reference to the area's head (so that the members orbit it). */
  headRef?: SimNode | null;
}

export interface SimLink { source: string | SimNode; target: string | SimNode; uid: string }

/** Initial positions: heads at the centroid of their area, members scattered
 * around it (deterministic seed, no Math.random). */
export function initialPositions(nodes: GraphNode[], centroids: Map<string, Vec3>, jitter = 90, headSet?: Set<string>): SimNode[] {
  return nodes.map((n, i) => {
    const c = centroids.get(n.area_uid ?? '') ?? { x: 0, y: 0, z: 0 };
    const isHead = headSet?.has(n.uid) ?? false;
    const a = i * 2.399963; // golden angle
    const rr = isHead ? 4 : jitter * Math.sqrt((i % 30) / 30 + 0.1);
    return {
      ...n,
      x: c.x + Math.cos(a) * rr,
      y: c.y + Math.sin(a * 1.3) * rr,
      z: c.z + Math.sin(a) * rr,
      radius: nodeRadius(n.grado, isHead),
      isHead,
    };
  });
}