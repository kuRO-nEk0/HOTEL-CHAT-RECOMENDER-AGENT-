# Tech stack — layer by layer

Every choice below is tied to a specific build step and a specific file. The
rejected alternative is listed because in a design review the question is
rarely "why this" — it's "why not that".

Build steps referenced throughout:

| Step | What | Status |
|---|---|---|
| 1 | Seed data | done — `seed_data.py` → `properties.json` |
| 2 | Schema + loader | done — `schema.sql` (production shape) |
| 3 | Embed + retrieve | next — `retrieval.py` |
| 4 | Router | done — `router.py`, `tools.py` |
| 5 | Reply composition | pending |
| 6 | Eval | partial — routing cases in `router.py` |

---

## 1. Language — Python 3.11+

**Used in:** everything.

**Why:** `sentence-transformers`, `numpy`, and the Gemini SDK are all
first-class in Python and awkward or absent elsewhere. 3.11 specifically for
`X | None` type syntax without a `__future__` import, and for the performance
improvement on the tight loops in similarity scoring.

**Rejected — Node/TypeScript:** the embedding story is much worse. You'd be
calling an embedding API instead of running a model locally, which reintroduces
the quota problem this design specifically avoids.

---

## 2. Seed data — deterministic generator, not a static file

**Used in:** step 1, `seed_data.py`.

**Why a generator rather than 50 hand-written records:** the properties need to
*discriminate*. If every property is a mid-range hotel with wifi and parking,
every ranking looks equally good and the eval number means nothing. The
generator varies deliberately along five axes — price tier, archetype,
location, policies, derived signals — and a fixed seed (`SEED = 47`) means the
data is reproducible, so an eval set written today is still valid next week.

**The invariant that matters:** the blurb is assembled from the same archetype
that sets the numeric columns. A property scoring 2.1 on quietness whose blurb
says "peaceful retreat" turns the embedding into noise and makes Recall@5
meaningless.

**Rejected — scraping real listings:** production data isn't ours to take. Real
inventory is a data request to the team, not a build task.

---

## 3. Storage — SQLite (stdlib) for the demo

**Used in:** step 2 loader, step 3 retrieval.

**Why:** zero setup, single file, commits to the repo so anyone can clone and
run. At 50 rows the query planner is irrelevant; what matters is that the hard
filter is expressed as real SQL, because that's the part that migrates
unchanged.

**Why `schema.sql` targets Postgres anyway:** the production schema is written
against Postgres + pgvector + PostGIS, and included in the doc, so the design
isn't mistaken for the prototype. SQLite is the *execution* choice; Postgres is
the *design* target.

**Rejected — Postgres locally:** a Docker dependency for something that runs
fine in a file. It's setup friction for the reviewer, not capability.

**Migration trigger:** roughly 10k properties, or the moment concurrent writes
appear.

---

## 4. Embedding model — `bge-small-en-v1.5` via `sentence-transformers`

**Used in:** step 3, offline blurb embedding + per-request vibe embedding.

**Why this model:** 384 dimensions, ~130MB, strong on short-text semantic
similarity, runs on CPU in well under a second per batch. The dimension count
matches `vector(384)` in `schema.sql`, so the demo and production schemas agree.

**Why local rather than an embedding API:** embedding a few hundred properties
through a free-tier quota would exhaust the daily request limit in a single
batch, before the agent has answered one message. Local embedding also means
step 3 is fully testable with no API key, which is why it's sequenced before
any LLM work.

**Rejected — `all-MiniLM-L6-v2`:** also 384d and slightly faster, but weaker on
retrieval benchmarks. Drop-in swap if speed ever matters.

**Rejected — OpenAI/Gemini embedding endpoints:** cost and quota, for no
quality gain at this text length.

---

## 5. Similarity search — `numpy` dot product

**Used in:** step 3.

**Why:** after the hard filter, the candidate set is at most a few dozen rows.
Cosine similarity over a 50×384 matrix is one line and returns in microseconds.
Normalise the vectors once at load time and similarity is a plain dot product.

**Rejected — FAISS / Chroma / Pinecone:** an approximate-nearest-neighbour
index trades exactness for speed at scale. At this size it's slower once you
count index construction, and it adds a dependency that hides what's actually
happening — which is the opposite of what a design review wants to see.

**Migration trigger:** pgvector with an HNSW index, at the same ~10k row point
as the database migration. Already written into `schema.sql`.

---

## 6. LLM provider — Gemini, Flash-Lite tier

**Used in:** step 4 (router), step 5 (reply composition).

**Why Gemini:** a genuine no-credit-card free tier, which is the stated
constraint for this project. Structured output via `response_schema` is
first-class rather than bolted on.

**Why Flash-Lite specifically for the router:** slot extraction and intent
classification are classification tasks. They don't need a reasoning model, and
Flash-Lite carries the highest requests-per-day allowance of the free models —
which matters because the router fires on *every* turn while reply composition
fires on maybe one in three.

**Why the reply composition call can use the larger Flash model:** it's the only
output the guest reads, it runs less often, and prose quality is the one place
model size is visible.

**Verify quotas before relying on them.** The free-tier limits and the model IDs
have both changed more than once; check the current numbers in AI Studio for
your own project rather than trusting any figure written down here.

**Rejected — running a local LLM (Llama/Mistral via Ollama):** no API cost, but
the structured-output reliability at 7B is poor enough that you'd spend the
project debugging malformed JSON instead of building the recommender.

---

## 7. Structured output — `response_mime_type` + `response_schema`

**Used in:** step 4, `router.py`.

