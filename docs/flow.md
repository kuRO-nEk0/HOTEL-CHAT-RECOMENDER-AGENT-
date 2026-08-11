# Chat-based hotel recommender — flow diagrams

Mermaid source for the design walkthrough. Renders natively on GitHub, Notion,
GitLab, and mermaid.live. Paste each block into the doc where it's referenced.

Every diagram starts with an `init` block that pins the theme to light fills
with dark text. Without it, a dark-mode renderer draws pale text on the pale
fills set by `style` and the labels vanish. Keep the init line if you copy a
diagram elsewhere.

Read them in this order: the agent loop is *what* it does, the pipeline is
*how a turn runs*, the build stages are *what's offline vs online*.

---

## 1. The agent loop (Unit 1 vocabulary)

Use this one first. It maps directly onto the course material, so it answers
"do you understand what an agent is" before it answers "what did you build".

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#F1EFE8','primaryTextColor':'#2C2C2A','primaryBorderColor':'#5F5E5A','lineColor':'#5F5E5A','textColor':'#2C2C2A','edgeLabelBackground':'#FFFFFF','fontSize':'14px'}}}%%
flowchart TD
    G["Guest message"] --> TH{"THOUGHT<br/>Router LLM"}

    TH -->|"no tool needed"| FA["FINAL ANSWER<br/>reply to guest"]
    TH -->|"tool needed"| AC["ACTION<br/>JSON tool call"]

    AC --> TL["search_properties<br/>get_property_details<br/>count_matches"]
    TL --> ST[("Property store<br/>filters + vectors")]
    ST --> OB["OBSERVATION<br/>ranked candidates"]

    OB --> CH{"Enough to answer?"}
    CH -->|"zero results<br/>relax a constraint"| AC
    CH -->|"yes"| FA
    FA --> G

    style TH fill:#EEEDFE,stroke:#534AB7,color:#26215C
    style AC fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style OB fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style FA fill:#EEEDFE,stroke:#534AB7,color:#26215C
    style ST fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style TL fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style G fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style CH fill:#FAEEDA,stroke:#854F0B,color:#412402
```

**Talking point:** the loop back from Observation to Action is the difference
between an agent and a pipeline. It fires when a search returns nothing — the
agent relaxes one constraint and retries rather than saying "no results".
`MAX_STEPS = 4` caps it, because a runaway loop is a runaway bill.

---

## 2. One turn, end to end

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#F1EFE8','primaryTextColor':'#2C2C2A','primaryBorderColor':'#5F5E5A','lineColor':'#5F5E5A','textColor':'#2C2C2A','edgeLabelBackground':'#FFFFFF','fontSize':'14px'}}}%%
flowchart TD
    A["Guest message"] --> B["Router LLM<br/>intent + slots + confidence"]
    B --> C{"decide_branch()<br/>pure Python, no API call"}

    C -->|"out of scope"| D["Decline politely"]
    C -->|"chitchat / planning"| E["Answer directly<br/>no retrieval"]
    C -->|"city only"| F["Ask ONE question"]
    C -->|"city + constraint"| G["Hard filter<br/>SQL WHERE"]

    G --> H["Semantic rank<br/>cosine over blurb vectors"]
    H --> I["Weighted rerank<br/>0.5 sem + 0.2 rating<br/>+ 0.2 price fit + 0.1 pop"]
    I --> J["Compose reply LLM<br/>top 3 with reasons"]

    D --> K["Reply"]
    E --> K
    F --> K
    J --> K

    style A fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style B fill:#EEEDFE,stroke:#534AB7,color:#26215C
    style C fill:#FAEEDA,stroke:#854F0B,color:#412402
    style D fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style E fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style F fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style G fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style H fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style I fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style J fill:#EEEDFE,stroke:#534AB7,color:#26215C
    style K fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
```

**Talking points:**

- Purple is an LLM call, teal is pure database, amber is pure Python. Two LLM
  calls per turn maximum, and only one branch of four touches the database.
- The branch decision is deliberately *not* in the prompt. Model understands,
  code decides. That's why routing accuracy can be evaluated offline with no
  API key and no quota spend.
- The LLM never ranks. It translates the request in and narrates the result
  out; the database decides the order. Handing 500 properties to a model is
  slow, non-deterministic, and it invents amenities.

---

## 3. Offline vs online

