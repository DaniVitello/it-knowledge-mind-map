# Project planner

Objective: turn the map from a showcase into a product. A person says what they want to build and gets an ordered plan of small tasks, each linked to the concepts it needs.
Branch: `feat/project-planner` (from `8acd729`, local commits, no push). Delivery: one commit per layer; the shape of the pull request is asked before the push. Runners: `npx vitest run` and `npx tsc --noEmit` (in `ikm/web/`), `py -m pytest ikm/tests`.
Engram mirror pending (server not connected).

## Specs

- S1 Goal to plan. A person writes a goal such as "what kind of path i need to learn to make a project about logistic using ai" and gets ordered tasks. Each task has a title, a "done when" and the concepts it needs, linked to their pages.
- S2 Real concepts only. A plan never shows a concept that is not in the release. What the goal needs and the map does not cover is listed as a gap.
- S3 Order comes from code. Concepts and tasks are ordered with the `prerequisite` relations, not by the model. What the person already knows is skipped.
- S4 The gate holds. A task whose previous tasks are not done cannot be started, by any route. There is one active task at a time.
- S5 "I'm stuck" adds a smaller task about a missing concept in front of the current one.
- S6 Finishing a task asks for evidence. Unticked work is never marked as done automatically.
- S7 Plans are saved in the browser, without an account. No link or example can overwrite a saved plan.
- S8 RAG finds concepts that the question does not name. Embeddings join the current search. Title, alias and relation questions stay at 100%, and paraphrases must beat 17/42.
- S9 If Gemini or Groq fails, the site keeps working: the search falls back, and the planner says so and offers the concepts it found.
- S10 The chat explains connections among up to 10 named concepts, sends path questions to the planner, and answers "ONLY" about the project. The limit is enforced in code as well as in the prompt.
- S11 A "how this was made" panel shows the route, the concepts found, the sources and the checks.
- S12 "in the end, make a new orientend landing page": the landing presents the planner first and the map as its foundation.
- S13 Before publishing, visitors are told which text reaches Groq and Google.
- S14 "documentate every decision and planing into a .md file on the project": this file.

## Design

### Flow

```text
goal -> limits -> understand (model) -> find (RAG) -> propose tasks (model) -> check (code) -> order (browser) -> save
             \-> out of scope: fixed reply       \-> nothing found: gaps only
```

The model reads and writes language. Code decides the route, what counts as valid and the order.

### Layers

| Layer | What it adds | Where |
|---|---|---|
| 1 Domain | Plan rules, order, gate, "I'm stuck", saving | `src/lib/plan.ts`, `src/state/plans.ts` |
| 2 RAG | Concept vectors, example questions, hybrid search | `scripts/`, `public/rag/`, `api/_lib/` |
| 3 AI harness | Goal to checked tasks | `api/plan.ts`, `api/_lib/planner.ts`, `api/_lib/groq.ts` |
| 4 Screens | Goal, Plan and Today | `src/routes/Plan*.tsx`, `src/services/` |
| 5 Chat harness | Question routes, scope, up to 10 concepts, trace | `api/chat.ts`, `api/_lib/` |
| 6 Landing | Planner first, privacy notice | `src/routes/Landing.tsx`, `Privacy.tsx` |
| 7 Release | Full checks, push, deploy | needs the user |

All paths are under `ikm/web/`.

### What comes from the AI Studio version

Nothing is copied as code: it uses newer major versions of React and Tailwind. These ideas are rebuilt:

| Idea | Decision |
|---|---|
| Goal, finish line and task chain | Use. Order comes from the prerequisites, not from "depends on the previous one" |
| "Done when" on each task | Use |
| One active task, next two visible | Use. "Next" is calculated, so it cannot hold a locked task |
| "I'm stuck" creates a task | Use, with the concept taken from the graph |
| Evidence when finishing | Use, without ticking steps automatically |
| Check that drops unknown concept ids | Use, and move it to the server |
| Grid map and its 25 concepts | Do not use: the project has 255 concepts and 1038 relations |
| Firebase login and sync | Do not use yet: browser storage is enough |
| Inbox, timer, review, evidence log, tour | Do not use: they make it a general productivity app |
| `?preset=` links | Do not use: they overwrite saved work |

### Decisions

