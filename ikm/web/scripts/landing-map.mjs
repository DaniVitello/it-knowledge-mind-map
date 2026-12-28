// Writes the small copy of the graph that the landing draws (src/data/landing-map.json).
// Usage, after publishing a release: npm run landing-map
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';

const graph = JSON.parse(readFileSync('public/release/graph.json', 'utf8'));
const areas = [...new Set(graph.nodes.map((n) => n.area_uid))].sort();
const index = new Map(graph.nodes.map((n, i) => [n.uid, i]));
const half = Math.max(...graph.nodes.flatMap((n) => [Math.abs(n.x), Math.abs(n.y)]));
const round = (v) => Math.round((v / half) * 1000) / 1000;
const data = {
  areas,
  /** [uid, title, area index, x, y], with x and y between -1 and 1. */
  nodes: graph.nodes.map((n) => [n.uid, n.title, areas.indexOf(n.area_uid), round(n.x), round(n.y)]),
  /** [node index, node index] */
  edges: graph.edges.map((e) => [index.get(e.source), index.get(e.target)]),
};
mkdirSync('src/data', { recursive: true });
writeFileSync('src/data/landing-map.json', `${JSON.stringify(data)}\n`);
console.log(`${data.nodes.length} concepts, ${data.edges.length} relations`);
