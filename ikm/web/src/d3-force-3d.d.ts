/** Type declaration for d3-force-3d (it ships no types). Enough for its use in
 * Graph3D/forceLayout; the simulation is typed as any at the edges.
 */
declare module 'd3-force-3d' {
  export function forceSimulation(nodes?: any[], numDimensions?: number): any;
  export function forceLink(links?: any[]): any;
  export function forceManyBody(): any;
  export function forceCollide(radius?: any): any;
  export function forceX(x?: any): any;
  export function forceY(y?: any): any;
  export function forceZ(z?: any): any;
  export function forceCenter(x?: number, y?: number, z?: number): any;
  export function forceRadial(radius?: any, x?: number, y?: number, z?: number): any;
}