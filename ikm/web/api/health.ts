/** Health del chat (probe del frontend) en Vercel. */
import { groqKeys } from './_lib/groq.js';

export default function handler(_req: any, res: any) {
  return res.status(200).json({ status: 'ok', llm_disponible: groqKeys().length > 0 });
}
