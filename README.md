# Hotel Chat Recommender

A conversational agent for travel in Assam, India, where hotel property
recommendation is **one capability among several** rather than the thing every
turn runs through.

```
you > quiet place in Guwahati under 3000 for my parents

  THOUGHT     intent=property_search  branch=recommend  (city plus at least one constraint)
  ACTION      search_properties({'city': 'Guwahati', 'budget_max_inr': 3000, 'vibe': 'quiet ...'})
  OBSERVATION 5 candidates

bot > Here are 3 that fit:
        Kalita Villa House — Chandmari, INR 1,400/night
          very quiet
```

---

## Problem

Recommend hotel properties from an open conversation rather than a search form.
The user is talking to the assistant about their trip; recommendations have to
emerge from that conversation at the right moment.

## Approach

**The LLM does query understanding and explanation. The database does retrieval
and ranking.**

Passing hundreds of properties into a prompt is slow, non-deterministic, and
invents amenities that do not exist. So the model translates the request in and
narrates the result out; a SQL-shaped filter and a weighted score decide the
order.

The harder problem is not ranking, it is **knowing when to recommend at all**.
Most turns are not searches. The system can fail three ways:

- **Too eager** — user asks about Bihu festival dates, gets five hotels. Reads
  as advertising, and people stop trusting it.
- **Too passive** — user says "three days near Kaziranga with my parents,
  mid-range" and the agent just chats pleasantly. The entire point, missed.
- **Too early** — recommends knowing only the city. Returns a generic list no
  better than browsing, and burns the first impression.

Hence a router that classifies every turn into one of four branches, and only
one of them touches the database.

## Property data design — three layers

The split exists because a budget ceiling is a **dealbreaker** and "peaceful" is
a **preference**. Put both through one mechanism and either the vector search
ignores the budget or the WHERE clause has no way to express "peaceful".

| Layer | Contents | Mechanism |
|---|---|---|
| 1 — Hard constraints | city, price, occupancy, availability, amenities, policies | SQL `WHERE` / exact filter |
| 2 — Semantic profile | one synthesised blurb per property, embedded | cosine similarity |
| 3 — Derived signals | rating, review count, quietness, distances, popularity | rerank weights |

**Invariant:** each property's blurb is generated from the same facts that set
its numeric columns. A property scoring 2.1 on quietness whose blurb says
"peaceful retreat" would make the embedding noise and the evaluation
meaningless.

Final score, with weights in `config.py`:

```
0.50 · semantic + 0.20 · (rating/5) + 0.20 · price_fit + 0.10 · popularity
```

`price_fit` rewards sitting comfortably inside budget rather than at the
ceiling — otherwise every result clusters at the maximum the user will tolerate
and reads as upselling.

## System design

Each turn: **route → decide → act → compose.**

| Branch | When | Touches DB |
|---|---|---|
| `out_of_scope` | not a travel question | no |
| `answer_directly` | chitchat, or planning with no destination settled | no |
| `ask_one` | no confident city, or city with nothing to rank on | no |
| `recommend` | confident city **plus** at least one discriminator | yes |

Two design decisions worth naming:

**Branch policy is plain Python, not prompt logic.** `decide_branch()` makes no
API call, so routing accuracy is testable offline with no key and no quota
spend, the rule is deterministic, and tuning the threshold costs nothing. If it
lived in the prompt you would be evaluating the model's mood.

**Inferred slots carry confidence.** "Anniversary trip" implies two adults; it
does not state it. Only slots at or above `CONFIDENCE_FLOOR` reach the filter.
Lower-confidence ones shape the reply so the user can correct them. A
confidently wrong filter returns wrong properties and the user never learns why.

**The relaxation loop** is what makes this an agent rather than a pipeline. An
empty result set is an Observation: the agent gives up one constraint, retries,
and says what it gave up — *"nothing under ₹2,000 with a pool, so I dropped the
pool requirement."* Capped at `MAX_AGENT_STEPS = 4`, because a runaway loop is a
runaway bill.

See [`docs/flow.md`](docs/flow.md) for diagrams.

## Running it

```bash
pip install -e ".[dev]"
python -m hotel_recsys.data.generator     # writes data/properties.json
python -m hotel_recsys.cli --offline      # no API key, no network
```

For the LLM router and LLM-composed replies:

