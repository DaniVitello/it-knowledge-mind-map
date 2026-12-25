/** Protección del endpoint público: tamaños, origen y consumo por IP.
 * Con KV_REST_API_URL/KV_REST_API_TOKEN (Upstash / Vercel KV) el conteo es
 * compartido entre instancias. Sin eso, el límite es por instancia: frena el
 * abuso casual, no un ataque distribuido. */
export const MAX_MENSAJE = 800;
const MAX_TURNOS = 6;
const MAX_TURNO = 600;

const LIMITES = { porMinuto: 8, porDia: 60, globalPorDia: 1000 };

type Headers = Record<string, string | string[] | undefined>;
const header = (h: Headers, k: string) => String((Array.isArray(h[k]) ? h[k]![0] : h[k]) ?? '').trim();

export function ipCliente(h: Headers): string {
  // Vercel fija x-real-ip en el borde; X-Forwarded-For lo puede inventar el cliente.
  return header(h, 'x-real-ip') || 'desconocida';
}

/** Origen permitido o null. Sin header Origin no hay navegador ajeno que frenar. */
export function origenPermitido(h: Headers): { ok: boolean; origin: string } {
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

export function limpiarHistorial(raw: unknown): string {
  if (!Array.isArray(raw)) return '';
  return raw
    .filter((t) => t && (t.role === 'user' || t.role === 'assistant') && typeof t.content === 'string')
    .slice(-MAX_TURNOS)
    .map((t) => `${t.role}: ${t.content.slice(0, MAX_TURNO)}`)
    .join('\n');
}

const memoria = new Map<string, { n: number; vence: number }>();

function contarEnMemoria(clave: string, segundos: number): number {
  const ahora = Date.now();
  if (memoria.size > 5000) for (const [k, v] of memoria) if (v.vence <= ahora) memoria.delete(k);
  const actual = memoria.get(clave);
  if (!actual || actual.vence <= ahora) {
    memoria.set(clave, { n: 1, vence: ahora + segundos * 1000 });
    return 1;
  }
  return ++actual.n;
}

async function contar(claves: Array<[string, number]>): Promise<number[]> {
  const url = process.env.KV_REST_API_URL;
  const token = process.env.KV_REST_API_TOKEN;
  if (url && token) {
    try {
      const res = await fetch(`${url}/pipeline`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(claves.flatMap(([k, s]) => [['INCR', k], ['EXPIRE', k, String(s)]])),
        signal: AbortSignal.timeout(1500),
      });
      const out = (await res.json()) as Array<{ result?: number }>;
      const conteos = claves.map((_, i) => Number(out[i * 2]?.result));
      if (res.ok && conteos.every(Number.isFinite)) return conteos;
    } catch { /* almacén caído: sigue el conteo local */ }
  }
  return claves.map(([k, s]) => contarEnMemoria(k, s));
}

/** Segundos a esperar si la IP (o el sitio entero) superó su cupo; 0 si puede seguir. */
export async function verificarCupo(ip: string): Promise<number> {
  const ahora = Math.floor(Date.now() / 1000);
  const minuto = Math.floor(ahora / 60);
  const dia = Math.floor(ahora / 86400);
  const finDelDia = 86400 - (ahora % 86400);
  const [m, d] = await contar([[`ikm:m:${ip}:${minuto}`, 60], [`ikm:d:${ip}:${dia}`, 86400]]);
  if (d > LIMITES.porDia) return finDelDia;
  if (m > LIMITES.porMinuto) return 60 - (ahora % 60) || 1;
  // Lo rechazado por IP no gasta el cupo de todos: si no, una sola IP apagaría el chat.
  const [g] = await contar([[`ikm:g:${dia}`, 86400]]);
  return g > LIMITES.globalPorDia ? finDelDia : 0;
}
