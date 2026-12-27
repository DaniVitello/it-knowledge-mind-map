/** Vercel function: turns a project goal into tasks linked to the map.
 * limits -> understand (model) -> find (RAG) -> write (model) -> check (code).
 * Contract: {status, tasks, gaps, concepts, trace?, degraded_reason?}. Consumed by
 * src/services/planner.ts. */
import { LlmError } from './_lib/groq.js';
import { acceptText } from './_lib/http.js';
import { findCandidates, understandGoal, writePlan } from './_lib/planner.js';
import { getRelease } from './_lib/release.js';
import type { ConceptEntry } from './_lib/retrieval.js';

export const config = { maxDuration: 60 };

/** Both calls to the model share this time, so the function answers before its limit. */
const TOTAL_MS = 48_000;
const UNDERSTAND_MS = 18_000;

export default async function handler(req: any, res: any) {
  const start = Date.now();
  const goal = await acceptText(req, res, 'goal');
  if (goal === null) return;

  let found: ConceptEntry[] = [];
  const links = () => found.slice(0, 8).map(({ uid, title, slug }) => ({ uid, title, slug }));
  try {
    const data = await getRelease(String(req.headers?.host ?? ''));
    let needs: string[] | null;
    try {
      needs = await understandGoal(goal, start + UNDERSTAND_MS);
    } catch (e) {
      // Even without a model, the person learns which concepts are close to the goal.
      found = (await findCandidates(goal, [goal], data)).candidates;
      throw e;
    }
    if (!needs) return res.status(200).json({ status: 'out_of_scope', tasks: [], gaps: [], concepts: [] });

    const { candidates, method } = await findCandidates(goal, needs, data);
    found = candidates;
    const plan = await writePlan({ goal, needs, candidates, method, data, deadline: start + TOTAL_MS });
    return res.status(200).json({ status: 'ok', ...plan, concepts: links() });
  } catch (e: any) {
    // The detail goes to the server log; the client only gets a stable reason.
    console.error('plan_degraded', e?.message ?? e);
    return res.status(200).json({
      status: 'degraded', tasks: [], gaps: [], concepts: links(),
      degraded_reason: e instanceof LlmError ? e.reason : 'internal_error',
    });
  }
}
