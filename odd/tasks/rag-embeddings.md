# RAG embeddings

Objective: answer questions that do not name the concept, by adding embeddings to the current retrieval.
Branch: `feat/rag-embeddings` (on top of `feat/knowledge-orchestration`, local commits, no push). Delivery: `ask-on-risk`. Runners: `py -m pytest ikm/tests`, `npx vitest run` (in `ikm/web/`).
Provider: Gemini `gemini-embedding-2`, 768 dimensions. Key in the `GEMINI_API_KEY` user variable, never in the repository. Engram mirror pending (server not connected).

## Specs

- S1 Benchmark: about 40 paraphrased questions, written before measuring and not tuned afterwards. The same set scores the Python backend and the public chat.
- S2 Example questions per concept, generated at build time and added to the search, at no cost per visit. The generator never sees the benchmark.
- S3 Embeddings join the current search, they do not replace it: title, alias and relation questions stay at 100%.
- S4 If Gemini fails or runs out of quota, the chat keeps answering with the current search.
- S5 The published site does not change until the user has seen the numbers.
- S6 Before publishing: use the paid tier or tell visitors that their questions reach Google (the free tier uses content to improve Google products).

## Tasks

- [x] T1 (S1) inline: 42 paraphrases, alternatives accepted, baseline measured
- [ ] T2 (S2) inline: example questions, measured on their own
- [ ] T3 (S3) inline: embeddings trial, measured on their own and combined with T2
- [ ] T4 (S3, S4) inline: vectors in the release and hybrid search in both backends, only if T3 improves the baseline
- [ ] T5 (S5, S6) user decision on publishing

## Log

- L1 (2026-12-25, user): "tengo api key de gemini"; after the plan and the data-use notice: "done, autorizo" (send the notes and the test questions to Google with that key).
- L2 (T1): baseline on 42 paraphrases: Python backend 16/42 (38%), public chat 17/42 (40%). Title, alias and relation questions 100% on both. The first 10 questions alone gave 4/10 in Python.
- L3 (blocker for T2 and T3): Gemini rejects the key with HTTP 401, "API key not valid", reason `ACCESS_TOKEN_TYPE_UNSUPPORTED`, on the model list and on both embedding models, also after the documented one-minute activation.
