/** Protection of the public endpoint: sizes, origin and usage per IP.
 * With KV_REST_API_URL/KV_REST_API_TOKEN (Upstash / Vercel KV) the count is
 * shared between instances. Without it, the limit is per instance: it stops
 * casual abuse, not a distributed attack. */
export const MAX_MESSAGE_CHARS = 800;
const MAX_TURNS = 6;
const MAX_TURN_CHARS = 600;

const LIMITS = { perMinute: 8, perDay: 60, globalPerDay: 1000 };

type Headers = Record<string, string | string[] | undefined>;
const header = (h: Headers, k: string) => String((Array.isArray(h[k]) ? h[k]![0] : h[k]) ?? '').trim();

export function clientIp(h: Headers): string {
  // Vercel sets x-real-ip at the edge; the client can forge X-Forwarded-For.
  return header(h, 'x-real-ip') || 'desconocida';
}

/** Allowed origin or null. Without an Origin header there is no foreign browser to stop. */
export function allowedOrigin(h: Headers): { ok: boolean; origin: string } {
  const origin = header(h, 'origin');
  if (!origin) return { ok: true, origin: '' };
  const extra = (process.env.ALLOWED_ORIGINS ?? '').split(',').map((s) => s.trim()).filter(Boolean);
  try {
    const u = new URL(origin);
    const ok = u.host === header(h, 'host') || extra.includes(origin);
    return { ok, origin };
  } catch {
    return { ok: false, origin };
  }
}

export function cleanHistory(raw: unknown): string {
  if (!Array.isArray(raw)) return '';
  return raw
    .filter((t) => t && (t.role === 'user' || t.role === 'assistant') && typeof t.content === 'string')
    .slice(-MAX_TURNS)
    .map((t) => `${t.role}: ${t.content.slice(0, MAX_TURN_CHARS)}`)
    .join('\n');
}

const memoryCounters = new Map<string, { n: number; expiresAt: number }>();

function countInMemory(key: string, seconds: number): number {
  const now = Date.now();
  if (memoryCounters.size > 5000) for (const [k, v] of memoryCounters) if (v.expiresAt <= now) memoryCounters.delete(k);
  const current = memoryCounters.get(key);
  if (!current || current.expiresAt <= now) {
    memoryCounters.set(key, { n: 1, expiresAt: now + seconds * 1000 });
    return 1;
  }
  return ++current.n;
}

async function count(keys: Array<[string, number]>): Promise<number[]> {
  const url = process.env.KV_REST_API_URL;
  const token = process.env.KV_REST_API_TOKEN;
  if (url && token) {
    try {
      const res = await fetch(`${url}/pipeline`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(keys.flatMap(([k, s]) => [['INCR', k], ['EXPIRE', k, String(s)]])),
        signal: AbortSignal.timeout(1500),
      });
      const out = (await res.json()) as Array<{ result?: number }>;
      const counts = keys.map((_, i) => Number(out[i * 2]?.result));
      if (res.ok && counts.every(Number.isFinite)) return counts;
    } catch { /* store is down: the local count takes over */ }
  }
  return keys.map(([k, s]) => countInMemory(k, s));
}

/** Seconds to wait if the IP (or the whole site) exceeded its quota; 0 if it may proceed. */
export async function secondsUntilAllowed(ip: string): Promise<number> {
  const now = Math.floor(Date.now() / 1000);
  const minute = Math.floor(now / 60);
  const day = Math.floor(now / 86400);
  const secondsLeftInDay = 86400 - (now % 86400);
  const [m, d] = await count([[`ikm:m:${ip}:${minute}`, 60], [`ikm:d:${ip}:${day}`, 86400]]);
  if (d > LIMITS.perDay) return secondsLeftInDay;
  if (m > LIMITS.perMinute) return 60 - (now % 60) || 1;
  // What is rejected per IP does not spend everyone's quota: otherwise a single IP would shut the chat down.
  const [g] = await count([[`ikm:g:${day}`, 86400]]);
  return g > LIMITS.globalPerDay ? secondsLeftInDay : 0;
}
