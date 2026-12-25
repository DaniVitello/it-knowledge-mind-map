/** "Obsidian mode" graph: replicates the mind map of the IT-Mind-Map vault.
 * The vault has a root (00 - Indice Maestro IT, the "mercado IT") that links to the
 * 10 areas AND directly to the 255 concepts; each area index links to its root and
 * to its concepts; the concepts have their actual relations.
 * Here that hierarchy (root + area heads) is added to the concept graph, so that
 * the root becomes the giant central node, the areas medium heads and the concepts
 * small leaves (size by degree, like Obsidian).
 */
import type { GraphNode, GraphEdge } from './types';

export const ROOT_UID = 'root';
export const areaNodeUid = (areaUid: string) => `area:${areaUid}`;

export type NodeKind = 'root' | 'area' | 'concept';
export function nodeKind(uid: string): NodeKind {
  if (uid === ROOT_UID) return 'root';
  if (uid.startsWith('area:')) return 'area';
  return 'concept';
}

export interface ObsidianGraph { nodes: GraphNode[]; edges: GraphEdge[] }

const hEdge = (uid: string, source: string, target: string): GraphEdge => ({
  uid, source, target, type: 'jerarquia', cross_area: false, has_explanation: false,
});

/** Builds the augmented graph: root + area heads + concepts + hierarchy + relations. */
export function buildObsidianGraph(
  graph: { nodes: GraphNode[]; edges: GraphEdge[] },
  areas: { uid: string; name: string }[],
  rootTitle = 'Mercado IT',
): ObsidianGraph {
  const nodes: GraphNode[] = [];
  const edges: GraphEdge[] = [];

  nodes.push({ uid: ROOT_UID, title: rootTitle, slug: 'mercado-it', area_uid: null, grado: 0, x: 0, y: 0 });
  for (const a of areas) {
    nodes.push({ uid: areaNodeUid(a.uid), title: a.name, slug: a.uid, area_uid: a.uid, grado: 0, x: 0, y: 0 });
  }
  for (const n of graph.nodes) nodes.push({ ...n });

  // Vault hierarchy: root → area, root → concept, area → concept.
  for (const a of areas) edges.push(hEdge(`h-root-${a.uid}`, ROOT_UID, areaNodeUid(a.uid)));
  for (const n of graph.nodes) {
    edges.push(hEdge(`h-root-${n.uid}`, ROOT_UID, n.uid));
    if (n.area_uid) edges.push(hEdge(`h-area-${n.uid}`, areaNodeUid(n.area_uid), n.uid));
  }
  // Actual relations between concepts (kept as they are).
  for (const e of graph.edges) edges.push(e);

  // Actual degree counting every link (the root ends at ~265, areas ~26, leaves a few).
  const degree = new Map<string, number>();
  for (const e of edges) {
    degree.set(e.source, (degree.get(e.source) ?? 0) + 1);
    degree.set(e.target, (degree.get(e.target) ?? 0) + 1);
  }
  for (const n of nodes) n.grado = degree.get(n.uid) ?? 0;

  return { nodes, edges };
}