| # | Decision | Reason |
|---|---|---|
| D1 | The order is calculated in the browser | It already has the graph, and what the person knows never leaves the device |
| D2 | Two model calls per plan, with a search between them | The second call can only choose from concepts that were found |
| D3 | A lock is calculated from the tasks, never saved | A saved lock can disagree with the tasks; that is how the AI Studio gate fails |
| D4 | One vector per concept, 768 dimensions, stored as 8-bit integers | One vector per passage does not fit in the free daily quota |
| D5 | Each vector keeps the hash of its concept | A changed page is detected and embedded again |
| D6 | Example questions are the fallback for embeddings | They need no external call; in the trial embeddings alone beat the fusion |
| D7 | The model states the scope inside its answer, and code replaces out-of-scope answers | It enforces S10 without a third call |
| D8 | "About the project" means the 10 areas of the map and how to learn or build with them (assumption) | The user has not defined the limit more precisely |
| D9 | The interface stays in Spanish | The current site is in Spanish; code and docs stay in English |
| D10 | No new dependencies | The current stack covers every layer |
| D11 | Vectors live in `public/rag/`, outside the release | The release manifest checks its own files; publishing a release neither lists nor deletes this folder |
| D13 | `npm run embed` rebuilds the vectors, and a test fails when a page changed without it | Outdated vectors would otherwise fail silently |
| D14 | The plan is a draft until the person saves it, and tasks can be removed | The person approves what the model proposes |
| D15 | `npm run dev:functions` serves the Vercel functions locally | `npm run dev` only reaches the Python backend, which is not what is published |
| D16 | An answer is only shown if it cites the map or the question names one of its concepts | The model can be talked out of a rule in the prompt, not out of this check |
| D17 | A project question gets a fixed reply and a button to the planner, without calling the model | The chat answers in four short blocks, which is not enough for a plan |
| D18 | The landing shows one example, and a test compares its concepts and order with the release | A made-up example would promise something the planner does not do |
| D19 | One Groq key | Groq limits are per organization, so a second key of the same account adds no quota. Keys of different accounts are not an option: its acceptable use policy forbids passing the limits "by registering multiple accounts or orchestrating usage between multiple organizations" |
| D20 | The landing has three jobs: attract (threads), explain (the connections that become steps), hand over (one click to the plan) | Asked by the user on 2026-12-28 |
| D21 | From the landing, the click starts the plan; from the chat, the text waits | The landing says next to the button that the text is sent. A second button and a welcome dialog on top of the project stopped new people |
| D22 | The motion of the landing ends by itself and is a still picture with reduced motion | Nothing should move for long without the person asking for it |
| D12 | Tasks without a prerequisite between them can be done in any order | A lock needs a reason that the graph can show |

## Tasks

- [x] T1 (S3-S7) inline: domain rules and saving. RED: missing modules; GREEN: 15 new tests. Commit `3f9c969`
- [x] T2 (S8, S9) inline: example questions, vectors and hybrid search, measured on `ikm/eval/retrieval.json` (L6)
- [x] T3 (S1, S2, S9, S11) inline: planner endpoint with its checks, tested with a simulated model (L7)
- [x] T4 (S1, S3-S7, S9, S11) inline: goal, plan and today screens, checked in a real browser on desktop and phone (L8)
- [x] T5 (S10, S11) inline: chat routes, scope and trace (L9)
- [x] T6 (S12, S13) inline: landing and privacy (L10)
- [ ] T7 (S13) full checks, then the user decides on push and deploy

## Needs from the user before publishing

- A Groq key on this machine, or a preview deployment, to test plans with the real model. Without it only simulated answers are tested.
- `GEMINI_API_KEY` in Vercel, and the choice between the paid tier and a notice to visitors (`rag-embeddings.md`, S6).
- Which Vercel project serves `it-knowledge-map-v2.vercel.app`: on 2026-12-27 it did not have `/learn`, although `origin/main` does.

## Log

