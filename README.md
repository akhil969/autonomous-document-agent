# Autonomous Document Agent

A small autonomous agent that takes a natural language request, plans its own
task list, executes each step, and produces a polished Word (`.docx`)
document as output — built for the 60-minute AI Engineer build challenge.

## Quick start

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Add a free Groq API key to .env (https://console.groq.com/keys)
# ...or just leave it blank: the agent will use its rule-based fallback
# instead of an LLM, and everything still works end to end.

uvicorn app.main:app --reload
```

Then either:

```bash
python test_client.py
```

or hit it directly:

```bash
curl -X POST http://127.0.0.1:8000/agent \
  -H "Content-Type: application/json" \
  -d @sample_requests/standard_request.json
```

Generated files land in `generated_docs/` and are downloadable via
`GET /download/{filename}`.

## Architecture

```
Client
  │  POST /agent {"request": "..."}
  ▼
FastAPI (app/main.py)
  │
  ├─▶ 1. VALIDATE   app/schemas.py::AgentRequest   (length guardrails)
  │
  ├─▶ 2. PLAN       app/planner.py::create_plan
  │        - LLM call (Groq, llama-3.3-70b) decides document type, title,
  │          its own task list, section outline, and assumptions
  │        - falls back to app/planner.py::_rule_based_plan if the LLM
  │          path fails (see "Engineering improvement" below)
  │
  ├─▶ 3. EXECUTE    app/executor.py::generate_content
  │        - second, separate LLM call writes full section content
  │          from the plan produced in step 2
  │        - falls back to app/executor.py::_rule_based_content likewise
  │
  ├─▶ 4. RENDER     app/docx_generator.py::build_docx
  │        - deterministic, non-LLM: python-docx builds title page,
  │          table of contents, styled headings, bullets, footer
  │
  ▼
Response: task list executed, assumptions made, doc metadata, download link
```

The plan/execute/render split matters: planning and content generation are
two distinct LLM calls (so the agent genuinely reasons in stages rather than
one prompt hallucinating a whole document), and rendering is kept out of the
LLM's hands entirely because formatting a `.docx` is a deterministic job a
model shouldn't be doing.

## Engineering improvement: Retry & Fallback Logic

**What I implemented:** `app/llm_client.py` wraps every LLM call with retry
(exponential backoff, up to 3 attempts) for transient failures — timeouts,
429s, 5xx, malformed JSON. If all retries are exhausted, or no API key is
configured at all, the agent transparently falls back to a **deterministic,
rule-based planner and content generator** instead of failing the request.
The response always reports which path was used (`"llm"` or
`"fallback_rule_based"`) for both planning and content generation, so this
is visible, not silently masked.

**Why I chose it:** this assignment explicitly requires a free/local LLM,
and free tiers are the most likely thing to break live on camera — rate
limits, cold starts, or a flaky network. An agent that just 500s the moment
Groq hiccups isn't demonstrating good engineering judgment. Retry/fallback
also happens to make the whole project demoable with **zero API credits and
zero network access** (`FORCE_FALLBACK=true` in `.env`), which felt like the
right thing to optimize for given the "free or locally runnable" spirit of
the assignment.

**How it improves the agent:** the `/agent` endpoint has a 100% success rate
regardless of LLM availability — it degrades from "high-quality generative
content" to "structurally correct, keyword-templated content" instead of
degrading to an error.

## Two test inputs

1. **Standard request** (`sample_requests/standard_request.json`): a clear
   ask for a project plan (DB migration), with timeline/resources/risks
   explicitly named. The agent produces a plan with essentially no
   assumptions needed.
2. **Complex/ambiguous request** (`sample_requests/complex_request.json`):
   deliberately vague ("cover the usual stuff"), missing pricing, and has a
   late-added, conflicting requirement (compliance) bolted on verbally. The
   agent has to pick a document type itself (proposal), invent reasonable
   mock pricing, and explicitly lists its assumptions in the response so a
   human can correct them before the document goes out the door.

## Debugging insight

The first version of `_extract_json` in `llm_client.py` called `json.loads()`
directly on the raw model output. It broke constantly, because the model
kept wrapping its JSON in ` ```json ... ``` ` fences even though the prompt
said not to, and sometimes added a one-line preamble like "Here's the plan:"
before the JSON. Root cause: `response_format: {"type": "json_object"}` on
Groq's endpoint reduces this but doesn't eliminate it, and I was trusting the
prompt instructions alone. Fix: strip markdown fences with a regex, then find
the outermost `{...}` block and parse only that substring — so stray prose
around valid JSON no longer breaks the whole pipeline.

## Tradeoff discussion: Autonomous Planning vs. Deterministic Workflows

The core tension in this build: the assignment wants **autonomous
planning** (the agent decides its own task list and structure per request),
but that same freedom is exactly what makes the LLM path unreliable enough
to need the fallback in the first place. I resolved this by making the
*fallback* deterministic (keyword-matched document types, fixed section
templates) while keeping the *primary* path fully autonomous. This gives
most runs genuine per-request reasoning, while guaranteeing a predictable,
always-correct floor when that reasoning path isn't available — at the cost
of the fallback output being noticeably more generic. A stricter, fully
deterministic workflow would be more predictable and cheaper to test, but it
wouldn't satisfy "the agent decides its own execution plan" for the
ambiguous test case, which is the part of the assignment this design was
built to demonstrate.

## Project structure

```
agent_project/
├── app/
│   ├── main.py            # FastAPI app, POST /agent, GET /download/{filename}
│   ├── config.py          # env-driven settings
│   ├── schemas.py          # Pydantic request/response/internal models
│   ├── llm_client.py       # retry + fallback wrapper around the Groq call
│   ├── planner.py          # step 1: task list, doc type, outline, assumptions
│   ├── executor.py         # step 2: full section content generation
│   └── docx_generator.py   # step 3: renders the final .docx (python-docx)
├── sample_requests/
│   ├── standard_request.json
│   └── complex_request.json
├── test_client.py          # hits both sample requests, saves resulting docs
├── requirements.txt
├── .env.example
└── README.md
```