```bash
pip install -e ".[llm,embeddings]"
cp .env.example .env                      # add your GEMINI_API_KEY
python -m hotel_recsys.cli
```

**Offline mode is a first-class feature, not a workaround.** A live demo must
not depend on a free-tier quota that may have rate-limited five minutes
earlier. Retrieval and ranking are identical in both modes — only understanding
and wording degrade. The same applies to embeddings: if
`sentence-transformers` is unavailable, a bag-of-words backend takes over
automatically.

## Evaluation

```bash
pytest
```

Two numbers, measuring different things. Both run with no API key.

| Metric | What it measures | Current |
|---|---|---|
| Recall@5 | does retrieval surface the right kind of property | 22/25 |
| Routing accuracy | does it know when **not** to recommend | 22/22 |

Routing accuracy is the one that matters more. It includes four trap cases —
genuine travel questions like *"when is the best time to see rhinos"* that must
not return properties.

Eval sets live in `data/eval/` as JSON so cases can be added without touching
code.

### Eval Revision History

The evaluation was revised twice after initial implementation:
1. **Query string leakage:** The original evaluation passed cleanly, but inspection revealed the `vibe` strings were leaking near-verbatim vocabulary from the data generator into the embedding query. The test was rewritten to evaluate against the raw, user-provided phrasing, immediately exposing semantic ambiguity.
2. **Trivial ranking in thin towns:** Eight original cases were in towns with 5 or fewer properties. With a limit of 5, the search returned every property in the town, meaning those cases passed regardless of ranking quality. The generator counts were updated to guarantee every town has at least `2 * K` properties, and a test now enforces this constraint.

Anyone can produce a perfect number. The 22/25 score (88%) reflects distrusting the initial 100% and actively making the test harder: queries now use raw phrasing, and every search happens in a town large enough for ranking to actually matter.

## Unit 1 mapping

| Course concept | Implementation |
|---|---|
| The Brain (LLM) | `agent/router.py` |
| The Body (Tools) | `agent/tools.py` — `Tool` class and `@tool` decorator |
| Thought | router output + `agent/policy.py` |
| Action | tool dispatch with JSON arguments |
| Observation | tool return, appended to the transcript |
| Stop and parse | `response_mime_type` + `response_schema` |
| JSON Agent | the action is specified in JSON |
| Encoder vs decoder | bge-small embeds; Gemini generates |

Full mapping in [`docs/unit1_concept_mapping.pdf`](docs/unit1_concept_mapping.pdf).

## Structure

```
src/hotel_recsys/
├── config.py            every tunable number, in one place
├── models.py            Slots, SearchResult, Branch, Intent
├── cli.py               interactive demo
├── data/                generator + loader
├── retrieval/           filters, embeddings, ranking, search
├── agent/               router, policy, tools, loop, compose
└── llm/                 client (cache + backoff), prompts
```

`db/schema.sql` is the production Postgres + pgvector target, not executed by
the demo.

## Status and limitations

Stated plainly — a limitation named is worth more than a number that gets
questioned.

- **The 70 properties are synthetic.** A scoped request was made for a CSV of
  active properties with no guest data; it has not arrived. The generator
  produces structurally realistic Assam inventory, deliberately varied across
  price tier, archetype, location and policy. Swapping in real records changes
  `data/loader.py` only.
- **Recall@5 is measured against archetype labels, not real relevance
  judgements.** It answers "did the right *kind* of property surface", which is
  the strongest claim synthetic data supports.
- **Coverage is thin for specific archetypes in smaller towns.** While the generator now ensures every town has at least 10 properties to make ranking meaningful, guaranteeing coverage for every niche archetype remains artificial. Real inventory fixes this.
- **No availability calendar.** One price column and an availability boolean.
  Date-by-date stock logic is production complexity that teaches nothing about
  recommendation quality.
- **No booking, no auth, no payment.** Read-only by design — the agent cannot
  book, so it cannot mis-book.
- **SQLite-shaped data and numpy, not Postgres and pgvector.** At 70 properties
  a vector index solves a problem that does not exist. Migrate around 10k rows.
- **The keyword router is deliberately crude.** It cannot infer that
  "anniversary" implies two adults. That is what the LLM router is for; the
  keyword one exists so the demo never depends on a quota.
