// What is sent to embed a concept. The script and the freshness test share it.
import { createHash } from 'node:crypto';

export function embeddingText(page) {
  const { objetivo = '', ideas_clave = '' } = page.sections ?? {};
  return `title: ${page.title} | text: ${`${objetivo}\n${ideas_clave}`.trim()}`;
}

export const textHash = (text) => createHash('sha256').update(text).digest('hex').slice(0, 16);
