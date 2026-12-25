/** Progress + prerequisites of the release, ready for the views. */
import { useMemo, useSyncExternalStore } from 'react';
import { buildPrereqs, type Prereqs } from '../lib/learning';
import { useRelease } from '../lib/release';
import type { AreaInfo, ConceptIndexEntry, GraphData } from '../lib/types';
import { dueUids, knownUids, loadProgress, subscribeProgress } from '../state/progress';

const cache = new WeakMap<GraphData, Prereqs>();
function prereqsOf(graph: GraphData, byUid: Map<string, ConceptIndexEntry>, areaByUid: Map<string, AreaInfo>): Prereqs {
  let p = cache.get(graph);
  if (!p) {
    const rank = new Map([...byUid.values()].map((c) =>
      [c.uid, (areaByUid.get(c.area_uid ?? '')?.order ?? 99) * 1000 + (c.numero ?? 999)]));
    cache.set(graph, (p = buildPrereqs(graph, rank)));
  }
  return p;
}

export function useLearning() {
  const { graph, byUid, areaByUid } = useRelease();
  const progress = useSyncExternalStore(subscribeProgress, loadProgress);
  const prereqs = prereqsOf(graph, byUid, areaByUid);
  return useMemo(() => {
    // A concept that is no longer in the release is ignored, but not deleted from what is saved.
    const inRelease = (u: string) => byUid.has(u);
    return {
      progress, prereqs,
      known: new Set([...knownUids(progress)].filter(inRelease)),
      due: dueUids(progress).filter(inRelease),
    };
  }, [progress, prereqs, byUid]);
}