- L1 (2026-12-27, user): "yeah, before that make a plan, for you to understand what part of the new code we gonna implement and add onto the local files, and then push to remote and deploy. so every idea , converted into a technical plan, with layers, for you to code step by step. implement every aspect needed , and in the end, make a new orientend landing page , as we gonna have more funcitonalities. please queue RAG, harness if is necesary, and AI Functionalities . documentate every decision and planing into a .md file on the project"
- L2 (evidence): the live chat answered the logistics goal of S1 with "No hay documentación específica en el contexto" and one general sentence, without concepts.
- L3 (evidence, AI Studio version run locally): opening `?preset=landing-page` replaced a saved task. `canAddToQueue` and `canPromoteToNow` let a task through with an unfinished prerequisite. Its AI drafts link each task only to the previous one.
- L4 (baseline): 156 web tests pass and the types are clean at `8acd729`.
- L5 (evidence): the vectors of the T3 trial in `rag-embeddings.md` were not saved, so the 255 concepts are embedded again.
- L6 (T2, measured): share of the 42 questions that do not name the concept and still find it in the first 8 passages. Words only: 17/42. Example questions (no external call): 28/42. Embeddings: 41/42. Title, alias and relation questions stay at 100% in the three cases. The test pins these numbers.
- L7 (T3): nine titles exist in more than one area (for example SQL in backend and database), so the list sent to the model includes the area. Real answers from gpt-oss are not tested yet: this machine has no Groq key.
- L8 (T4, real browser with real embeddings and a simulated model): found and fixed that (a) the summaries sent to the model were mostly a technical header, (b) a goal with "using ai" brought no AI concept because only the needs were searched, (c) the phone bar had no link to the planner, (d) the welcome dialog described only the map.
- L9 (T5): the search linked at most four concepts and only joined the first two. It now takes ten and joins them with the shortest paths. Known limit: a model that writes something off-topic and also cites a real passage would pass the check of D16; only tests with the real model can show how often that happens.
- L10 (T6): the landing starts with the goal field and draws one plan as a route. The animated background is no longer used there; its file was kept because deleting files needs an explicit order. The privacy page said that the chat requires a session, which is not true for the published functions; it now names Groq and Google.
- L11 (2026-12-27, limits): the Groq page lists 10 requests per minute, 100 per day, 8K tokens per minute and 200K per day for gpt-oss-120b (its text does not make clear for which plan). A plan uses two requests, so 100 per day would be about 50 plans. Past the limit the site says so and offers the concepts it found.
- L12 (checks before T7): 221 web tests, types and build pass; 8 browser tests pass with the installed Edge, because the Chromium of Playwright is not installed on this machine. Pending: `npm run eval:model` with a real key.
- L13 (2026-12-28, first run with the real gpt-oss-120b): one failure in the 12 checks. "Como hago para que mi pagina no pierda los datos si se corta la luz" was answered as out of scope because it names no concept. Rule 1 of the chat now says that an IT problem in common words belongs to the map. After the change the 12 checks pass, including the poem, translation and "use TCP as an excuse" attempts. With 8K tokens per minute the script has to wait, so `eval:model` now waits and asks again when the model is limited.
- L14 (seen in L13, open): a goal written in English gets its tasks in Spanish.
- L15 (2026-12-28, user, verbatim): "its ok, we have to make a better landing page, with a good hero section, you can use our skills and plugins oriented to frontend , to understand what to do and when, adaptating it to our project" / "pleas use professional use cases, going from bussines, sales, or software developing" / "its a good first test, but i like to not use the obsidian graph on the hero, at least not that way. and the animations of dots and lines, a little bit more " soft ", with les width maybe. we have to understand that the page is for " atract " people, besides of communication our solution, and then make an onboarding to our app" / "but actually the idea to representat how the connections gave the steps its good, we have to mantain that maybe on another page section, because its a wonderfull idea"
- L16 (T6 again): hero with one thread per concept (`threads.ts`); section "Las conexiones te dan los pasos" where the concepts leave the map and land on the steps (`conceptMap.ts`); three professional examples taken from real plans and shortened; guided start in /plan (three steps, straight to the first task). `npm run landing-map` rewrites the data of the drawings after a release, and a test fails if it is old. New dependency: `@fontsource-variable/overpass` (OFL), served by the site. `CompareSlider` and `GenerativeCanvas` are no longer used in the landing; their files were kept.
- L17 (found with the examples, open): the order by prerequisites can put a task before another that the project needs first. With "Relational Databases" in the first task, "publish the monthly summary" came before "save the sales", because the map teaches APIs before databases. The examples use concepts where both orders agree.
- L18 (checks): 229 web tests, 8 browser tests, types and build pass; whole path with the real model in the browser: 21 s from the click to the draft, one request.
- L19 (2026-12-28, user, verbatim): "all the actual changes, commit to the remote repository, with name " it knowledge map v 2.0.0 " and before that, add onto a footer of the landing and the side bar , the "v 2.0.0"". The version is written only in `ikm/web/package.json`; the footer and the sidebar read it, and a test compares them. Checks: 231 web tests, 8 browser tests, types and build pass. The branch is pushed; merging to `main` and publishing the site stay open in T7.
- L20 (2026-12-28, user, verbatim): "commit, push, and then deploy to vercel the it knowledge map version 2.0.0" / "the idea is to disponibilice the vercel deploy automatically with each push on github, like landing cv". There are two Vercel accounts with a project of the same name. The one of Landing CV serves `it-mind-map.vercel.app` and is now connected to this repository (root directory `ikm/web`, production branch `main`). The other one serves `it-knowledge-map-v2.vercel.app` with manual copies; that is why it did not have `/learn`.