**Why:** this is the Unit 1 **stop and parse** approach, implemented properly.
The model emits JSON conforming to a declared schema; an external parser reads
it. No regex over prose, no "please respond only in JSON" and hoping.

**Belt and braces:** `router.py` still filters amenity and policy codes against
the allowed lists after parsing. A schema violation must never reach a SQL
query — a schema is a contract with a model, not a guarantee.

**Rejected — function calling / tool-use API:** equivalent for this purpose, and
the JSON-schema route makes the Unit 1 mapping more legible in the code.

---

## 8. Branch policy — plain Python, no LLM

**Used in:** step 4, `decide_branch()` in `router.py`.

**Why this is the most important choice in the stack:** the model understands,
the code decides. `decide_branch()` makes no API call, so:

- routing accuracy can be evaluated offline, with no key and no quota spend
- the rule is deterministic and unit-testable
- tuning the readiness threshold costs nothing
- when the agent goes quiet on a turn it should have acted on, the logged
  `reason` string explains it in one line without replaying the call

If the branch rule lived inside the prompt, you'd be evaluating the model's
mood rather than your own logic.

---

## 9. Slot confidence — dataclass with a per-slot score

**Used in:** step 4, `Slots.filterable()`.

**Why:** inferred slots and stated slots are not the same thing. "Anniversary
trip" implies two adults; it doesn't state it. High-confidence slots reach the
`WHERE` clause; low-confidence ones shape the reply so the agent can say "I've
assumed just the two of you" and be corrected.

A confidently wrong filter returns wrong properties and the guest never learns
why. `CONFIDENCE_FLOOR = 0.7` is a starting point to tune against the eval set,
not a derived number.

---

## 10. Agent loop — a `for` loop with `MAX_STEPS = 4`

**Used in:** `run_agent()` in `tools.py`.

**Why hand-rolled:** the loop *is* the Unit 1 material — Thought → Action →
Observation, running until the objective is met. It exists for one concrete
purpose: an empty result set is an Observation, and the right response is to
relax a constraint and retry, then tell the guest what was relaxed.

**Why the step cap:** a runaway loop is a runaway bill, and on a free tier it's
a burned daily quota.

**Rejected — LangChain / LangGraph / CrewAI:** they'd wrap exactly the mechanism
this project is meant to demonstrate understanding of. When asked how tool
calling works, "the framework handles it" is not an answer. The `Tool` class and
`@tool` decorator in `tools.py` are about 40 lines total.

---

## 11. Configuration — `python-dotenv`

**Used in:** all API-calling modules.

**Why:** keeps the key in `.env`, out of the repo, `.env.example` checked in so
the setup is documented. Minimal, and it prevents the one mistake that's
genuinely embarrassing in a code review.

---

## 12. Response caching + backoff — `functools.lru_cache` and manual retry

**Used in:** step 4 onward, wrapping the Gemini client.

**Why on day one, not later:** tuning the router prompt means re-running the
same handful of test turns dozens of times. Uncached, that's the daily quota
gone by mid-afternoon. Cache keyed on a hash of message plus prior slots;
exponential backoff (1s, 2s, 4s, 8s) on HTTP 429.

**Note the two failure modes are different:** a per-minute limit clears after a
short wait; a daily limit does not clear until reset. Distinguish them in the
error handler or you'll sit retrying against a wall.

---

## 13. Interface — CLI first, Streamlit only if time allows

**Used in:** step 4 onward.

**Why CLI first:** it proves the logic without a UI hiding anything, and the
transcript prints inline — Thought, Action, Observation, visible per turn.
That transcript is the demo. A polished UI over an agent nobody can inspect is
worse than a terminal that shows its reasoning.

**Streamlit if there's time:** roughly 30 lines for a chat interface, and it
makes the demo watchable by people who won't read a terminal.

**Rejected — React frontend:** a day of work that adds no design content. The
production answer is a widget inside the existing frontend, which is a separate
piece of work.

---

## 14. Testing and eval — `pytest`

**Used in:** step 6.

**Two numbers, and they measure different things:**

- **Recall@5** on ~15 hand-written queries — does retrieval surface the right
  properties. Tests step 3, needs no API key.
- **Routing accuracy** on ~25 labelled turns — does it know when *not* to
  recommend. Tests step 4, needs no API key because `decide_branch()` is pure.

Include trap cases: "when's the best time to see rhinos" is a genuine travel
question that must **not** return properties. The routing number is the one
that shows judgment about restraint, and it's the one most likely to be
uncontested in a review because nobody else will have measured it.

---

## Full dependency list

```
google-genai            # LLM calls, structured output
sentence-transformers   # local embeddings
numpy                   # cosine similarity
python-dotenv           # config
pytest                  # eval harness
streamlit               # optional UI
```

Six packages. SQLite, `dataclasses`, `json`, `inspect`, and `functools` are
stdlib. Pin exact versions once it runs end to end.

---

## Production stack, for the migration slide

| Demo | Production | Trigger |
|---|---|---|
| SQLite | Postgres + pgvector + PostGIS (Supabase) | ~10k properties |
| numpy cosine | pgvector HNSW index | same |
| in-memory slots | Redis, TTL per session | multi-instance deploy |
| CLI / Streamlit | FastAPI + SSE streaming, React widget | first real users |
| local embedding script | batch job with `source_hash` change detection | continuous inventory |

The migration is a `search()` implementation swap and nothing else, because
retrieval already sits behind a function boundary. Worth saying out loud — it's
the difference between a prototype and a prototype with a path.
