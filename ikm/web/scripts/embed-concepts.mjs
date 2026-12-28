// Builds public/rag/concepts.json: one vector per concept plus its example questions.
// Only what changed is sent to Gemini, and every batch is saved, so it can be resumed.
// Usage: GEMINI_API_KEY=... node scripts/embed-concepts.mjs [--eval]
//   --eval also embeds the questions of ikm/eval/retrieval.json, so the tests need no network.
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { embeddingText, textHash } from './embedding-text.mjs';

const MODEL = 'gemini-embedding-2';
const DIM = 768;
// The free tier allows 100 texts per minute.
const BATCH = 90;
const PAUSE_MS = 62_000;

const web = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = resolve(web, 'public/rag/concepts.json');
const EVAL_OUT = resolve(web, '../eval/retrieval-vectors.json');
const readJson = (path) => JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''));
const readOr = (path, empty) => { try { return readJson(path); } catch { return empty; } };

const key = process.env.GEMINI_API_KEY;
if (!key) { console.error('Falta GEMINI_API_KEY.'); process.exit(1); }

/** 8 bits per dimension: the search compares angles, so the scale does not matter. */
function pack(values) {
  const max = Math.max(...values.map(Math.abs)) || 1;
  return Buffer.from(Int8Array.from(values, (v) => Math.round((v / max) * 127)).buffer).toString('base64');
}

async function embed(texts) {
  const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:batchEmbedContents`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key },
    body: JSON.stringify({
      requests: texts.map((text) => ({ model: `models/${MODEL}`, content: { parts: [{ text }] }, outputDimensionality: DIM })),
    }),
  });
  if (!res.ok) throw new Error(`Gemini HTTP ${res.status}: ${(await res.text()).slice(0, 300)}`);
  const { embeddings } = await res.json();
  if (embeddings?.length !== texts.length || embeddings.some((e) => e.values?.length !== DIM)) throw new Error('Respuesta con otra forma.');
  return embeddings.map((e) => pack(e.values));
}

let sent = 0;
async function embedPending(pending, save) {
  for (let i = 0; i < pending.length; i += BATCH) {
    if (sent) await new Promise((r) => setTimeout(r, PAUSE_MS));
    const batch = pending.slice(i, i + BATCH);
    const vectors = await embed(batch.map((x) => x.text));
    sent += batch.length;
    batch.forEach((x, n) => { x.vector = vectors[n]; });
    save();
    console.log(`${Math.min(i + BATCH, pending.length)}/${pending.length}`);
  }
}

const dir = resolve(web, 'public/release/concepts');
const { preguntas } = readJson(resolve(web, '../content/curated/questions.json'));
const same = (old) => (old.model === MODEL && old.dim === DIM ? old : {});
const previous = new Map((same(readOr(OUT, {})).concepts ?? []).map((c) => [c.uid, c]));
const concepts = readdirSync(dir).sort().map((file) => {
  const page = readJson(resolve(dir, file));
  const text = embeddingText(page);
  const hash = textHash(text);
  const old = previous.get(page.uid);
  return { uid: page.uid, text, hash, vector: old?.hash === hash ? old.vector : null, questions: preguntas[`${page.area_uid}/${page.title}`] ?? [] };
});
const saveConcepts = () => {
  mkdirSync(dirname(OUT), { recursive: true });
  const rows = concepts.filter((c) => c.vector).map(({ uid, hash, vector, questions }) => JSON.stringify({ uid, hash, vector, questions }));
  writeFileSync(OUT, `{"model":"${MODEL}","dim":${DIM},"concepts":[\n${rows.join(',\n')}\n]}\n`);
};
await embedPending(concepts.filter((c) => !c.vector), saveConcepts);
saveConcepts();

if (process.argv.includes('--eval')) {
  const old = same(readOr(EVAL_OUT, {})).questions ?? {};
  const cases = readJson(resolve(web, '../eval/retrieval.json')).casos.filter((c) => c.tipo === 'parafrasis')
    .map(({ pregunta }) => ({ question: pregunta, text: `task: search result | query: ${pregunta}`, vector: old[pregunta] ?? null }));
  const saveCases = () => writeFileSync(EVAL_OUT, `${JSON.stringify({
    model: MODEL, dim: DIM, questions: Object.fromEntries(cases.filter((c) => c.vector).map((c) => [c.question, c.vector])),
  }, null, 1)}\n`);
  await embedPending(cases.filter((c) => !c.vector), saveCases);
  saveCases();
}
console.log(`Listo: ${concepts.filter((c) => c.vector).length} conceptos, ${sent} textos enviados.`);
