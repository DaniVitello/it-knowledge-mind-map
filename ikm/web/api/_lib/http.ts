/** Entry checks shared by the functions that call the model: origin, method, text
 * and usage limits. Returns the text, or null when it already answered. */
import { allowedOrigin, clientIp, MAX_MESSAGE_CHARS, secondsUntilAllowed } from './guard.js';

export async function acceptText(req: any, res: any, field: 'message' | 'goal'): Promise<string | null> {
  const { ok, origin } = allowedOrigin(req.headers ?? {});
  res.setHeader('Vary', 'Origin');
  if (ok && origin) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
    res.setHeader('Access-Control-Allow-Methods', 'POST, OPTIONS');
  }
  const reject = (status: number, body: Record<string, unknown>) => { res.status(status).json(body); return null; };
  if (!ok) return reject(403, { error: 'origin_not_allowed' });
  if (req.method === 'OPTIONS') { res.status(204).end(); return null; }
  if (req.method !== 'POST') return reject(405, { error: 'method_not_allowed' });

  const value = req.body?.[field];
  const text = typeof value === 'string' ? value.trim() : '';
  if (!text) return reject(422, { error: `${field}_required` });
  if (text.length > MAX_MESSAGE_CHARS) return reject(422, { error: `${field}_too_long`, max: MAX_MESSAGE_CHARS });

  const waitSeconds = await secondsUntilAllowed(clientIp(req.headers ?? {}));
  if (waitSeconds) {
    res.setHeader('Retry-After', String(waitSeconds));
    return reject(429, { error: 'rate_limited', retry_after: waitSeconds });
  }
  return text;
}
