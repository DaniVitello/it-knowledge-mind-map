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
- [ ] T2 (S2) inline: example questions generated and measured (L5); wiring them into the search is pending
- [x] T3 (S3) inline: embeddings trial, partial: 200 of 255 concepts, 34 of 42 questions (L6)
- [ ] T4 (S3, S4) inline: vectors in the release and hybrid search in both backends, only if T3 improves the baseline
- [ ] T5 (S5, S6) user decision on publishing

## Log

- L1 (2026-12-25, user): "tengo api key de gemini"; after the plan and the data-use notice: "done, autorizo" (send the notes and the test questions to Google with that key).
- L2 (T1): baseline on 42 paraphrases: Python backend 16/42 (38%), public chat 17/42 (40%). Title, alias and relation questions 100% on both. The first 10 questions alone gave 4/10 in Python.
- L3 (blocker for T2 and T3): Gemini rejects the key with HTTP 401, "API key not valid", reason `ACCESS_TOKEN_TYPE_UNSUPPORTED`, on the model list and on both embedding models, also after the documented one-minute activation.
- L4 (key): the stored value was wrong; after the user saved it again, the model list and both embedding models answer.
- L5 (T2): 1530 questions, 6 per concept, written by `gemini-3.5-flash` from the notes only. Python backend: 34/42 (from 16/42) with the first 4 matches placed ahead, only when the question names no concept; title, alias and relation stay at 100%. Overlap with the benchmark: one near copy (Jaccard 0.44), on a question the baseline already answered. The number of matches (4) was picked on this same set. Not measured in the public chat.
- L6 (T3): one vector per concept (title, objective, key ideas). Same 200 concepts and 34 questions for every method, concept ranking, hits in the top 1/2/4/8: note text 6/8/13/17, example questions 19/25/27/28, embeddings 29/32/33/34, equal-weight fusion 27/28/29/32. Embeddings alone beat the fusion, so the example questions are the fallback, not a second vote.
- L7 (limits observed, free tier): 100 embeddings per minute and 1000 per day per model; every text in a batch counts. Embedding by chunk (2295) does not fit in a day; by concept (255) does. The remaining 55 concepts wait for the daily quota.
