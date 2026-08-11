# AGENTS.md — Working specification

**The project is built and passing.** 29 tests, Recall@5 15/15, routing
accuracy 22/22, demo runs offline with no API key.

This file is the contract for changing it: the invariants that must hold, the
conventions to follow, and how to verify nothing broke. Read it before editing.

---

## 0. Ground rules for the agent

1. **Do not rewrite files marked EXISTING.** They are written, tested, and
   canonical. Read them for context. Only modify one if this spec explicitly
   says to, and then only the named function.
2. **Verify after every file.** Each section below ends with a command. Run it.
   If it fails, fix before moving on. Do not batch work and verify at the end.
3. **No new dependencies.** The list in section 3 is complete. If a task seems
   to need another package, the task is wrong — re-read the spec.
4. **Never invent property data.** All property facts come from
   `properties.json`. If a function needs a field that does not exist, add it
   to the generator in `seed_data.py` and regenerate — do not hardcode.
5. **Every LLM call must degrade.** If the API key is missing, the quota is
   exhausted, or the call fails, the program must still run and produce output.
   No unhandled exception may reach the user.
6. **Comment the why, not the what.** `# hard filter before semantic search:
   a guest who says "under 3000" means it` is useful. `# loop over properties`
   is noise. This is an explicit requirement from the reviewer.
7. **Python 3.11+.** Type hints on every public function.

---

## 1. What this project is

A conversational agent for travel in Assam, India. Hotel property
recommendation is **one capability among several**, not the thing every turn
runs through.

The core design claim: **the LLM does query understanding and explanation; the
database does retrieval and ranking.** Passing hundreds of properties into a
prompt is slow, non-deterministic, and hallucinates amenities.

Three ways the system can fail, all of which the router exists to prevent:

- **Too eager** — user asks about Bihu festival dates, gets five hotels.
- **Too passive** — user says "three days near Kaziranga with my parents,
  mid-range" and the agent just chats.
- **Too early** — recommends knowing only the city, returning a generic list
  no better than browsing.

---

## 2. Repository structure

Build exactly this. Do not add files not listed here.

```
hotel-chat-recommender/
├── README.md                  EXISTING
├── AGENTS.md                  this file
├── pyproject.toml             EXISTING — packaging, pytest, ruff config
├── Makefile                   EXISTING — install / seed / demo / test / lint
├── .env.example  .gitignore   EXISTING
├── src/hotel_recsys/
│   ├── config.py              EXISTING — every tunable number
│   ├── models.py              EXISTING — Slots, SearchResult, Branch, Intent
│   ├── cli.py                 EXISTING — interactive demo
│   ├── data/
│   │   ├── generator.py       EXISTING — seeded synthetic properties
│   │   └── loader.py          EXISTING — single point of property access
│   ├── retrieval/
│   │   ├── filters.py         EXISTING — Layer 1, hard constraints
│   │   ├── embeddings.py      EXISTING — Layer 2, encoder + fallback
│   │   ├── ranking.py         EXISTING — Layer 3, weighted rerank
│   │   └── search.py          EXISTING — public API
│   ├── agent/
│   │   ├── router.py          EXISTING — LLM + keyword routers
│   │   ├── policy.py          EXISTING — decide_branch, relax, next_question
│   │   ├── tools.py           EXISTING — Unit 1 Tool class + @tool
│   │   ├── loop.py            EXISTING — Thought/Action/Observation
│   │   └── compose.py         EXISTING — reply composition + fallbacks
│   └── llm/
│       ├── client.py          EXISTING — cache, backoff, quota handling
│       └── prompts.py         EXISTING — prompt templates only
├── data/
│   ├── properties.json        GENERATED
│   └── eval/*.json            EXISTING — versioned eval sets
├── tests/                     EXISTING — 29 tests, all offline
├── docs/                      EXISTING
└── db/schema.sql              EXISTING — production Postgres target
```

---

## 3. Environment

Dependencies are declared in `pyproject.toml`, split into extras on purpose:

```
core           numpy, python-dotenv
[llm]          google-genai
[embeddings]   sentence-transformers
[dev]          pytest, ruff
```

The split means the test suite and the offline demo install with neither an API
SDK nor a 130MB model download. Do not collapse them into one dependency list.

```bash
pip install -e ".[dev]"                 # tests + offline demo
pip install -e ".[llm,embeddings]"      # full
```

**Verify:** `python -m hotel_recsys.data.generator` prints the distribution
summary; every archetype must have at least 3 properties.

