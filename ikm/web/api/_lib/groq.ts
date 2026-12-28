/** Groq client with key rotation and a bounded total timeout. */
const GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions';
const RETRY_WAITS_S = [0, 3, 8];
const TOTAL_TIMEOUT_MS = 40_000;

export type LlmFailureReason = 'no_llm' | 'rate_limited' | 'provider_error';
export class LlmError extends Error {
  constructor(public reason: LlmFailureReason, detail = '') { super(detail || reason); }
}

export function groqKeys(): string[] {
  return [process.env.GROQ_API_KEYS, process.env.GROK_KEY_1, process.env.GROK_KEY_2]
    .filter(Boolean).join(',').split(',').map((s) => s.trim()).filter(Boolean);
}

export interface GroqOptions {
  /** Rules of the task, apart from what the person writes. */
  system?: string;
  /** Moment (ms) after which it stops trying. */
  deadline?: number;
  maxTokens?: number;
}

export async function groqJson(prompt: string, options: GroqOptions = {}): Promise<any> {
  const keys = groqKeys();
  if (!keys.length) throw new LlmError('no_llm');
  const deadline = options.deadline ?? Date.now() + TOTAL_TIMEOUT_MS;
  const system = options.system ? [{ role: 'system', content: options.system }] : [];
  let reason: LlmFailureReason = 'provider_error';
  let detail = '';
  for (const waitSeconds of RETRY_WAITS_S) {
    if (Date.now() + waitSeconds * 1000 >= deadline) break;
    if (waitSeconds) await new Promise((r) => setTimeout(r, waitSeconds * 1000));
    for (const key of keys) {
      const remainingMs = deadline - Date.now();
      if (remainingMs <= 0) break;
      try {
        const res = await fetch(GROQ_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}`, 'User-Agent': 'ikm-chat/2' },
          body: JSON.stringify({
            model: process.env.GROQ_MODEL || 'openai/gpt-oss-120b',
            messages: [...system, { role: 'user', content: prompt }],
            temperature: 0.2, max_tokens: options.maxTokens ?? 1500, reasoning_effort: 'low',
            response_format: { type: 'json_object' },
          }),
          signal: AbortSignal.timeout(Math.min(remainingMs, 25_000)),
        });
        if (res.ok) return parseJson((await res.json())?.choices?.[0]?.message?.content ?? '');
        reason = res.status === 429 ? 'rate_limited' : 'provider_error';
        detail = `HTTP ${res.status}`;
      } catch (e: any) {
        reason = 'provider_error';
        detail = String(e?.name || e);
      }
    }
  }
  throw new LlmError(reason, detail);
}

function parseJson(content: string): any {
  try {
    return JSON.parse(content);
  } catch {
    const m = content.match(/\{[\s\S]*\}/);
    if (!m) throw new Error('invalid_json');
    return JSON.parse(m[0]);
  }
}
