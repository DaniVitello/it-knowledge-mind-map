# IT Knowledge Map

[![CI](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml/badge.svg)](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml)

**[Open the site](https://it-mind-map.vercel.app)**

**From an idea to the first task.** Describe the software or data project you want to
build and get a plan: what to do, in what order, and what to learn for each step.

![Landing page: the goal field on the left, and one thread per concept gathering into a single point on the right](docs/images/landing.png)

## The story

Imagine a new city and a perfect map. You say *"I need to get to the hospital"*, and
someone answers *"it is on the map"*.

That was the first version of this project: 255 IT concepts and 1,038 connections,
good to look at and hard to use. We asked it what to learn for a logistics project with
AI. The answer was on the map, and the map could not give it.

Knowledge was never missing. A **route** was. Version 2 draws it.

## What you get

| The problem | What the project does |
|---|---|
| "I have an idea and do not know where to start" | Turns it into small tasks and opens the first one |
| "I do not know what this is called" | Searches by meaning: finds 41 of 42 test questions that never name the concept (by words, 17) |
| "The AI made that up" | A plan can only link to concepts that exist on the map |
| "I start many things and finish none" | One active task, a clear "done when", and evidence to finish it |
| "I got stuck" | Adds a smaller task about the concept that is missing |

No account is needed. Plans are saved in your browser.

## How it works

**The AI writes, the code decides.**

```text
your idea -> AI: what does it need? -> code: finds concepts on the map
          -> AI: writes the tasks   -> code: checks them and puts them in order -> your plan
```

The model (gpt-oss-120b) is good with words, so it reads and writes. Ordinary code sets
the limits, drops what is incomplete or does not exist, and orders the tasks by
prerequisites. If the search service fails, a second search takes over; if the model
fails, the map and your saved plans still work.

## Try it

```bash
cd ikm/web
npm install
npm run dev     # http://localhost:5173
```

This opens the map and the site. The planner and the chat also need a Groq key: see the
[development guide](docs/development.md#planner-and-chat).

Built with React, TypeScript, Vite, Tailwind and Vercel functions.

## Status

- Current version: **2.0.0**. Every change that reaches `main` is published automatically.
- The interface is in Spanish.
- The concept notes do not cite their sources yet, and the site says so on each one.

## Learn more

- [Development guide](docs/development.md): structure, commands, tests and deployment
- [Planner decisions](odd/tasks/project-planner.md): what was decided, and why

## License

The **code** is open under the [MIT license](LICENSE). The **content** of the map (its
concepts, connections and explanations) is not: [all rights reserved](CONTENT-LICENSE.md).