---

## 4. Existing files — read these first

### `seed_data.py` → `properties.json`

Generates 50 synthetic Assam properties across 6 towns and 6 archetypes.
Deterministic (`SEED = 47`).

**The invariant that matters:** each property's `blurb` is assembled from the
same archetype that sets its numeric columns. A property scoring 2.1 on
quietness whose blurb says "peaceful retreat" would make the embedding noise
and the evaluation meaningless. Preserve this if you touch the generator.

Property record shape:

```json
{
  "id": "P001",
  "name": "Riverview Retreat",
  "archetype": "riverside",
  "type": "resort",
  "city": "Guwahati",
  "state": "Assam",
  "locality": "Uzan Bazar",
  "star_rating": 4,
  "price_per_night_inr": 5200,
  "max_occupancy": 3,
  "is_available": true,
  "amenities": ["wifi", "parking", "restaurant"],
  "policies": ["local_id_accepted", "unmarried_couples_allowed"],
  "signals": {
    "avg_rating": 4.5,
    "review_count": 210,
    "quietness": 4.2,
    "distance_center_km": 3.1
  },
  "blurb": "Resort in Uzan Bazar, Guwahati. Overlooking the Brahmaputra. ..."
}
```

`archetype` is an evaluation label only. It must never be used as a search
feature — doing so would make the eval circular.

### `retrieval.py`

Hard filter → semantic rank → weighted rerank. No API key required.

- `search(city, budget_max_inr, vibe, guests, required_amenities, policy_requirements, exclude_ids, limit) -> list[dict]`
- `load_property(property_id) -> dict`
- `count(city, budget_max_inr) -> int`
- `run_eval(k=5) -> None`

Embedding backend: `sentence-transformers` with `BAAI/bge-small-en-v1.5`,
falling back to an IDF-weighted bag-of-words if the package or model is
unavailable. The fallback exists so a demo never fails because of a download.

Rerank weights, in `retrieval.py` as module constants:

```
0.50 * semantic + 0.20 * (rating/5) + 0.20 * price_fit + 0.10 * popularity
```

`price_fit` rewards sitting comfortably inside budget rather than at the
ceiling. `popularity` is `log1p(review_count) / log(500)`, capped at 1.0 —
the difference between 8 and 80 reviews matters far more than 400 vs 600.

Each result carries a `scores` breakdown. Do not remove it: it is what lets
the reply explain *why* a property was chosen, and what makes a bad ranking
debuggable.

### `router.py`

Gemini call returning intent, merged slots, and per-slot confidence. Contains
`decide_branch()` — the branch policy, in pure Python.

**This split is the most important design decision in the project.** The model
understands; the code decides. Because `decide_branch()` makes no API call,
routing accuracy is testable offline with no key and no quota spend. Do not
move branch logic into the prompt.

Branches: `out_of_scope`, `answer_directly`, `ask_one`, `recommend`.

Readiness rule for `recommend`: a confident `city` **plus at least one** of
budget, adults, check_in, vibe, required_amenities, policy_requirements.

`CONFIDENCE_FLOOR = 0.7`. Only slots at or above it reach the database filter.
Lower-confidence slots shape the reply so the user can correct them — a
confidently wrong filter returns wrong properties and the user never learns why.

### `tools.py`

The Unit 1 `Tool` class, `@tool` decorator, `tools_description()`, and
`run_agent()` — the Thought → Action → Observation loop, `MAX_STEPS = 4`.

Three tools: `search_properties`, `get_property_details`, `count_matches`.
Read-only by design — the agent cannot book, so it cannot mis-book.

---

## 5. Conventions to follow when changing this

**Where things go.** A new tunable number goes in `config.py`, never inline. A
new prompt goes in `llm/prompts.py`, never in the module that calls it. A new
shared type goes in `models.py`. If a change needs a number in two files, it
belongs in config.

**Nothing that calls an LLM may raise.** Every function in `llm/client.py`
returns `None` on failure, and every caller has a deterministic fallback. A
missing key, an exhausted quota or a network failure changes the wording of a
reply, never whether the user gets one.

**Branch policy stays out of the prompt.** `agent/policy.py` makes no API call.
This is what makes routing accuracy measurable offline. Moving any part of
`decide_branch()` into a prompt breaks the eval story.

**Nothing unvalidated reaches a query.** `agent/router.py` filters amenity and
policy codes against `config` lists after JSON parsing. A schema is a contract
with a model, not a guarantee.

