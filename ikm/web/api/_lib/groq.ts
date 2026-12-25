/** Cliente Groq con rotación de keys y plazo total acotado. */
const GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions';
const ESPERAS_S = [0, 3, 8];
const PLAZO_MS = 40_000;

export type MotivoLlm = 'no_llm' | 'rate_limited' | 'provider_error';
export class LlmError extends Error {
  constructor(public motivo: MotivoLlm, detalle = '') { super(detalle || motivo); }
}

export function groqKeys(): string[] {
  return [process.env.GROQ_API_KEYS, process.env.GROK_KEY_1, process.env.GROK_KEY_2]
    .filter(Boolean).join(',').split(',').map((s) => s.trim()).filter(Boolean);
}

export async function groqJson(prompt: string): Promise<any> {
  const keys = groqKeys();
  if (!keys.length) throw new LlmError('no_llm');
  const fin = Date.now() + PLAZO_MS;
  let motivo: MotivoLlm = 'provider_error';
  let detalle = '';
  for (const espera of ESPERAS_S) {
    if (Date.now() + espera * 1000 >= fin) break;
    if (espera) await new Promise((r) => setTimeout(r, espera * 1000));
    for (const key of keys) {
      const resta = fin - Date.now();
      if (resta <= 0) break;
      try {
        const res = await fetch(GROQ_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}`, 'User-Agent': 'ikm-chat/2' },
          body: JSON.stringify({
            model: process.env.GROQ_MODEL || 'openai/gpt-oss-120b',
            messages: [{ role: 'user', content: prompt }],
            temperature: 0.2, max_tokens: 1500, reasoning_effort: 'low',
            response_format: { type: 'json_object' },
          }),
          signal: AbortSignal.timeout(Math.min(resta, 25_000)),
        });
        if (res.ok) return parseJson((await res.json())?.choices?.[0]?.message?.content ?? '');
        motivo = res.status === 429 ? 'rate_limited' : 'provider_error';
        detalle = `HTTP ${res.status}`;
      } catch (e: any) {
        motivo = 'provider_error';
        detalle = String(e?.name || e);
      }
    }
  }
  throw new LlmError(motivo, detalle);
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