The distinction reviewers ask about most: what's precomputed, what runs per
request.

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#F1EFE8','primaryTextColor':'#2C2C2A','primaryBorderColor':'#5F5E5A','lineColor':'#5F5E5A','textColor':'#2C2C2A','edgeLabelBackground':'#FFFFFF','fontSize':'14px'}}}%%
flowchart LR
    subgraph OFF["OFFLINE — nightly batch"]
        P["Property records"] --> BL["Generate blurb<br/>one paragraph"]
        BL --> EM["Embed locally<br/>bge-small, 384d"]
        EM --> VS[("Vector store")]
        P --> SG["Derive signals<br/>ratings, distances,<br/>popularity"]
        SG --> DB[("Property DB")]
    end

    subgraph ON["ONLINE — per request"]
        Q["Guest message"] --> RT["Router"]
        RT --> QE["Embed vibe text"]
        QE --> SR["Filter + rank"]
        SR --> RP["Reply"]
    end

    VS -.-> SR
    DB -.-> SR

    style OFF fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    style ON fill:#E6F1FB,stroke:#185FA5,color:#042C53
    style P fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style BL fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style EM fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style SG fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style VS fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style DB fill:#FFFFFF,stroke:#5F5E5A,color:#2C2C2A
    style Q fill:#FFFFFF,stroke:#185FA5,color:#042C53
    style RT fill:#FFFFFF,stroke:#185FA5,color:#042C53
    style QE fill:#FFFFFF,stroke:#185FA5,color:#042C53
    style SR fill:#FFFFFF,stroke:#185FA5,color:#042C53
    style RP fill:#FFFFFF,stroke:#185FA5,color:#042C53
```

**Talking point:** embedding runs on a local sentence-transformers model, not
an API. Embedding a few hundred properties through a free-tier quota would
exhaust the daily limit in one batch, and blurbs only change when the source
record changes — hence the `source_hash` column that prevents regeneration.

---

## 4. The three-layer property model

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#F1EFE8','primaryTextColor':'#2C2C2A','primaryBorderColor':'#5F5E5A','lineColor':'#5F5E5A','textColor':'#2C2C2A','edgeLabelBackground':'#FFFFFF','fontSize':'14px'}}}%%
flowchart TD
    subgraph L1["LAYER 1 — hard constraints"]
        A1["city, price, occupancy,<br/>dates, amenities, policies"]
        A2["SQL WHERE clause<br/>guest said it, guest meant it"]
        A1 --> A2
    end

    subgraph L2["LAYER 2 — soft match"]
        B1["one synthesised blurb<br/>plus its embedding"]
        B2["cosine similarity<br/>quiet, walkable, good for parents"]
        B1 --> B2
    end

    subgraph L3["LAYER 3 — derived signals"]
        C1["rating, aspect scores,<br/>distances, popularity"]
        C2["rerank weights<br/>recomputed nightly"]
        C1 --> C2
    end

    L1 --> L2 --> L3 --> R["Top 3 to the guest"]

    style L1 fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    style L2 fill:#EEEDFE,stroke:#534AB7,color:#26215C
    style L3 fill:#FAECE7,stroke:#993C1D,color:#4A1B0C
    style A1 fill:#FFFFFF,stroke:#0F6E56,color:#04342C
    style A2 fill:#FFFFFF,stroke:#0F6E56,color:#04342C
    style B1 fill:#FFFFFF,stroke:#534AB7,color:#26215C
    style B2 fill:#FFFFFF,stroke:#534AB7,color:#26215C
    style C1 fill:#FFFFFF,stroke:#993C1D,color:#4A1B0C
    style C2 fill:#FFFFFF,stroke:#993C1D,color:#4A1B0C
    style R fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
```

**Talking point:** the split exists because a budget ceiling is a dealbreaker
and "peaceful" is a preference. Putting both through the same mechanism means
either the vector search ignores the budget, or the WHERE clause has no way to
express "peaceful". Also: the blurb must be generated from the same facts that
set the columns — a property scoring 2.1 on quietness whose blurb says
"peaceful retreat" makes the embedding noise and the eval meaningless.

---

## Notes for the walkthrough

Lead with what you cut and why — scope discipline reads as judgment, silence
reads as an unfinished prototype:

- SQLite + numpy instead of Postgres + pgvector. At 70 properties a vector
  index solves a problem that doesn't exist yet; pgvector is the production
  path from roughly 10k rows.
- No availability calendar, no booking, no auth. One price column.
- Synthetic seed data, clearly labelled. Real inventory is a data request,
  not a build task.

Close with the two numbers, not with the demo:

- **Recall@5** on 15 hand-written queries — does retrieval find the right
  properties.
- **Routing accuracy** on ~25 labelled turns — does it know when *not* to
  recommend. Include traps: "when's the best time to see rhinos" must not
  return hotels.

The second number is the one nobody else will have thought to measure.