**The reply may only reference facts it was given.** `agent/compose.py` passes
an explicit fact block to the model and the prompt forbids anything outside it.
An invented pool is the failure a guest notices at check-in.

**Blurbs stay consistent with columns.** If you add a field to
`data/generator.py` that describes character, the blurb vocabulary and the
numeric signals must come from the same archetype. Breaking this makes the
embedding noise and the eval meaningless.

**Comment the why, not the what.** `# hard filter before semantic search: a
guest who says "under 3000" means it` is useful. `# loop over properties` is
noise.

---

## 6. Eval sets

`data/eval/*.json`, versioned, so cases can be added without touching code.

- `retrieval_queries.json` — 15 cases, each a query plus the archetype expected
  in the top 5. Target Recall@5 ≥ 0.80.
- `routing_cases.json` — 22 cases, each an intent plus slots plus the branch
  that should fire. Target accuracy ≥ 0.95. Four are **trap cases**: genuine
  travel questions that must never return properties.

When adding a retrieval case, check the town actually has that archetype in
range. The suite already caught one query that no property could satisfy —
Tezpur has four properties and no business-district option.

---

## 7. Remaining work

In priority order:

1. **Real inventory.** A CSV of active properties would change
   `data/loader.py` only. Request is outstanding.
2. **Harder eval queries.** 15/15 means the set is too easy. Add ambiguous and
   near-miss cases; a Recall@5 below 1.0 is more informative than a perfect one.
3. **Wire `agent/tools.py` into `agent/loop.py`.** The Unit 1 `Tool` registry
   exists and the loop exists, but the loop calls `search` directly rather than
   dispatching through `TOOLS_BY_NAME`. Doing so makes the agent genuinely
   tool-driven rather than tool-shaped.
4. **Multi-turn slot decay.** Slots persist indefinitely; a user changing topic
   drags stale constraints forward.

---

## 8. Limitations — state these plainly in the README

Do not soften these. Naming a limitation yourself is worth more than a number
that gets questioned.

- **The 70 properties are synthetic.** A scoped request was made for a CSV of
  active properties with no guest data; it has not arrived. The generator
  produces structurally realistic Assam inventory, deliberately varied across
  price tier, archetype, location, and policy. Swapping in real records is a
  data-loading change only — no code changes downstream.
- **Recall@5 is measured against archetype labels, not real relevance
  judgements.** It answers "did the right *kind* of property surface", which is
  the strongest claim synthetic data supports.
- **No availability calendar.** One `price_per_night_inr` column and an
  `is_available` boolean. Date-by-date stock logic is real production
  complexity that teaches nothing about recommendation quality.
- **No booking, no auth, no payment.** Read-only by design.
- **SQLite and numpy, not Postgres and pgvector.** At 70 properties a vector
  index solves a problem that does not exist. `schema.sql` is the production
  target; migrate at roughly 10k rows.
- **The relaxation loop is one level deep** in `demo.py`. `tools.py` contains
  the full `MAX_STEPS = 4` version; wiring them together is remaining work.

---

## 9. Do not use

Each was rejected for a stated reason. If the agent reaches for one, it has
misread the spec.

| Rejected | Reason |
|---|---|
| LangChain / LangGraph / CrewAI | Would wrap the exact mechanism this project demonstrates understanding of |
| Pinecone / Chroma / FAISS | ANN trades exactness for speed at a scale 3 orders of magnitude away |
| Embedding APIs | A few hundred properties would exhaust a daily quota in one batch |
| Fine-tuning | Prompting plus retrieval covers this; prompting has not failed |
| Local LLM via Ollama | Structured-output reliability at 7B means debugging JSON, not building |
| React frontend | A day of work adding no design content |
| Postgres/Docker locally | Setup friction for a reviewer, not capability |
| Scraping live listings | Production data is not ours to take |

---

## 10. Acceptance — run all of these

```bash
pip install -e ".[dev]"
python -m hotel_recsys.data.generator     # 70 properties, every archetype >= 3
python -m hotel_recsys.agent.tools        # three Unit 1 tool descriptions
pytest                                    # 29 tests; Recall@5 and routing accuracy printed
printf 'hi\nwhen is the best time to see rhinos\nquiet place in Guwahati under 3000\ncan you write me a python script\n' | python -m hotel_recsys.cli --offline
```

Expected branches from that last command, in order: `answer_directly`,
`answer_directly`, `recommend`, `out_of_scope`.

Every command above must pass **with no API key set**. `python -m
hotel_recsys.cli` must additionally work when one is present.
