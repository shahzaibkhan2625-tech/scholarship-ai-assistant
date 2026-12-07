# Scholarship AI Assistant — Master Blueprint v1.11

**Status:** Implementation-ready · **Audience:** Claude Code sessions + human developers · **Build method:** Spec-Driven, phase- and session-independent

**v1.1 change theme:** controlled, multi-source, evidence-backed discovery. Adds a governed **Source Registry**, a **multi-source Discovery + Coverage Engine**, a full **data-quality/verification pipeline**, **failure/retry** policy, **continuous monitoring** (future), and **structured response schemas** — **without adding any new agent**. See §29–§35.

**v1.2 change theme (final requirements refinement):** makes product boundaries fully explicit — a **comprehensive scholarship schema with per-field value-status**, a **constraint-typed living profile** (hard / soft / exclusion / missing), **per-capability I/O contracts** for every button (§5.1), an expanded **application material model** (§17), a high-level **future submission architecture** (§37), and **crystal-clear MVP/Post-MVP/Production/Future labels** for every capability (§36). No architecture redesign; no new agents. See §38 for the full change list + consistency audit.

**v1.3 change theme:** Matching upgraded from rule-based service to a **guardrailed agent** — hard constraints remain rule-locked; the agent reasons over soft/fuzzy criteria only. Agent count 4 → **5**. See §7.5 and §38 (v1.3 changelog).

**v1.4 change theme:** adds a **Development Execution Model** (§39–§42) for the Manager (Chat UI) ↔ Worker (CLI) workflow — a **Workstream** layer as the fresh-session boundary, a **context ladder** so no session re-loads the whole blueprint, and concrete **Workstream Brief + Completion Summary** handoff templates. Process only; no architecture change; still 5 agents. See §43 (v1.4 changelog).

**v1.5 change theme:** closes the **Manager → new-Manager-session** continuity gap. Defines a third, distinct handoff artifact — the **Manager Handoff Packet** (planning state carried between Chat UI Manager sessions) — kept separate from the Worker's Completion Summary and the Worker's Workstream Brief. See §42 and §44 (v1.5 changelog).

**v1.7 change theme (2026-10-25):** records the decisions taken **after Phase 5 shipped** that the v1.6 text did not cover, without redesigning the architecture or adding any agent. A **gap analysis** (`docs/blueprint-gap-analysis.md`) compared this blueprint and the PRD with the built system and found the main gaps: stored records carry little matchable data, monitoring alone exceeds the free LLM quota, source coverage is thin, and "verified" claimed more than was known. Decisions: stay on the **free LLM tier** until feature 006 (ADR-0012); **pull large-scale source expansion forward** from Phase 6 and build in the order **003 → 004 → 006 → 005 → 007 → 008/009** (ADR-0012); **restrict source approval to operators** (ADR-0012); **"verified" means confirmed on the scholarship's own official page** with deadline and eligibility, and listing-only records get a weaker **`listed`** status (ADR-0013); a **central LLM budget** with priority classes, unchanged-page skip, per-source cadence, and provider failures kept out of source health (ADR-0014, feature 003); **country names and aliases** in matching (feature 005); a temporary **360-minute monitoring interval** until feature 003 ships. See §22 (post-Phase-5 roadmap) and §46 (v1.7 changelog).

**v1.8 change theme (2026-10-27):** records the outcome of a **full-project audit** (`docs/full-project-audit.md`, merged 2026-10-26) that compared every section of this blueprint and the PRD with the code, and the owner decisions taken on it. The audit found that the **five agents were built as plain functions without the OpenAI Agents SDK**, that **MCP** and **LangGraph checkpoints / human-in-the-loop pauses** were never built, and that several **§19 security controls** are missing. v1.8 adds two feature folders — **010 security hardening (runs first)** and **011 agent layer (all five agents on the OpenAI Agents SDK, after 005)** — amends the build order (**ADR-0015**), adds three process rules (entry-point rule, deviation stop rule, pre-flight; §23), and records how session handoff actually works (§42). **No agent is added or removed (still 5); no requirement is removed; nothing is deleted.** See §47.

**v1.9 change theme (2026-11-21):** records the delivery of **feature 010 (security hardening)** — merged to `main` on 2026-11-02, deployed to the cloud VM on 2026-11-20, all eight post-deploy checks passed on 2026-11-21 — and the five decisions taken while specifying and deploying it (010 spec D-1…D-5, **ADR-0016**): the user-URL address check now covers **every redirect hop**, which **supersedes** the redirect residual risk accepted in ADR-0010/0011; the operator-only set is **six capabilities**, the owner is the **only operator**, and operator status is set **only by a server command**; **granting operator status is audited**; **Gmail (App Password)** is the mail provider; and on Neon the app-role password is set with **`ALTER ROLE … WITH PASSWORD` sent over stdin**, because Neon rejects the pre-hashed password that psql's `\password` sends. It also records the hosting that was already in use but never written down. **No agent is added or removed (still 5); no requirement is removed; nothing is deleted.** See §48.

**v1.10 change theme (2026-11-30):** records the delivery of **feature 003 (LLM quota governance and cheap monitoring)** — merged to `main` on 2026-11-28 (`50ff75e`; CI #154, 1994 tests passed), deployed to the cloud VM on 2026-11-29, 11 of 13 post-deploy checks passed (checks 7 and 13 MANUAL, confirmed by hand), and two dated deviations recorded while specifying it (**ADR-0014** amendments D-1, D-2): the `source_rules set` operator command is now an audited action, and the temporary-unavailable answer (HTTP 503 + retry time) covers any provider failure on a user-facing route, not only an exhausted allowance. Every LLM call in production now passes through one governed budget; an unchanged monitored page costs no LLM request. Owner follow-ups remain open: enabling the deterministic extraction rules and the monitoring-interval decision. **No agent is added or removed (still 5); no requirement is removed; nothing is deleted.** See §49.

**v1.11 change theme (2026-12-07):** records the delivery of **feature 004 (trustworthy scholarship records)** — built in five batches, each run in full independently of the developer before it reached the feature branch; deployed to the cloud VM on 2026-12-06 21:19 UTC with the new one-command deploy script (`scripts/deploy/deploy.ps1`, `56394ec`): all ten deploy steps passed and every automated post-deploy check passed (16 of 19; checks 7, 13 and 19 are manual); `main` fast-forwarded to the close-out commit `4492f80` on 2026-12-07. **`verified` now means what ADR-0013 says:** one writer promotes a record only after its own official page was found through a listing link inside the registry domain, fetched, and a deadline and at least one eligibility requirement were grounded by verbatim quotes (**ADR-0017**); listing-only records are **`listed`** (production right after the migration: 56 listed, 1 unverified, 0 verified). `country` means the **host / study country** (R-4). Duplicates merge by one shared name key; Qdrant chunks are replaced by a generation token and carry metadata; a record is indexed when its own page is confirmed (D-2). Decisions recorded: D-1, D-2, R-1…R-4 and three deviations found in production. **No agent is added or removed (still 5); no requirement is removed; nothing is deleted.** See §50.

**v1.6 change theme:** integrates 5 production-grade concepts **without adding any new agent**. *Consolidations:* names the **Agent Loop & Human Gates** pattern (§7.0) and the **Harness** model+constraints+verification frame (§9.1). *New:* **Evals & the Checker** — scored grading with a CI score-regression gate, established early (§25.1, §22 Phase 0/1). *Timing:* a **minimal deployable cloud runtime** lands at end of Phase 2, not Phase 5 (§22, §21). *Excluded:* the **FDE (Forward Deployed Engineer)** positioning material is **positioning, not architecture** — it lives in a separate README/positioning doc, not this blueprint. See §45 (v1.6 changelog).

> **Positioning note (non-architectural):** the **FDE (Forward Deployed Engineer)** positioning material is intentionally **kept out of this technical blueprint** and belongs in a separate README / positioning document. ⚠️ NOT YET DEFINED — needs decision (that positioning doc is not yet written).

---

## 1. Executive Summary

**What we're building.** An AI scholarship research-and-application platform that discovers opportunities, understands a structured user profile, matches scholarships with an *explainable* verdict, researches official sources to answer grounded questions, and prepares application materials (CV, SOP, checklist) — culminating in an approval-gated application case.

**Two objectives, equal weight.**
1. A **working personal tool** for the owner's real scholarship search (single-user MVP, real use — not a throwaway).
2. A **resume-grade demonstration** of Agentic AI engineering: agents where reasoning is required, workflows/services/tools everywhere else.

**Evolution path (no rewrite).** Personal MVP → Production Application → Multi-user SaaS. The architecture makes this path real; it does **not** pull SaaS complexity into the MVP.

**Scope.** Bachelor's, Master's, **and** PhD from day one. Naming and schema stay generic enough to later absorb fellowships, grants, internships, and admissions.

**The disciplined core decision.** Exactly **5 agents** exist (Main Orchestrator, Research/Q&A, Discovery, Application/Submission, Matching). Document processing, CV/SOP generation, application planning, and profile management are deliberately **not** agents — they are deterministic workflows and services with LLM tools for the fuzzy parts. The Matching Agent is **guardrailed**: hard constraints stay rule-locked (§7.5). The Architecture Decision Matrix (§9) enforces this.

**Dual-mode application handling.** The Application/Submission Agent works **step-by-step, asking for missing details and getting explicit approval at each gate** (the agentic mode). The *same* underlying primitives (workflows / services / tools / MCP) are also exposed as **plain buttons** so a user who doesn't want an agent can drive each step manually. One set of logic, two ways to trigger it — this is what makes the platform genuinely agentic *and* deterministic without duplicating code.

**Controlled coverage principle (v1.1).** Discovery does **not** trust one LLM, one search engine, one API, or one aggregator to know every scholarship. Instead a **human-governed Source Registry** defines trusted sources and rules; the Discovery Agent retrieves across **multiple approved channels** at runtime; every important fact is **verified against the official source** with preserved provenance. The goal is **maximum *practical* global coverage — measurable, not mathematically guaranteed.** The system never claims "no scholarship missed"; it exposes *what it has covered* and *where the gaps are*.

---

## 2. Product Scope — MVP vs Production vs SaaS

| Capability | MVP (personal, built first) | Production (hardening) | SaaS (multi-user) |
|---|---|---|---|
| Auth | Signup/Login/Logout, JWT, single user | Refresh tokens, password reset, rate limits | OAuth/social, orgs, RBAC |
| Profile | Structured CRUD + CV-import parser | Validation, versioning | Per-tenant isolation guarantees |
| URL Match | Full flow, explainable result | Caching, retry/backoff | Shared scholarship cache |
| Q&A | Grounded, RAG + live fetch | Answer caching, feedback loop | Quotas per plan |
| Source Registry | Minimal governed registry (seed set, manual approval) | Larger registry, semi-auto validation | Registry admin UI, per-tenant sources |
| Discovery | **Multi-source** (registry-driven: APIs + official + approved search) + rank | More connectors/countries | Fair-use throttling |
| Verification & provenance | Official-source verify + evidence on records | Conflict resolution at scale | Audit exports |
| Coverage engine | Basic per-country/source counts + gaps | Coverage analytics dashboard | Tenant coverage views |
| Source monitoring | **Excluded** (design only) | Scheduled monitoring + alerts | Notifications service |
| Controlled source expansion | Candidate flagging (manual approve) | Semi-automated validation | Governance workflow |
| Documents | Upload, parse, associate | Virus scan, format checks | Object storage + encryption |
| CV / SOP | Generate from real data | Template library, export polish | Usage metering |
| Planner / Tracker | Plan + checklist + readiness | Reminders, deadline alerts | Notifications service |
| App mode (agent + buttons) | Agent orchestrates prepare→review, or manual buttons | Richer step guidance | Team review flows |
| Submission | **Design + approval-gated prep** (no live submit) | Prepare + review, no auto-submit | Approval-gated **assisted live submit** |
| Infra | docker-compose (backend); PostgreSQL via **Neon** + **Qdrant Cloud** (managed from day one, not local containers); local FS for uploads | Observability, backups | Managed DB, autoscale, billing |

**Deliberately excluded from MVP:** actual *live* submission to external portals, **scheduled source monitoring + notifications**, coverage analytics dashboards, semi-automated source validation, multi-tenancy enforcement, billing, reranker (optional flag only), and any microservice split. The Application/Submission **Agent orchestration (prepare + review + approval gates)** and a **minimal governed Source Registry with multi-source discovery + verification** *are* designed and built in MVP; only their production-scale/automation layers are deferred.

---

## 3. Core User Journeys

**Narrative (the target experience):** *"Here is my profile — find scholarships that match me."* → results. *"Tell me everything about this one."* → researched. *"Does it allow my spouse? Does it require GRE?"* → grounded from official sources. *"Match my profile against it."* → explainable verdict + gaps. *"Create the application plan / What documents do you need?"* → checklist. Upload docs → CV + SOP generated from real data → readiness assessment. Submission stays behind explicit approval, far future.

### 3.1 Discovery flow  *(v1.1 — registry-driven, multi-source, verified)*
```
User (NL request + profile)
   │
   ▼
React UI ──► FastAPI ──► Main Agent ──hands off──► Discovery Agent
                                                       │
                          reads ┌────────────── Source Registry (governed) ──────────────┐
                                │   approved sources + rules + reliability + coverage      │
                                └──────────────────────┬───────────────────────────────────┘
                                                       ▼  builds multi-strategy query plan
                          ┌───────────────┬────────────┴────────────┬───────────────┐
                          ▼               ▼                          ▼               ▼
                  Scholarship APIs   Official sources         Approved search   (approved) aggregators
                  (approved)         (gov / univ / provider)  tools             = discovery signal only
                          └───────────────┴────────────┬────────────┴───────────────┘
                                                       ▼
                                              CANDIDATE POOL  (+ source_fetch_log: ok/fail/retry)
                                                       ▼
     DATA-QUALITY PIPELINE:  EXTRACT → NORMALIZE → CLASSIFY → DEDUPLICATE → VERIFY(official) → STORE → INDEX → MATCH
                                                       │ provenance preserved at every step
                                                       ▼
              Store: PostgreSQL (structured facts + provenance) + Qdrant (knowledge vectors)
                                                       ▼
              Matching Service (profile × requirements, explainable)  →  Ranking (deterministic)
                                                       ▼
              Results (+ coverage summary: sources checked / failed / gaps) ──► UI ──► User
```
*Third-party APIs/aggregators are **discovery signals**; the **official source is the final authority** (§32). Failed fetches are logged and retried, never silently treated as "no scholarship" (§33).*

### 3.2 Scholarship URL Matching flow  *(LangGraph workflow, not an agent)*
```
User provides URL ──► FastAPI ──► URLMatch Workflow (LangGraph)
   │
   ├─ node: fetch (MCP/web tool)  ──► raw page/PDF
   ├─ node: extract (LLM structured-output tool) ──► requirements JSON
   ├─ node: normalize (service) ──► canonical Requirement model
   ├─ node: load profile (service) ──► Profile model
   ├─ node: match (Matching service) ──► verdict + criteria breakdown
   ├─ node: gaps (service) ──► missing info / missing docs
   └─ node: attribute (service) ──► source URL + retrieval date
        │
        ▼
   Explainable Result (verdict, matched/failed/unknown, docs, actions)
```

### 3.3 Application preparation flow
```
Scholarship (matched)
   ▼ Requirements → Eligibility (from §17)
   ▼ Application Planner (workflow) → Tasks + Checklist
   ▼ Required Documents identified
   ▼ User uploads docs → Document Workflow (parse/associate/check)
   ▼ Missing items flagged (e.g., character certificate)
   ▼ CV Generation workflow  ─┐
   ▼ SOP/Motivation workflow  ─┤ grounded in real profile only
   ▼ Other written materials  ─┘
   ▼ Case compiled → Readiness Assessment
   ▼ Review → [FUTURE] User Approval → Submit
```

---

## 4. System Architecture Overview

```
┌──────────────────────────── FRONTEND (React + TypeScript) ───────────────────────────┐
│  Auth · Dashboard · Profile · Find · Match-Profile · Match-URL · Q&A · Planner ·      │
│  Documents · CV · SOP · Application Assistant · Tracker      (each = dedicated entry)  │
└───────────────────────────────────────┬───────────────────────────────────────────────┘
                                         │ REST/JSON (OpenAPI contract)
┌────────────────────────────────────── FastAPI BACKEND (modular monolith) ─────────────┐
│  api/ (routers)  →  orchestration/ (Main Agent)  →  agents/ · workflows/ · services/   │
│                                                                                        │
│  agents/       Main · Research-QA · Discovery · Application/Submission · Matching (OpenAI Agents SDK) │
│  workflows/    url_match · doc_pipeline · cv_gen · sop_gen · app_plan · submit_prep ·    │
│                ingestion(data-quality) · source_validate · source_monitor* (LangGraph)   │
│  services/     profile · normalize · classify · dedup · ranking · auth ·                │
│                source_registry · coverage · verification · conflict_resolution  (Python) │
│  tools/        api_connector · official_fetch · search · web_fetch · pdf_parse ·         │
│                extract · classify · embed   (LangChain + MCP; registry-governed)         │
│  rag/          loaders · chunk · embed · retrieve · rerank · grounding-check             │
│  data/         repositories (Postgres) · vectors (Qdrant) · files (object store)         │
└──────────┬───────────────────────┬────────────────────────┬───────────────────────────┘
           ▼                       ▼                        ▼
   PostgreSQL (structured +   Qdrant (semantic)     File/Object storage (user docs)
   registry + logs + prov.)        │
           │                       │
           └──── MCP + approved connectors (registry-governed: official / gov / univ / API / search) ──── External web
```
*`source_monitor` is designed now, built in a later phase (§22).*

**Walkthrough.** Every request enters FastAPI routers → the **Main Agent** parses intent and dispatches to exactly one of: a specialized agent (Research/Q&A, Discovery, Application/Submission, Matching), a LangGraph workflow, or a service. **Discovery is registry-driven:** the Discovery Agent reads the governed **Source Registry**, builds a multi-strategy query plan, and retrieves across approved connectors; results pass through the **data-quality pipeline** (extract→normalize→classify→dedup→**verify against official source**→store→index→match) with **provenance preserved**. Matching runs as a **guardrailed agent** (§7.5) with hard constraints pre-computed deterministically. Structured facts + provenance persist to Postgres; knowledge chunks to Qdrant; raw uploads to file storage. The Main Agent composes the final, **schema-structured** response.

---

## 5. Frontend Architecture (React + TypeScript)

**Why React+TS, not Streamlit:** the UI must survive the move to SaaS unchanged in foundation — rebuilding a Streamlit UI later is the exact waste we're avoiding. Kept intentionally lean (owner is stronger in Python than TS).

**Stack:** React + TypeScript + Vite · TanStack Query (server state) · lightweight client state (Zustand or Context) · typed API client generated from the backend OpenAPI schema · component lib kept minimal (e.g., shadcn/ui or MUI — decide in Phase 0).

**Screen inventory (each a dedicated capability entry point):**

| Screen | Purpose | Primary backend |
|---|---|---|
| Auth | Signup / Login / Logout | `auth` service |
| Dashboard | Saved scholarships, deadlines, next actions | multiple (read) |
| Profile | Structured profile + CV import | `profile` service |
| Find Scholarships | NL discovery | Discovery agent |
| Match My Profile | Rank stored scholarships vs profile | Matching service |
| Match a Scholarship URL | Paste URL → verdict | `url_match` workflow |
| Scholarship Q&A | Grounded questions | Research/Q&A agent |
| Application Planner | Generate plan + checklist | `app_plan` workflow |
| Documents | Upload / status / gaps | `doc_pipeline` workflow |
| CV Generator | Grounded CV | `cv_gen` workflow |
| SOP / Motivation | Grounded essays | `sop_gen` workflow |
| Application Assistant | Compile case + readiness | Application coordinator |
| Application Tracker | Status across applications | read services |

**Architecture rules:** all data access via the typed API client; no business logic in the frontend; long-running agent/workflow calls use async job pattern (submit → poll/stream status) so the UI never blocks.

### 5.1 Per-Capability Contracts — Input → Processing → Output → Next Action *(v1.2)*

Every major button has an explicit contract. "Processing" names the exact agent/workflow/service (classification in parentheses).

| Capability | Input | Processing | Output | Next action |
|---|---|---|---|---|
| **Find Scholarships** | NL query + profile | Discovery Agent (agent) → registry-driven multi-source → ingestion pipeline → matching | Ranked, verified, source-attributed list + coverage summary | Open one · Match My Profile · Ask Q&A |
| **Match My Profile** | Profile + stored scholarships | Matching service (service) using hard/soft/exclusion (§18) | Per-scholarship match (Strong/Possible/Not) + reasons + evidence | Ask Q&A · Application Planner |
| **Match a Scholarship URL** | Scholarship URL + profile | `url_match` workflow: `official_fetch`→extract→verify→normalize→match | Match verdict · matched/failed criteria · missing info · evidence · official source | Ask Q&A · Application Planner · Documents |
| **Ask Scholarship Q&A** | Question + scholarship context | Research/Q&A Agent (agent): RAG → grounding-check → live `official_fetch` if weak | Intent-schema answer + evidence + official source + last_verified + confidence | Follow-up · Match · Planner |
| **Application Planner** | Chosen scholarship + profile | `app_plan` workflow (workflow) from verified requirements | Labeled checklist (Complete/Missing/User-must-obtain/AI-can-generate/…) + deadlines | Documents · CV/SOP · Application Assistant |
| **Documents** | Uploaded files + requirement set | `doc_pipeline` workflow (workflow) + parse/extract tools | Parsed doc · what it satisfies · gaps · readiness | Upload more · CV/SOP · Assistant |
| **CV Generator** | Profile + docs + target requirements | `cv_gen` workflow (workflow) + `ground_check` | Requirement-aware CV (e.g., Europass if required), grounded only in real data | Edit · attach to application · SOP |
| **SOP / Motivation** | Profile + prompt/questions + requirements | `sop_gen` workflow (workflow) + `ground_check` | Essay answering the university's specified questions, grounded | Edit · attach · Assistant |
| **Application Assistant** | Chosen scholarship + profile + docs | Application/Submission Agent (agent) orchestrating the above with approval gates — **or** buttons in deterministic mode | Compiled case + readiness assessment (labeled) | Fix gaps · human review · (future) submit |
| **Application Tracker** | — | read services (service) | Saved scholarships · applications · deadlines · missing docs · status | Resume any application |

*The same contracts drive the OpenAPI schema, so the frontend types are generated from them.*

## 6. Backend Architecture (FastAPI, modular monolith)

**Why modular monolith:** one deployable, clean internal boundaries, zero microservice overhead in MVP; boundaries chosen so a module can later become a service without refactor.

```
backend/
  app/
    api/            # FastAPI routers (thin; validation + auth + dispatch only)
    orchestration/  # Main Agent + intent routing
    agents/         # research_qa/ , discovery/ , application/ , matching/   (OpenAI Agents SDK)
    workflows/      # url_match/ , doc_pipeline/ , cv_gen/ , sop_gen/ , app_plan/ ,
                    # submit_prep/ , ingestion/ , source_validate/ , source_monitor/ (LangGraph)
    services/       # profile, normalize, classify, dedup, ranking, auth, hard_constraints,
                    # source_registry, coverage, verification, conflict_resolution
    sources/        # connectors (api/official/search) + registry access + fetch-log + retry policy
    tools/          # api_connector, official_fetch, web_fetch, search, pdf_parse, extract,
                    # classify, embed  (+ MCP clients; all registry-governed)
    schemas/        # intent-specific structured response schemas (§34)
    rag/            # loaders, chunk, metadata, embed, retrieve, rerank, grounding
    data/
      repositories/ # Postgres access (SQLAlchemy) — the ONLY place SQL lives
      vectors/      # Qdrant client wrapper
      files/        # object-storage abstraction (local FS → S3 later)
    models/         # Pydantic (API) + ORM (DB) + domain models
    core/           # config, security, logging, errors, deps
  tests/
  migrations/       # Alembic
  specs/            # spec-driven artifacts (see §23)
  adr/              # architecture decision records
```

**Boundary rule:** routers never touch the DB or LLMs directly; they call orchestration/services. Repositories are the only SQL surface. Tools are the only external-call surface. This keeps the module graph acyclic and testable.

---

## 7. Agentic Architecture

Five agents. No sub-agents in MVP (see §8 for when one would be justified). Agents exist only where autonomous reasoning is genuine; everything else stays workflow/service/tool. One agent — Matching (§7.5) — is **guardrailed** because it underpins a fact.

> **Implementation status (Amended 2026-10-27, v1.8, ADR-0015):** the full-project audit (`docs/full-project-audit.md` §1) found that none of the five agents is an agent loop. Research/Q&A and Matching make one LLM call each; Discovery and Application/Submission are plain functions; the Main Agent (§7.1) was built in Phase 1 (task T061) as a **deterministic keyword router** — justified at the time by FR-ROUTE-1 ("do not guess") — which is the rule-based router §7.1 rejects, and no API route reaches it. The OpenAI Agents SDK named in §21 and in `specs/001-scholarship-mvp/research.md` (decision D1) was never installed. **Feature 011** rebuilds all five agents on the OpenAI Agents SDK (Gemini through its OpenAI-compatible endpoint), exposes the Main Agent through a chat route, and keeps every behaviour contract in this section and in Part B: FR-ROUTE clarification (the keyword router's clarification tests become acceptance tests), the Matching guardrails a–f, dual-mode parity (agent and buttons share one implementation) and the approval gates. Existing tools, services and LangGraph workflows are reused as the agents' tools.

### 7.0 Agent Loop & Human Gates *(consolidation — v1.6; not a new capability)*

The system already runs a **Loop Engineering** pattern; this subsection names it and points to where it lives — it adds nothing new.

- **Loop pattern:** agents run **plan → act → check → re-plan**, with the human stepping in only at explicit **GATES**, not every step. Existing instances: agent reasoning loops (§7 via OpenAI Agents SDK); Research/Q&A **grounding-check → re-research** when context is weak (§7.2, §12); Application/Submission **step-by-step plan→act→check** (§7.4, §17); LangGraph workflows with **checkpoints + human-in-the-loop pauses** (§10).
- **Where the human GATES are (existing only — none invented):**
  - Application/Submission **approval gates** at each prepared step (§7.4, §17).
  - **Final submit gate** — explicit approval before any irreversible submission (§17, §37).
  - **Candidate-source approval gate** — a new source stays `pending` until a human approves it (§29; `source_validate` §10).
  - Any **HITL pause** exposed by a LangGraph workflow (§10).

No new loops or gates are introduced by v1.6; this is a naming/cross-reference consolidation.

### 7.1 Main Scholarship Assistant Agent
- **Purpose:** interpret the user's natural-language request (incl. multi-constraint: *"fully funded IT Master's, GRE not required, spouse allowed"*) and dispatch to the right capability.
- **Responsibility:** intent understanding, constraint extraction, routing, final response composition. It does **not** perform capability work itself.
- **Inputs:** user message + user/profile context. **Outputs:** dispatched call + composed answer.
- **Tools/handoffs:** handoff to Research/Q&A agent, Discovery agent; invoke workflows/services.
- **State:** conversation context (short-lived), current user id.
- **Why an agent:** open-ended NL understanding + dynamic routing across many capabilities is exactly autonomous decision-making; a rule-based router cannot robustly parse compound constraints.
- **Why not a workflow/service:** the branch set and constraint parsing are not deterministic.

### 7.2 Research / Q&A Agent  *(consolidates Q&A + verification + live research)*
- **Purpose:** answer specific scholarship questions **grounded** in reliable sources; verify important claims during discovery.
- **Responsibility:** decide *retrieve-from-knowledge (RAG)* vs *research-live (MCP fetch)*; select sources; check grounding; label Verified/Inferred/Unknown; attach source URLs + dates.
- **Inputs:** question + scholarship/source context. **Outputs:** grounded answer + evidence + confidence label.
- **Tools:** RAG retriever, web_fetch/search via MCP, grounding-check.
- **State:** per-question retrieval trace (for attribution).
- **Why an agent:** it makes a genuine runtime decision — is the answer already grounded in our knowledge base, or must it go to the official site? — and selects tools accordingly. This is dynamic tool selection + Self-RAG reflection, not a fixed pipeline.
- **Why not a workflow:** the retrieve-vs-research branch depends on runtime grounding quality, not a predetermined path.
- **Consolidation rationale:** Q&A, verification, and live research share the same reasoning core (ground a claim against a source). Splitting them into three agents would be needless fragmentation.

### 7.3 Discovery Agent  *(v1.1 — registry-driven, multi-source)*
- **Purpose:** find candidate scholarships that plausibly match the profile by orchestrating retrieval across **approved sources**, not the open web at large.
- **Responsibility:** read the **Source Registry** (§29) for the relevant countries/types; build a **multi-strategy query plan** across systematic dimensions (§30.3); invoke the right **connectors/tools** per source (approved APIs, official/gov/university fetch, approved search); gather candidates into the pool; flag any *newly seen* source as a **candidate source** for governed approval (never auto-trust it); hand candidates to the deterministic **data-quality pipeline** (§31).
- **Inputs:** profile + constraints + registry view. **Outputs:** candidate pool (records + provenance) + candidate-source flags + a coverage summary (sources checked / failed / gaps).
- **Tools:** `api_connector`, `official_fetch`, `search`, `web_fetch` (all registry-governed via MCP where applicable).
- **State:** query plan, sources attempted, fetch results, dedup set.
- **Why an agent:** choosing *which* strategies and connectors to run for *this* profile/country, iterating when a source fails or returns thin results, and triaging candidates is open-ended planning + dynamic tool selection — not a fixed sequence.
- **Why still ONE agent:** all of this is a single reasoning responsibility (plan → retrieve → triage). Per-source agents are unnecessary — each source is a **connector/tool**, and the deterministic pipeline steps are **services/workflows**.
- **Why separate from Research/Q&A:** breadth-first *exploration* (find many) is a different reasoning mode, tool budget, and stopping criterion than depth-first *verification* (confirm one). *Assumption A1: kept separate for clarity and skill demonstration; a single dual-mode Research agent is a viable alternative if agent count must shrink.*

### 7.4 Application / Submission Agent  *(the step-by-step, approval-gated orchestrator)*
- **Purpose:** drive a full application from prepared materials → review → (later) submission, **one step at a time**, pausing to ask the user for any missing detail or document, and requiring **explicit approval at every gate**.
- **Responsibility:** decide the next needed step for *this* scholarship, invoke the right workflow/service/tool/MCP for it (planner, doc pipeline, CV/SOP gen, readiness), detect what's still missing, request it from the user, present each result for approval, and only then move on. For live submission (future phase) it maps profile/documents to the target portal's fields and stops for final approval before sending.
- **Inputs:** target application + user profile/documents + user approvals. **Outputs:** an assembled, approved application case (and, future-phase, a submitted application).
- **Tools/handoffs:** invokes `app_plan`, `doc_pipeline`, `cv_gen`, `sop_gen`, readiness service; uses MCP fetch to read a portal's live requirements; hands specific questions to Research/Q&A.
- **State:** per-application progress (which steps done/approved, what's outstanding) — **persisted** so a paused application resumes across sessions.
- **Why an agent:** the next step is **not fixed** — it depends on what's missing for *this specific* scholarship/portal, what the user supplies, and prior approvals. That is dynamic planning + tool selection + stateful reasoning across an interactive loop — exactly what a workflow can't do, because a workflow's path is predetermined.
- **Why not a workflow alone:** a single fixed graph can't decide *"CV is done and approved, transcript is still missing, so ask for the transcript next, then re-check the portal's current requirement"* — that branching is data- and approval-dependent at runtime.
- **Hard rule:** never submits anything live without an explicit user approval gate (§17, §34-equivalent). MVP builds the orchestration + approvals; live external submission is deferred (§22 Phase 6).

### Dual-mode principle (agentic **and** deterministic)
The Application/Submission Agent is an **optional orchestrator on top of the same primitives**. Every step it performs is also exposed as a **button** that calls the identical workflow/service directly. A user who doesn't want an agent presses buttons and the deterministic path (workflow → LLM tool / MCP / service) does the work; a user who wants hand-holding lets the agent sequence it. **No logic is duplicated** — the agent and the buttons share one implementation.

```
                 ┌──────────────────────┐
   User ───────► │  Main Agent (router) │
                 └───────┬──────────────┘
              handoff    │    invoke
   ┌──────────────┬──────┴───────┬───────────────────────────┐
   ▼              ▼              ▼                           ▼
┌──────────┐ ┌──────────┐ ┌────────────────────┐   workflows / services
│Research/ │ │Discovery │ │ Application/        │   (url_match, matching,
│Q&A agent │ │ agent    │ │ Submission agent    │    cv_gen, planner, ...)
└────┬─────┘ └────┬─────┘ └─────────┬───────────┘        ▲
     │RAG+MCP     │search+MCP        │ invokes SAME ──────┘
     ▼            ▼                  ▼ workflows/tools/MCP + approval gates
 grounding    normalize→...    app_plan · doc_pipeline · cv_gen · sop_gen · readiness
                                     ▲
        Deterministic mode: buttons call these SAME workflows directly (no agent)
```
*The Matching Agent (§7.5) is invoked as a guardrailed step by Main/Discovery/URL-match, not shown as a handoff above.*

### 7.5 Matching Agent (guardrailed)  *(v1.3)*
- **Purpose:** produce an explainable eligibility / match-strength verdict per §18, reasoning over **soft preferences and fuzzy/unstructured criteria** while **hard constraints stay rule-locked**.
- **Responsibility:** read pre-computed **hard-constraint results** (computed deterministically by the `hard_constraints` service **before** the agent runs — never by the agent) + exclusions; reason only over soft preferences and fuzzy criteria (e.g. *"relevant work experience," "research fit"*); assemble the final verdict into the fixed §18 schema.
- **Guardrails (non-negotiable):**
  - **a. Hard-constraint lock:** hard-constraint results (GPA threshold, degree level, nationality, deadline, mandatory tests) are computed by a deterministic pre-step and passed in as **read-only** context. The agent cannot alter, override, or re-derive them.
  - **b. Schema-locked output:** output MUST validate against the fixed §18 verdict object (**Pydantic-enforced**) — no free-text verdicts.
  - **c. Evidence-required:** every matched/failed/unmet criterion the agent produces must carry an evidence/source reference; unsupported claims are **rejected by an output guardrail**.
  - **d. No-guess rule:** any field with `value_status = unknown` (§14) must be surfaced as **missing_information** — the agent may never guess or invent a value.
  - **e. Bounded tool access:** the agent's only tools are matching-relevant (profile reader, requirement reader, fuzzy-criterion resolver) — **no web/search/fetch tools**.
  - **f. Deterministic ranking:** the final ranking formula stays in code (`ranking` service); the agent supplies inputs to it but **never reorders results itself**.
- **Inputs:** profile + scholarship requirements + pre-computed hard-constraint/exclusion results. **Outputs:** the §18 verdict object.
- **Why an agent (despite the hard-fact lock):** reasoning over soft/fuzzy criteria genuinely benefits from LLM judgment (weighing several soft preferences together, assessing loosely-specified "relevant experience") — closer to open-ended judgment than a fixed rule table can express.
- **Why guardrails are mandatory here (unlike the other 4 agents):** Matching underpins a **fact** ("are you eligible"), where an ungoverned agent could contradict a deterministic result. The lock exists specifically to prevent that failure mode.
- **Testing implication:** a fixed test matrix (known profile × known scholarship → expected verdict) runs on **every build**; any hard-constraint guardrail violation is a **build-breaking failure**, not a warning (§25).

```
profile + requirements
        │
        ▼
[ hard_constraints service ]  (deterministic pre-step) ── hard results + exclusions (READ-ONLY) ─┐
                                                                                                 ▼
                                                              ┌──────────────────────────────────────┐
                                                              │  Matching Agent (guardrailed)          │
                                                              │  reasons over soft + fuzzy criteria    │
                                                              │  guardrails: a–f                        │
                                                              └───────────────────┬────────────────────┘
                                                                                  ▼ §18 verdict object (schema-locked)
                                                              [ ranking service ] (deterministic) ─► results
```

---

## 8. When a sub-agent *would* be justified (and why none exist yet)

No sub-agents in MVP. A sub-agent becomes justified only if a parent agent cannot reliably handle a specialized reasoning task within its own loop. Documented future candidates:
- **Discovery → per-source Extraction sub-agent** *only if* extraction across wildly heterogeneous portals needs its own autonomous retry/reasoning beyond a structured-output tool. Until proven, extraction stays a **tool**.
- **Research/Q&A → Source-Ranking sub-agent** *only if* choosing among conflicting official sources needs independent multi-step reasoning. Until then, it's a service heuristic.
- **Application/Submission → per-portal Form-Filling sub-agent** *only if*, at the live-submission phase, individual portals differ so wildly that mapping profile→fields needs its own autonomous reasoning/error-recovery loop. Until proven at Phase 6, field-mapping stays a **tool** the parent agent calls.

Rule enforced: a sub-agent ships only with a written justification of why its parent cannot do the job.

---

## 9. Architecture Decision Matrix

Primary mechanism marked ✅ (secondary support in parentheses in Rationale).

| Capability | Agent | Sub-Agent | Workflow | Service | Tool | Det. Code | Rationale |
|---|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Intent routing | ✅ | | | | | | Open-ended NL + dynamic dispatch |
| Grounded Q&A | ✅ | | | | | | Runtime retrieve-vs-research decision (Self-RAG) |
| Claim verification | ✅ | | | | | | Same reasoning core as Q&A (consolidated) |
| Web discovery (registry-driven, multi-source) | ✅ | | | | | | Autonomous strategy/connector selection + triage |
| Source Registry (governed store) | | | | ✅ | | ✅ | Human-defined data; CRUD + rules, no reasoning |
| Source connectors (API/official/search) | | | | | ✅ | | External access only; one per source type |
| Candidate-source validation/approval | | | ✅ | | | | Ordered check + **human approval gate** (governed) |
| Coverage engine | | | | ✅ | | | Deterministic aggregation over registry + fetch-log |
| Classification | | | | ✅ | (tool) | | Rule/label mapping; LLM tool for fuzzy only |
| Deduplication | | | | ✅ | | ✅ | Deterministic keys + similarity threshold |
| Verification (official-source) | ✅ | | | (svc) | | | Reuses Research/Q&A agent's grounding decision |
| Conflict resolution | | | | ✅ | | | Deterministic policy (official/current preferred) |
| Source monitoring (future) | | | ✅ | | | | Scheduled deterministic re-fetch; no reasoning |
| Structured response schemas | | | | ✅ | | ✅ | Fixed per-intent output contracts |
| Application orchestration (agentic mode) | ✅ | | | | | | Next step depends on runtime gaps + approvals; dynamic planning |
| Application steps (deterministic mode) | | | ✅ | ✅ | | | Same primitives via buttons; no agent needed |
| Live submission (future) | ✅ | | | | (tool) | | Approval-gated; portal-dependent mapping; HITL mandatory |
| URL match | | | ✅ | | | | Fixed ordered steps; no dynamic tool choice |
| Requirement extraction | | | | | ✅ | | LLM structured-output call, single-shot |
| Normalization | | | | ✅ | | | Deterministic mapping to canonical model |
| Matching / eligibility | ✅¹ | | | (svc) | (tool) | | Guardrailed agent: soft/fuzzy reasoning; **hard constraints rule-locked** (§7.5) |
| Ranking | | | | | | ✅ | Deterministic scoring formula |
| Document intake/parse | | | ✅ | | (tool) | | Predictable pipeline; parser is a tool |
| CV generation | | | ✅ | | (tool) | | Predictable, grounded, format-driven |
| SOP / motivation | | | ✅ | | (tool) | | Same as CV |
| Application planning | | | ✅ | | | | Requirements → tasks is structured |
| Readiness assessment | | | | ✅ | | | Deterministic checklist evaluation |
| Profile CRUD | | | | ✅ | | | Plain data management |
| CV-import parsing | | | | | ✅ | | One LLM extraction tool |
| Auth | | | | ✅ | | ✅ | Standard JWT logic |
| Ingestion (RAG) | | | ✅ | | (tool) | | Deterministic ETL pipeline |

**Enforcement:** if a future change proposes turning any ✅Service/Workflow row into an agent, it must first fail the Constraint-1 test in writing.

¹ **Matching (v1.3):** upgraded from Service to a **guardrailed Agent**. It reasons over soft/fuzzy criteria only; hard constraints + exclusions are computed by a deterministic pre-step (`hard_constraints` service) and passed in **read-only** — the agent cannot override them. Ranking stays a deterministic service. Full guardrails a–f in **§7.5**.

### 9.1 Harness Engineering — model + harness *(consolidation + one gap — v1.6)*

Framing: **the system = the model (reasons) + the harness (constrains and verifies).** The harness is mostly already present; this names it and maps it to existing sections.

- **Permission walls (what an agent may do):** bounded per-agent tools — e.g., Matching Agent has no web/search/fetch (§7.5e); source governance restricts fetches to approved sources (§29); authentication/authorization + per-user isolation (§19).
- **Automatic non-LLM checks (deterministic verification of agent output):** Matching hard-constraint lock + schema/evidence/no-guess guardrails (§7.5); `ground_check` nodes that reject fabricated content (§10, §16); verification + conflict-resolution services (§32); source-fetch validation + retry (§33).
- **Sandbox / isolated safe execution *(missing piece — added as a requirement):*** tool actions — and especially **future browser/portal interaction** for assisted submission (§37) — shall execute in an **isolated, safe environment** so a faulty or unexpected action cannot affect the host, user data, or live external systems without passing the harness. This is a control requirement, not a technology choice. ⚠️ NOT YET DEFINED — needs decision (the specific isolation mechanism). *(Docker in §21 is packaging/deployment, not this execution sandbox.)*

No new agent is introduced; the harness is composed of existing guardrails/services/tools plus the sandbox requirement above.

---

## 10. Workflow Architecture (LangGraph)

Workflows are stateful, ordered, branchable, checkpointed, and support human-in-the-loop pauses — but make no *open-ended* tool decisions.

```
url_match:    fetch → extract → normalize → load_profile → match → gaps → attribute → END
doc_pipeline: receive → identify_type → parse → extract_fields → associate → satisfy_check → flag_missing → END
cv_gen:       gather(profile,reqs) → select_format → draft → ground_check(no fabrication) → render → END
sop_gen:      gather → outline → draft → ground_check → polish → render → END
app_plan:     load(reqs,eligibility) → derive_tasks → map_documents → sequence → checklist → END
submit_prep:  compile_case → readiness_check → [APPROVAL GATE] → map_to_portal → [FINAL APPROVAL GATE] → (future) send → END
ingestion:    (per candidate) extract → normalize → classify → deduplicate → verify(official) → store → index → END
              │ any node fail → log to source_fetch_log + retry policy (§33); never drop silently
source_validate: candidate_source → reachability + type + reliability checks → [HUMAN APPROVAL GATE] → add to registry → END
source_monitor*: (scheduled) load approved sources → fetch changes → diff → ingestion → notify* → END   (*future phase)
```

Each node has typed input/output state; failures retry with backoff; `ground_check` nodes hard-block fabricated content. Checkpointing enables resume across sessions (supports phase independence).

**Dual-mode reuse:** these workflows are the shared primitives. In **deterministic mode** a button invokes one workflow directly. In **agentic mode** the Application/Submission Agent (§7.4) decides *which* workflow to invoke next and inserts the approval gates. `submit_prep`'s gates are hard human-in-the-loop stops — the live `send` step is deferred to Phase 6 and never runs without explicit approval.

*Implementation status (Amended 2026-10-27, v1.8):* eight workflows are real LangGraph graphs (`app_plan`, `cv_gen`, `doc_pipeline`, `ingestion`, `sop_gen`, `source_validate`, `submit_prep`, `url_match`); `source_monitor` is a plain-Python deterministic workflow. **No checkpointer and no interrupt/HITL pause exists in any of them**: the `submit_prep` approval gates are a database lookup, and `url_match` has no `normalize` node. Checkpointing, HITL pauses, the `url_match` `normalize` node and the invalid-JSON retry of §11 are built in **feature 011**, together with the agents that rely on them.

---

## 11. Tool Architecture

| Tool | I/O contract | Impl |
|---|---|---|
| `api_connector` | (source_id, query) → normalized records + provenance | approved scholarship API client |
| `official_fetch` | (source_id, url) → {content, status, fetched_at, source_url} | registry-governed official/gov/univ fetch (MCP) |
| `web_fetch` | url → {html/text, status, fetched_at} | MCP fetch server |
| `search` | query → [{title,url,snippet}] | MCP search server (approved) |
| `classify` | record → {degree_level, funding_type, provider_type, ...} | rules + LLM tool for fuzzy |
| `pdf_parse` | file → {text, pages, tables} | LangChain loader / PyMuPDF |
| `extract_requirements` | text → Requirement JSON (schema-validated) | LLM structured output (LangChain) |
| `extract_profile` | cv_text → Profile JSON | LLM structured output |
| `embed` | text[] → vector[] | HF sentence-transformer (local) or API |
| `rerank` | (query, docs) → ranked docs | HF cross-encoder (optional flag) |
| `ground_check` | (claim, sources) → {supported: bool, evidence} | LLM + retrieval |

All external calls are confined to tools; every tool returns typed, validated output. LLM extraction tools always emit schema-validated JSON (reject-and-retry on invalid).

---

## 12. RAG Architecture

```
Ingestion → Parse → Chunk → Metadata → Embed → Qdrant
                                                   │
Query → analyze → metadata-filtered retrieve → (optional rerank) → context → LLM → answer + attribution
                                                   │
                                     grounding-check ── weak? ──► trigger live research (MCP)
```

- **Metadata per chunk:** `scholarship_id`, `source_url`, `retrieval_date`, `section_type` (eligibility/funding/family/application), `degree_level`, `country`.
- **Retrieval:** semantic + **metadata filtering** (e.g., only this scholarship's chunks, only "family" sections).
- **Reranking:** HF cross-encoder, **optional** (flag) — enabled only when precision demands it; off by default to control cost/latency.
- **Advanced / Self-RAG — where warranted:** the **grounding-check** loop *is* the Self-RAG justification. If retrieved context doesn't support the answer, the Research/Q&A agent escalates to live official-source research instead of hallucinating. **Where NOT warranted:** simple profile lookups, structured matching — no RAG at all; that's SQL.
- **Qdrant is NOT the source of truth for fresh facts (v1.1).** Vectors hold *knowledge for retrieval*, not authoritative current values. Time-sensitive facts (deadlines, open/closed status, funding) are read from **Postgres structured records** and, when stale or unverified, re-checked **live against the official source** (§32). Indexed knowledge + live discovery are complementary layers, never a substitute for verification.

---

## 13. Vector & Data Storage Boundaries

| Store | Holds | Examples |
|---|---|---|
| **PostgreSQL** | structured business/application data **+ source governance + provenance** | users, profiles, scholarships, requirements, funding, applications, tasks, matches, generated-doc metadata, **source_registry, candidate_sources, source_fetch_log, scholarship_sources (provenance)** |
| **Qdrant** | vector/semantic knowledge | scholarship page/PDF chunks, program descriptions, user-document chunks for retrieval |
| **File/Object storage** | original binaries | uploaded transcripts, certificates, generated CV/SOP files |

Rule: a scholarship's *facts* live in Postgres (queryable, verifiable); its *prose knowledge* for Q&A lives in Qdrant; its *source files* live in object storage. Cross-referenced by `scholarship_id` / `user_id`.

---

## 14. Database Architecture (PostgreSQL — schema-level)

Every user-owned table carries `user_id` (FK) from day one → SaaS isolation is a WHERE-clause guarantee later, not a migration.

```
users(id, email, password_hash, created_at)
profiles(id, user_id, name, nationality, country, current_degree, target_degree_level[BS/MS/PhD/other], updated_at, ...)   -- living, persistent, updateable (§2)
education_records(id, profile_id, degree, field, university, gpa, gpa_scale, start, end)
test_scores(id, profile_id, test_type[IELTS/TOEFL/PTE/GRE/GMAT/other], status[have/planned/none], score, taken_at)
experience(id, profile_id, kind[work/research/publication/project], title, org, detail, start, end)   -- v1.2
-- v1.2 constraint-typed preferences: one row per criterion, typed
profile_criteria(id, profile_id, dimension[degree/funding/field/country/language/test/spouse/...], operator, value,
                 kind[hard_constraint/soft_preference/exclusion], weight, note)   -- drives §18 matching
missing_info(id, profile_id, dimension, reason)   -- info required for a reliable decision but not yet provided (§2)
-- v1.2 comprehensive scholarship model:
scholarships(id, name, provider, country, university_id, program_id, field, degree_level[BS/MS/PhD/other],
             funding_type[full/partial/other], intake, application_fee, application_method, application_procedure,
             official_scholarship_url, official_application_url,
             lifecycle_status[newly_discovered/verified/unverified/updated/expired/closed/reopened/stale/source_unavailable],
             opening_date, deadline, closing_status, conditions, exceptions, notes,
             retrieved_at, last_verified_at, verification_status)
             -- Amended 2026-10-25 (v1.7, ADR-0013): a weaker `listed` status is added for records seen only on a listing page;
             --   `verified` requires the scholarship's own official page with deadline + eligibility present. Planned in feature 004 (not yet built).
             -- Amended 2026-12-07 (v1.11, feature 004, ADR-0013, ADR-0017, R-4): `listed` built (a new member of the existing non-native
             --   enum, VARCHAR(11); no schema change); `verified` is written only by `promote_to_verified` (ADR-0017).
             --   `country` means the HOST / study-destination country; eligible nationalities are `requirements` rows (category
             --   `nationality`). The full list of host ISO codes is a `scholarship_fields` row `countries`; the single column is set only
             --   when exactly one code results, else NULL. Group names stay raw text (`conditional`). Pre-004 values were copied
             --   verbatim to a `scholarship_fields` row `country_raw` (value_status unknown) and never mapped.
universities(id, name, country)
programs(id, university_id, name, field, duration, intake)
-- per-field value with status, so "unknown" is never guessed (§1):
scholarship_fields(id, scholarship_id, key, value,
                   value_status[known/unknown/not_applicable/conditional/conflicting],
                   confidence[verified/inferred/unknown], source_id, evidence_snippet, last_verified_at)
requirements(id, scholarship_id, category[eligibility/academic/gpa/language/test/age/experience/nationality/research/...],
             key, value, mandatory, value_status[known/unknown/not_applicable/conditional/conflicting],
             confidence[verified/inferred/unknown])
funding_details(id, scholarship_id, tuition_coverage, tuition_amount_or_pct, stipend, accommodation, travel_airfare,
                health_insurance, visa_support, family_dependent_benefits, spouse_allowed, dependent_policy,
                value_status, confidence)
scholarship_sources(id, scholarship_id, source_id, url, retrieved_at, verified_at, verification_status[verified/unverified/conflicting], reliability, evidence_snippet)   -- per-scholarship provenance
-- v1.1 source governance:
source_registry(id, name, organization, country, region, source_type[gov/univ/provider/foundation/embassy/api/aggregator/...], official_status, domain, access_method[api/mcp/web], discovery_role, verification_role, reliability_level, update_frequency, status[active/failing/disabled], extraction_rules, constraints, last_checked_at, last_success_at, notes)
candidate_sources(id, discovered_from, url, proposed_type, signals, status[pending/approved/rejected], reviewed_by, reviewed_at)   -- controlled expansion (§29)
source_fetch_log(id, source_id, started_at, status[ok/fail/timeout], http_status, error, retry_count, items_found)   -- coverage + health + retry (§33)
applications(id, user_id, scholarship_id, status)
application_documents(id, user_id, application_id, type, file_ref, parsed_meta, satisfies_requirement_id)
generated_documents(id, user_id, application_id, type[CV/SOP/motivation], file_ref, generated_at)
tasks(id, application_id, description, category, status, due_date)
matches(id, user_id, scholarship_id, verdict, matched[], failed[], unknown[], missing_docs[], created_at)
audit_log(id, user_id, action, entity, at)
-- Amended 2026-11-20 (v1.9, feature 010, ADR-0016): audit_log built as above. action is a closed set:
--   user.signup, source.approve, source.reject, monitoring.run.manual, submission.approve, operator.grant.
--   user_id has no foreign key (the record outlives an account); for operator.grant it is the user who RECEIVED the status.
--   Written only on success, in the same transaction as the action; the app role has INSERT and SELECT only (append-only by privilege).
-- users gains is_operator (boolean, default false) and a unique index on lower(email) (case-insensitive sign-up and sign-in).
-- Amended 2026-11-29 (v1.10, feature 003, ADR-0014): LLM quota governance and cheap monitoring built. Migration b4e7a91c3d52, additive,
--   no GRANT needed (010's role script, re-run after the migration, already covers new tables via ALTER DEFAULT PRIVILEGES).
llm_budget_ledger(budget_day, request_type, priority_class, event, count, updated_at)   -- PK (budget_day, request_type, priority_class, event); one row per counted event per day
llm_budget_state(request_type PK, paused_until, pause_reason, pause_set_at, observed_limit)   -- a provider-reported pause, kept separate from the ledger
source_check_state(source_id PK FK source_registry, fingerprint, fingerprint_at, etag, last_modified, validators_trusted,
                    last_extraction_outcome, last_full_extraction_at, backoff_level, next_attempt_at,
                    checks_window, changed_window, rules_review_needed, rules_review_reason, updated_at)   -- §33 fingerprint + cadence state, one row per monitored source
classify_pending(scholarship_id PK FK scholarships, queued_at, attempts, last_reason, last_attempt_at)   -- FR-BUDGET-13 deferred-classification queue, drained under the backfill class
-- source_fetch_log gains `outcome` (distinguishes a provider failure from a site fetch failure); monitoring_runs gains
--   `sources_skipped` and `sources_deferred` (run-summary counters, §34).
-- Amended 2026-12-07 (v1.11, feature 004, ADR-0017): trustworthy records built. Migration d7f3a1b8c906 (down_revision b4e7a91c3d52) is
--   NOT additive: its data step reclassifies every `verified` row to `listed` and copies legacy `country` values to `country_raw`;
--   the role script is re-run after it (010). The downgrade restores the reclassified rows from the side table.
verification_reclassification(scholarship_id PK FK scholarships, previous_verification_status, previous_lifecycle_status, migrated_at)   -- rows the migration reclassified
record_confirmation(scholarship_id PK FK scholarships, state[pending/not_found/fetch_failed/deferred/extracted/not_qualified/promoted],
                    official_page_url, link_reason, attempts, backoff_level, next_attempt_at, last_reason, last_attempt_at,
                    page_fingerprint, truncated, deadline_kind, eligibility_grounded_count, confirmed_at)   -- per-record official-page confirmation state
scholarship_merges(loser_id PK, survivor_id FK scholarships, merged_at, qdrant_repointed)   -- one row per duplicate merged by `merge_duplicates`
-- requirements and funding_details gain `evidence_snippet`; matches gains `profile_fingerprint`; monitoring_runs gains `alerts_dropped`.
```

Full DDL + Alembic migrations are Phase-0/1 artifacts.

**Value-status discipline (v1.2):** no scholarship contains every field. Each field/requirement/funding value carries a `value_status` — `known · unknown · not_applicable · conditional · conflicting` — plus a `confidence`. **Missing information is stored as `unknown`, never guessed or invented** (§1, §32). A `conflicting` value keeps both sources for resolution (§32). The profile mirrors this: `missing_info` records what's needed for a reliable decision but not yet supplied.

---

## 15. MCP Architecture

**Justified role:** live retrieval of **current official-source** content that must not be answered from stale LLM memory (e.g., *"What is the CSC China accommodation policy?"*, or a deadline).

```
Research/Q&A agent ─┐                    ┌─ [ official_fetch server ] ─► gov / univ / provider (official)
Discovery agent    ─┤─► MCP + connectors ─┤─ [ web_fetch server ]      ─► approved web
                    │  (registry-governed) ├─ [ search server ]        ─► approved search (signal)
                    │                      └─ [ api_connector ]        ─► approved scholarship APIs
Application agent  ─┘
```

- **Registry-governed (v1.1):** connectors act **only** on sources/rules defined in the Source Registry (§29). The LLM does **not** freely decide which domains are authoritative — governance decides; the agent chooses *among approved* sources.
- **What flows through:** a `source_id` + URL/query out; typed `{content, status, fetched_at, source_url}` back — retrieval date + source_id captured for provenance.
- **Not MCP:** internal DB/vector access, matching, generation — in-process.
- MCP + connectors exist because official-source freshness + multi-channel coverage are hard product requirements (§32, §30), not to say "we use MCP."

*Implementation status (Amended 2026-10-27, v1.8):* **MCP was not built.** `official_fetch` and `web_fetch` are in-process HTTP connectors; `search` raises `NotImplementedError` and has no caller; no MCP provider was chosen (A5 still open). The MCP fetch/search servers are chosen and wired in **feature 011**, where the Research/Q&A and Discovery agents need them; registry governance (§29) applies to every MCP call.

---

## 16. Document, CV & SOP Subsystems

**Documents (`doc_pipeline` workflow) — document intelligence (v1.2):** ask the user for missing documents → accept uploads → parse/extract (pdf_parse + extraction tool) → extract relevant info → associate to profile/application → compare against the specific requirement → **detect missing info and inconsistencies where possible** → track readiness → tell the user exactly what remains. Stays a **workflow + tools**, not an agent hierarchy.

**CV / SOP / written material (`cv_gen` / `sop_gen` workflows) — requirement-aware (v1.2):** never generic. If a university specifies a CV format/content → follow it; if **Europass** is required → generate to that spec; if the university specifies **SOP/motivation questions** → answer those exact questions. Grounded strictly in **user profile + user-provided documents + verified scholarship/university/program requirements**. The `ground_check` node **rejects any content not traceable to real data** — never fabricates achievements, experience, publications, employment, grades, or certificates.

---

## 17. Application Preparation & Tracker

Planner turns requirements → tasks → checklist → readiness. Every item is labeled:

`Complete · Missing · User-must-obtain · AI-can-generate · Needs-human-review · Needs-official-verification`

### 17.1 Long-term Application Assistant workflow *(v1.2)*
```
Select scholarship → understand requirements → create plan → identify required materials →
request missing info/docs from user → analyze supplied docs → identify remaining gaps →
prepare materials → validate vs scholarship/university requirements → compile package →
readiness check → human review → [FUTURE] submission (§37)
```

### 17.2 Application material model *(v1.2)*
Requirements are **derived dynamically from the specific scholarship/university/program** — not every scholarship needs every material. Supported when required: transcript · degree certificate · passport/ID info (where appropriate) · CV · **Europass CV** · SOP · motivation letter · personal statement · study plan · research proposal/plan · recommendation-letter guidance + recommender info · certificates · language-test documents · GRE/GMAT documents · portfolio · publications · work-experience documents · character certificate · financial documents · scholarship-specific forms · university-specific forms · other written materials. Each material maps to a `requirement` and carries a readiness label.

Tracker records saved scholarships, applications, deadlines, missing docs, tasks, status, (future) interview stage and results.

### Two modes over the same primitives
- **Agentic mode — Application/Submission Agent (§7.4):** the user says *"prepare my application for this scholarship."* The agent works step-by-step — checks what's missing, **asks the user for each missing detail/document**, runs the right workflow (plan → documents → CV → SOP → readiness), **presents each result for approval**, and only then advances. Progress is persisted, so it resumes later.
- **Deterministic mode — buttons:** the user who doesn't want an agent presses **Application Planner**, **Documents**, **CV Generator**, **SOP**, **Readiness** individually. Each button calls the *same* workflow/service directly. No agent in the loop, identical output.

Both modes converge on the same case object and the same labels:
`Complete · Missing · User-must-obtain · AI-can-generate · Needs-human-review · Needs-official-verification`

### Submission — always approval-gated
Flow is invariant in both modes: **Prepare → Review → explicit user approval → (future) Submit.** The agent may *assemble and map* the submission, but the **live send to any external portal is deferred to Phase 6 and never executes without an explicit final approval.** No autonomous submission, ever.

---

## 18. Matching Engine (explainable)

**Two layered verdicts (v1.2):**
- **Eligibility verdict:** `Eligible · Likely Eligible · Possibly Eligible · Not Eligible · Unknown-requires-verification`.
- **Match-strength verdict:** `Strong Match · Possible Match · Not a Match` — derived from how the scholarship scores against the profile's **constraint types**.

The engine reads `profile_criteria` (§14) and treats the three kinds **differently**:

| Criterion kind | Effect on result |
|---|---|
| **Hard constraint** (e.g., Master's, fully funded, field=IT) | A failure → **Not a Match** (dominates). Must be satisfied. |
| **Soft preference** (e.g., Europe preferred, spouse-friendly) | A miss **lowers rank/strength** but never disqualifies. |
| **Exclusion** (e.g., GRE required, IELTS required) | If the scholarship *has* the excluded attribute → **Not a Match**. |
| **Missing info** | Criterion can't be evaluated → surfaced as **missing information**, never guessed. |

Output object (no opaque percentage):
```
{ eligibility_verdict, match_strength,
  hard_constraints[]{criterion, result:pass/fail/unknown},
  soft_preferences[]{criterion, result:met/unmet},
  exclusions_triggered[],
  matched_criteria[], failed_criteria[], missing_information[],
  unverified_criteria[], required_documents[], remaining_actions[], evidence[] }
```
Deterministic rules evaluate structured criteria (nationality, GPA threshold, GRE mandatory?, deadline open?, degree level). An LLM resolves only *fuzzy/unstructured* criteria (e.g., "relevant work experience"), labeled `inferred` until verified. A **hard-constraint failure is categorically different from a soft-preference mismatch**. This verdict is produced by the **Matching Agent (guardrailed) — see §7.5**: hard constraints + exclusions are computed by a deterministic pre-step and passed to the agent as read-only, so the agent reasons over soft/fuzzy criteria only and can never override a hard fact. Output is schema-locked to the object above.

---

## 19. Security & Privacy

Auth · authorization · **user isolation (every query scoped by `user_id`)** · secure file handling · secrets via env/secret manager · API-key protection · input validation (Pydantic) · access control · structured logging · least-privilege DB. MVP-appropriate now; the `user_id` discipline makes SaaS isolation enforceable without rework. One user's data must never be reachable by another — enforced at the repository layer.

*Implementation status (Amended 2026-10-27, v1.8, ADR-0015):* per-user isolation holds (repositories filter by `user_id`). The audit (`docs/full-project-audit.md` §8 and Part 4) and read-only checks of the VM and database found these §19 controls missing: **no authorization roles** — any signed-up user can approve sources and start monitoring runs (PRD FR-DISC-8); **no address check on user-supplied URLs** in URL match and source approval, so a request can reach internal addresses such as `169.254.169.254` (the guard from ADR-0010 is used only by candidate validation); **the application connects as the database owner** (`neondb_owner`: owns every table, can create roles, bypasses row security) instead of a least-privilege role; **no password rules** and no token-secret strength check; **no upload size or type limit**; **no `audit_log`** (§14); and **email alerts are never sent** because SMTP is not configured on the server (the code exists). These are closed in **feature 010, which runs before every other remaining feature**. *(Amended 2026-10-29, v1.9, D-1, ADR-0016):* the SSRF redirect residual risk accepted in ADR-0010 / ADR-0011 is **closed**: every fetch of a user-supplied or candidate URL checks the address of the first URL and of every redirect hop (5 hops at most) before any request is sent to it, and connects only to an address that passed the check.

*Implementation status (Amended 2026-11-21, v1.9, feature 010, ADR-0016):* the controls listed above are **built and live**. Feature 010 was merged to `main` on 2026-11-02 and deployed to the VM on 2026-11-20; all eight post-deploy checks passed (the e-mail check on 2026-11-21). What now holds:
- **Authorization:** six capabilities are **operator-only** — approve a candidate source, reject one, start a manual monitoring run, read a monitoring run's detail, read a source's fetch log, and read a candidate's validation results (010 spec D-2). A signed-in non-operator gets a clear *forbidden* answer, distinct from *not signed in*. Student features are unchanged. The owner is the **only operator**; operator status is granted or revoked **only by a command run on the server** — no API route, sign-up field or profile field can set it.
- **User-supplied URLs:** URL match, the domain at source approval and candidate validation refuse private, loopback, link-local, cloud-metadata and other reserved addresses (IPv4 and IPv6, including mapped and numeric forms), check **every redirect hop** before it is requested (at most 5 hops), refuse a host name if **any** of its addresses is non-public, and connect to the address that passed the check (010 spec D-1; ADR-0010 amended, ADR-0011 Q4 superseded).
- **Least-privilege database:** the application connects as **`scholarship_app`** over the pooled host (log in, read and write data; no create/alter/drop, no role or database creation, no row-security bypass, nothing on `alembic_version`). Migrations run with the owner's credentials over the direct host, passed only to the one-off migration container and never stored in the app's environment. Tables added later are usable through default privileges. The app logs a warning at start if it ever connects with owner-level rights.
- **Credentials and uploads:** new passwords 8 characters to 72 bytes, rejected (never cut) outside that range, no composition rules; e-mail compared case-insensitively; the app refuses to start with a session secret shorter than 32 characters or equal to the sample placeholder. Uploads are capped at 10 MiB (Caddy, an ASGI limit and the readers), and a PDF is recognised by its content, not its name.
- **`audit_log`** as in §14, append-only for the app role. **Recovery:** every broad catch that can swallow a database error rolls the session back (enforced by a static test). **Mail:** alerts are e-mailed through the owner's Gmail with a verified TLS connection; the student-visible error field holds a short reason code only.

---

## 20. Authentication Design

MVP: email/password, hashed (bcrypt/argon2), JWT access tokens, Signup/Login/Logout endpoints, protected routes via FastAPI dependency. Structured so Production adds refresh tokens + reset, and SaaS adds OAuth/orgs/RBAC — without touching the isolation model.

*Amended 2026-11-20 (v1.9, feature 010):* passwords are hashed with bcrypt and must be 8 characters to 72 bytes (bcrypt reads only 72 bytes, so longer input is refused, not cut); sign-in keeps working for accounts created before these rules. E-mail addresses are compared case-insensitively. The JWT signing secret must be at least 32 characters. A single **operator** flag (`users.is_operator`) exists, set only by a server command (§19); full roles/RBAC stay a SaaS item. Refresh tokens and password reset remain deferred.

---

## 21. Technology Justification Table

| Tech | Where | Why | Alternative rejected |
|---|---|---|---|
| React + TypeScript | Frontend | SaaS-durable UI foundation | Streamlit (would require full rebuild) |
| FastAPI | Backend | Async, typed, OpenAPI, Python-native | Django (heavier than needed) |
| OpenAI Agents SDK | 5 agents | Agent loop + handoffs + tool calling + interactive approval steps; **output guardrails** enabled for the Matching Agent (schema-lock, evidence-required, no-guess, hard-constraint read-only) | Hand-rolled loops (more error-prone) |
| LangGraph | Workflows | Stateful, checkpointed, HITL branches | Ad-hoc orchestration (no resumability) |
| LangChain | Tools/RAG glue | Loaders, structured output, retrievers | Reinventing loaders/parsers |
| Qdrant | Vectors | Metadata-filtered semantic search | pgvector (weaker filtering ergonomics at scale) |
| PostgreSQL | Structured data | Relational integrity for verifiable facts | NoSQL (loses relational guarantees) |
| MCP | Live fetch/search | Fresh official-source retrieval | Static LLM memory (stale, unsafe) |
| Hugging Face | Embeddings + rerank | Local, cost-controlled, demonstrable | API-only embeddings (cost/lock-in) |
| Docker | All services | Reproducible dev/prod parity | Bare-metal setup |

*Deployment timing (v1.6, updated):* Docker packages the **backend** app (local parity from Phase 0). The **managed-DB/vector** part of the "leave the laptop early" goal was pulled forward: **PostgreSQL (Neon)** and **Qdrant Cloud** are both managed cloud services from **Phase 0**, not local containers — this partially resolves the earlier ⚠️ NOT YET DEFINED provider choice for DB/vector. A **minimal cloud runtime for the backend app itself** (containerized app + public endpoint + managed object storage) still lands at **end of Phase 2** (§22); **full production hardening = Phase 5**, **SaaS-scale managed infra = Phase 6**. Backend-hosting provider + object storage: ⚠️ NOT YET DEFINED — needs decision.

*LLM provider & quota (Amended 2026-10-25, v1.7):* generation runs on **Google Gemini (`gemini-2.5-flash`) on the free tier**, with an **observed limit of about 20 requests/day per project** (quota is per project, not per API key). The project stays on the free tier until feature 006, where the paid-tier decision is taken (**ADR-0012**). All LLM calls pass through **one central budget** (ADR-0014, feature 003) — *delivered and deployed 2026-11-29 (v1.10)*: a configurable daily allowance per request type, an 8-of-20 default reserve for user-facing work, and four priority classes (user-facing, one-off backfill, scheduled monitoring, candidate validation). *Drift to reconcile:* the implementation also calls Gemini for embeddings (live smoke test `test_gemini_embedding_reachable`), which departs from A2 and the Hugging Face row above; the decision is recorded under §46 ⚠️.

*Agent framework (Amended 2026-10-27, v1.8, ADR-0015):* the OpenAI Agents SDK row above was **not implemented in Phases 1–5** — `backend/pyproject.toml` has no `openai-agents` dependency (first flagged in `specs/002-source-monitoring-hardening/research.md`, but no decision was recorded then). The row stands: **feature 011** builds all five agents on the OpenAI Agents SDK, using Gemini through its OpenAI-compatible endpoint, while LangGraph stays the workflow engine and LangChain the tools/RAG glue. The LangChain dependency is declared but not yet imported anywhere; 011 decides where it is genuinely used. The embeddings-provider question (§46 ⚠️ 2) is decided in the **004** spec.

*Embeddings (Amended 2026-12-07, v1.11, feature 004, decision R-1):* embeddings **stay on Gemini** (`models/gemini-embedding-001`, 768 dimensions); no cost or quality case was found to switch, so A2 and the Hugging Face row above describe the original plan, not the running system. Every embedding call passes the 003 budget (request type `embed`; the confirmation step uses the backfill class). A page's chunks are sent in batches of at most **100 texts** (`EMBED_BATCH_MAX`): the limit Google documents for a batch-embedding request (`BatchEmbedTextRequest`, "the current limit is 100 texts"); the `batchEmbedContents` page states no number, so the code keeps it as one named constant. Closes §46 ⚠️ 2.

*Hosting as built (Amended 2026-11-21, v1.9 — records a choice made in Phase 2 and never written here):* the backend runs on one **Oracle Cloud "Always Free" VM** (Ampere A1, Frankfurt region, Oracle Linux 9) as two containers under **rootful Podman** (`podman-compose`): the FastAPI backend, bound to `127.0.0.1:8000`, and **Caddy** as the only public listener (HTTPS with Caddy's internal CA, because there is no domain yet). PostgreSQL is **Neon** and vectors are **Qdrant Cloud**. Uploaded documents live in a Podman volume on the VM with **no backup** — the "managed object storage" of §22 Phase 2 is **not** in place (§48 ⚠️). Operating facts — `sudo` for every Podman command, the two Neon URLs (direct for the owner, pooled for the app), psql 14 or newer for Neon, and how the app-role password is set — are kept in `docs/operations-hardening.md` §12–§15 and `docs/vm-deployment-notes.md`.

---

## 22. Phase / Tier Plan

Each phase ends with the repo in a **stable, contract-defined state**. Per phase, a fresh Claude Code session needs only: **Master Blueprint + that phase's spec + repo state + named contracts** — never chat history. *Within a phase, work is decomposed into **Workstreams** (§40) — the practical fresh-session boundary for the Manager/Worker workflow (§39).*

**Ordering rationale:** profile is prerequisite for everything; URL-match + Q&A deliver real personal value with the least infrastructure (no autonomous discovery); discovery reuses Phase-1 extraction+matching primitives; documents/generation depend on profile + matched scholarships; the Application/Submission Agent depends on *all* those primitives existing first (it orchestrates them), so it lands in Phase 4; live external submission is riskiest and last (Phase 6).

### Phase 0 — Foundation
- **Objective:** running skeleton + auth + contracts + eval harness scaffold.
- **Scope:** docker-compose for the FastAPI backend, connecting to **PostgreSQL via Neon** and **Qdrant Cloud** as managed services (no local Postgres/Qdrant containers; React deferred to Phase 1), auth (signup/login/logout, JWT), base schema + Alembic, OpenAPI contract, CI, `specs/` + `adr/` scaffolding; **eval-harness scaffold + CI score-gate wiring (§25.1)** — empty/placeholder suites now, real evals attach in Phase 1.
- **Outputs/contracts:** OpenAPI v0, DB schema v0, module skeleton, ADR-000..00x, **eval-suite + CI-gate skeleton**.
- **Tests:** auth unit + API, migration test, health checks; **CI runs the (initially trivial) eval gate**.
- **Acceptance/DoD:** user can sign up/log in/log out; `docker-compose up` runs the stack; CI green **with the eval score-gate active**.
- **Fresh-session artifacts:** blueprint + Phase-0 spec + empty repo.

### Phase 1 — Profile + URL Match + Q&A *(usable personal tool)*
- **Objective:** owner can maintain a profile, match a known scholarship URL, and ask grounded questions.
- **Scope:** profile CRUD + CV-import tool; `url_match` workflow (fetch→extract→normalize→match→gaps→attribute); Research/Q&A agent + RAG + MCP fetch; `hard_constraints` service + **Matching Agent (guardrailed)** + explainable result; Qdrant ingestion for fetched pages.
- **Outputs/contracts:** Requirement/Profile/Match models frozen; RAG collection schema; agent/tool interfaces; endpoints for profile, url-match, q&a.
- **Tests:** matching verdict-correctness matrix (known profile × known scholarship → expected verdict); **guardrail violation tests (hard-constraint override attempt must fail the build)**; schema-lock + evidence-required + no-guess output tests; extraction schema tests, RAG retrieval test, grounding test (no-hallucination), URL-match e2e, agent tool-call tests; **first real evals attached to the score-gate (§25.1): matching-correctness and Q&A-groundedness scores + checker-accuracy check**.
- **Acceptance/DoD:** paste a real scholarship URL → explainable verdict + gaps; ask "does it require GRE?" → grounded answer with source URL + Verified/Inferred/Unknown label.
- **Fresh-session artifacts:** blueprint + Phase-1 spec + repo (with Phase-0 contracts) + model/contract files.

### Phase 2 — Governed multi-source Discovery + verified ranked matching  *(v1.1 expanded)*
- **Objective:** "find scholarships that match me" across **approved sources**, verified and source-attributed, with a **coverage summary**.
- **Scope:** **Source Registry** (§29) + seed set of carefully researched sources (a few countries) + candidate-source flagging with **manual approval**; **multi-source Discovery Agent** (§30) using `api_connector` / `official_fetch` / `search`; **data-quality pipeline** `ingestion` (extract→normalize→classify→dedup→**verify(official)**→store→index→match, §31); **coverage service** (basic counts + gaps, §30.4); **verification + conflict-resolution services** (§32); **failure/retry** via `source_fetch_log` (§33); ranking; semantic search (Qdrant).
- **Contracts:** `source_registry` / `candidate_sources` / `source_fetch_log` / `scholarship_sources` schemas; connector interface; candidate-source schema; ranking formula; coverage summary schema.
- **Tests:** registry CRUD + governance (candidate not auto-trusted); connector contract tests (mocked); dedup + classify determinism; verification grounding; conflict-resolution policy; retry/fail logging (failed fetch ≠ "none found"); coverage counts; ranking determinism.
- **DoD:** profile-driven discovery across ≥2 source types returns **ranked, verified, source-attributed** results **plus** a coverage summary (checked/failed/gaps); a discovered new source lands as a *candidate* requiring approval, never auto-authoritative.
- **Leaving-the-laptop (end of Phase 2 — v1.6):** deploy a **minimal cloud runtime** — the containerized app with a **public endpoint**, connected to **managed DB / vector / object storage** — so the product runs independently of the local machine. This is a minimal deployable target only; full production hardening stays Phase 5 and SaaS-scale managed infra stays Phase 6. Concrete provider/services: ⚠️ NOT YET DEFINED — needs decision.
- **Fresh-session artifacts:** blueprint + Phase-2 spec + repo (Phase 0–1 contracts).

### Phase 3 — Documents + CV/SOP
- **Scope:** `doc_pipeline`, requirement-satisfaction checks, missing-item detection; `cv_gen` + `sop_gen` with `ground_check`.
- **Tests:** parse/associate, satisfaction logic, anti-fabrication tests, format-compliance.
- **DoD:** upload transcript → associated + satisfies requirement; generate CV/SOP grounded in real data only.

### Phase 4 — Planner + Tracker + Application/Submission Agent (dual-mode)
- **Objective:** end-to-end application assembly, both via buttons and via the step-by-step agent — up to an approved, ready case (no live external submit yet).
- **Scope:** `app_plan` + `submit_prep` workflows, checklist labeling, tracker, readiness; **Application/Submission Agent** orchestrating those workflows with per-step detail requests and approval gates; buttons exposing the same workflows deterministically.
- **Contracts:** application-case model, per-application progress/state model, approval-gate contract.
- **Tests:** agent step-sequencing (asks for missing item, waits for approval), workflow parity (button vs agent produce same case), readiness correctness, approval-gate enforcement (nothing advances past a gate without approval).
- **DoD:** "prepare my application" → agent walks steps, requests missing docs, gets approvals, outputs a ready case; the same steps also work as standalone buttons.
- **Fresh-session artifacts:** blueprint + Phase-4 spec + repo (Phase 0–3 contracts).

### Phase 5 — Production hardening + source monitoring & coverage analytics
- **Scope:** observability, rate limits, retries/backoff, security hardening, backups, deployment config; **`source_monitor` workflow** (scheduled re-fetch of approved sources → diff → ingestion → alerts, §35-Monitoring); **source-health monitoring**; **coverage analytics** (dashboards over `source_fetch_log`); **semi-automated candidate-source validation** (still human-approved).
- **DoD:** approved sources are re-checked on a schedule; new/changed/closed scholarships are picked up; coverage + source health are visible; stale records flagged.
- **Status (Amended 2026-10-25, v1.7):** built as feature `specs/002-source-monitoring-hardening/`, deployed to the cloud VM with HTTPS on 2026-10-19 and merged to `main`. Post-deploy checks passed (document persistence, first retention run, Neon point-in-time restore drill, Qdrant and Gemini smoke tests). *Known gap:* monitoring alone was estimated at ~48 LLM requests/day against the ~20/day free quota; stopgap = monitoring interval raised from 60 to **360 minutes** on 2026-10-25 until feature 003 governs cost (see §35).

### Phase 6 — SaaS + live assisted submission
- **Scope:** multi-tenancy enforcement, billing, plans, usage/quotas, notifications, managed infra; **wider source coverage + more connectors/countries**; per-tenant sources; **live approval-gated assisted submission** (portal field-mapping tool, final-approval gate; optional per-portal form-filling sub-agent only if justified per §8).
- **Amended 2026-10-25 (v1.7, ADR-0012):** *wider source coverage + more connectors/countries* is **pulled forward** out of Phase 6 into feature **006** (built after 003 and 004). Multi-tenancy, billing, quotas and live submission stay in Phase 6 and remain optional.

### Post-Phase-5 roadmap — feature folders 003–009 *(NEW — v1.7, 2026-10-25)*

After Phase 5 each new capability is a **numbered spec-kit feature folder** (`specs/00N-*`), not an extension of an earlier one. The order comes from the gap analysis (`docs/blueprint-gap-analysis.md` §6) and ADR-0012. **Build order: 003 → 004 → 006 → 005 → 007 → 008/009** (folder numbers are names, not the build order).

| Order | Feature | Scope (short) | Why here | Status (2026-10-25) |
|---|---|---|---|---|
| 1 | **003 quota-governance** | Central LLM budget with priority classes and a user-facing reserve; unchanged-page skip; per-source cadence; provider failures recorded but kept out of source health; deterministic extraction rules with LLM fallback and a parity check; budget visible in metrics and logs | Every later feature adds LLM load; quota must be governed first | spec, plan, tasks, ADR-0014 done; not implemented |
| 2 | **004 trustworthy-scholarship-records** | Follow detail pages; deadline, eligibility, requirements, funding; `verified` vs `listed` (ADR-0013); reclassify existing rows; storage-side country normalisation; fix or retire EACEA extraction; minimal operator restriction on source approval | Matching, Q&A and alerts are only as good as the stored record | not started |
| 3 | **006 source-coverage-at-scale** | National, regional/state and university sources in any country; jurisdiction/level modelling; bulk candidate import from official directories; fuller operator roles and approval queue; per-source extraction rules; **paid-tier decision** | Owner's product goal; pulled ahead of Phase 6 (ADR-0012) | not started |
| 4 | **005 match-any-profile** | More hard-constraint dimensions; country names and aliases; GPA normalisation; batch "match me"; ranked discovery results | Turns trustworthy data into value for any user | not started |
| 5 | **007 application-assistance** | Complete the human-approved application path | Depends on records and matching | not started |
| 6 | **008 frontend**, **009 evals & KPIs** | React + TypeScript UI; measured KPIs | UI and measurement over a trustworthy core | not started |

#### Amended build order — 2026-10-27 *(v1.8, ADR-0015)*

After the full-project audit two feature folders are added and the order is amended. **Build order: 010 → 003 → 004 → 006 → 005 → 011 → 007 → 008/009.** The table above is kept as the v1.7 record; this table supersedes its order. Features are specified, planned, tasked and implemented **one at a time**, each starting from the code as it is at that moment.

| Order | Feature | Scope added or confirmed by the audit (short) | Why here | Status (2026-10-27) |
|---|---|---|---|---|
| 1 | **010 security-hardening** *(new)* | Operator role (one operator, the owner; granted only by a server command) restricting source approve/reject, manual monitoring runs, source fetch-log reads, candidate-validation reads and the per-run source outcomes (monitoring run detail); address check on every hop of every fetch of a user-supplied or candidate URL (URL match, source approval, candidate validation); public host name required at source approval; least-privilege database role for the app; password rules and token-secret strength; upload size/type limits; `audit_log`; rollback after database errors; SMTP configured on the server; deploy current `main` to the VM | The server is public and these risks exist today | not started |
| 2 | **003 quota-governance** | As in v1.7, plus audit findings: the discovery cache is defeated by ingestion's own log rows; LLM failures in discovery leave no trace; every LLM route answers 503, not 500, when the quota is spent. Its spec, plan and tasks predate the audit and are updated before implementation | Every later feature adds LLM load | **delivered** — merged `main` 2026-11-28 (`50ff75e`), deployed 2026-11-29, 11/13 post-deploy checks PASS + 2 MANUAL (v1.10) |
| 3 | **004 trustworthy-scholarship-records** | As in v1.7 (operator restriction moved to 010), plus: funding value dropped by the normalizer; closed/expired never set; URL extraction labels its own output "verified"; duplicates; discovered records not indexed for Q&A; Qdrant chunks pile up; evidence snippet; dormant conflict policy; alert gaps; ingestion backoff; `www.` candidate duplicates; T140; embeddings decision | Matching, Q&A, alerts and agents are only as good as the record | **delivered** — deployed 2026-12-06 (`56394ec`), 10/10 deploy steps, 16/19 post-deploy checks PASS + 3 MANUAL; `main` at `4492f80` on 2026-12-07 (v1.11) |
| 4 | **006 source-coverage-at-scale** | As in v1.7, plus: robots/source rules actually enforced; coverage counts only sources actually fetched; universities/providers coverage; all query dimensions; search channel within (or by amending) ADR-0005; **paid-tier decision** | Owner's coverage goal (ADR-0012) | not started |
| 5 | **005 match-any-profile** | As in v1.7, plus: "Possibly" verdict reachable; exclusions change the verdict; "Inferred" outcome; soft-evidence check; required documents and remaining actions filled; latest match only; missing test scores give unknown, not fail; profile fields (PRD FR-PROFILE-2); semantic search; free-text GPA values | Correct verdicts before agents use them | not started |
| 6 | **011 agent-layer** *(new)* | All five agents on the OpenAI Agents SDK; Main Agent through a chat route with FR-ROUTE clarification; Q&A live fetch and numeric grounding; MCP; LangGraph checkpoints and HITL pauses; per-intent response schemas with next action; `url_match` normalize node; invalid-JSON retry | Agents need correct tools (003–005) and the paid-tier decision (006) | not started |
| 7 | **007 application-assistance** | As in v1.7, plus: CV/SOP grounding accepts requirement text as a user fact (fix within ADR-0003); empty drafts pass; SOP questions never created; Europass format; download routes; other material types; due dates; the Application agent requests missing documents and asks for approval at each step | Builds on the 011 agents | not started |
| 8 | **008 frontend**, **009 evals & KPIs** | As in v1.7, plus: long operations as background jobs (A7); KPI-3…6 exposed; checker-accuracy, extraction, discovery and verification evals; RAG tests; ratified eval thresholds; real-model evals | UI and measurement over a trustworthy core | not started |

**Status update 2026-11-21 (v1.9):** **010 is done** — merged to `main` on 2026-11-02 (`33eeabd`), deployed on 2026-11-20, eight of eight post-deploy checks passed (record: `docs/operations-hardening.md` §13). Two defects found in production were fixed on the follow-up branch `fix/010-post-deploy`: Neon rejects psql's `\password` (010 spec D-5), and a Gmail App Password copied from Google's page can contain non-breaking spaces. **Next in the order: 003.**

A small **housekeeping** change (no spec, no new capability) runs before 010: correct the task checkboxes the audit found wrong, add `GEMINI_API_KEY` to `.env.example`, fix the Deep CI workflow settings, and run database tests on a disposable local Postgres instead of the shared database.

**Status update 2026-11-30 (v1.10):** **003 is done** — merged to `main` on 2026-11-28 (`50ff75e`; CI #154, 1994 tests passed, 1 skipped), deployed on 2026-11-29, 11 of 13 post-deploy checks passed (checks 7 and 13 MANUAL: the e-mail check last passed under 010 on 2026-11-21, the start-up configuration log line was confirmed by hand on 2026-11-29); deployment record and an owner password-reset procedure added to the runbook on 2026-11-30 (`a5f9418`). Two owner follow-ups are still open and non-blocking: enabling the deterministic extraction rules shipped disabled (tasks T319-T321), and the `MONITORING_INTERVAL_MINUTES` 360→60 decision, due about one week after deploy (~2026-12-06, task T326). **Next in the order: 004.**

**Status update 2026-12-07 (v1.11):** **004 is done** — five batches, each run in full on Linux with Postgres 16, `pip-audit` and the eval gate independently of the developer before it reached the branch; deployed on 2026-12-06 21:19 UTC with `deploy.ps1` (`56394ec`); the owner role applied `b4e7a91c3d52 → d7f3a1b8c906`; every automated post-deploy check passed (checks 7, 13 and 19 manual; 13 and 19 met by the script's own start-up-log step). The close-out commit `4492f80` (CI green) is on `main`; its maintenance and deploy-tool fixes (T591, T592) run from the next deploy. Record: `docs/operations-hardening.md` §13, "004 deployment record". *Dated notes on the rows above (2026-12-07, original text kept):* the v1.7 row's "fix or retire EACEA extraction" and the 2026-10-27 row's "T140" were already resolved by feature 002 (the discovery agent had fetched the domain homepage instead of the listing page, defect T140); 004 re-verified this against production on 2026-12-04 and did no EACEA work (004 spec D-1). The "embeddings decision" is closed by R-1 (§21). The v1.7 row's "minimal operator restriction on source approval" was delivered by 010. **Next in the order: 006.**

---

## 23. Spec-Driven Development Model

**Specs are executable artifacts, not after-the-fact docs.** They live in `specs/` in the repo:
```
specs/
  blueprint/           # this document (v1.0)
  phase-0/ ... phase-6/ # per-phase spec: objective, scope, contracts, acceptance
  contracts/           # OpenAPI, JSON schemas (Requirement, Profile, Match, ...)
  adr/                 # architecture decision records
```
Flow: **Requirement → Spec → Design → Implementation → Tests → Acceptance → Verification.** Each acceptance criterion traces to a requirement id; each GitHub issue cites its spec section; implementation PRs reference the issue + spec. A phase is "done" only when its spec's acceptance table is fully green.

*As practised (Amended 2026-10-27, v1.8, ADR-0015):* the repo uses spec-kit feature folders `specs/00N-<name>/` (spec, plan, research, data-model, contracts, tasks) with ADRs in `adr/` at the repo root, not the `phase-N/` layout above. Three rules apply to every feature spec from 010 onward:
1. **Entry-point rule** — every user-facing capability is reachable from an entry point (an API route, the scheduler, or an operator CLI command) and has a test that starts from that entry point; internal helpers must be called by something reachable. *(The Phase 1 Main Agent passed its tests while no route reached it.)*
2. **Deviation stop rule** — if research finds that the code or plan differs from this blueprint or the PRD, work stops and the owner decides before anything is built, and the decision is recorded here and in the PRD. *(The missing OpenAI Agents SDK was noticed in 002 research, but no decision was taken.)*
3. **Pre-flight** — before `/sp.specify`, the manager reads the related specs, ADRs and prior sessions; the owner verifies the relevant audit findings with read-only commands; assumptions are listed and approved.

---

## 24. GitHub Issue Decomposition

Model: **Phase → Milestone → Epic → Issue → Task → Test → Acceptance Criteria.** Every issue is self-contained (no prior conversation needed).

**Example Issue 1 — `[P1][url-match] Requirement extraction tool`**
- **Objective:** extract normalized requirements from fetched scholarship page text.
- **Scope:** implement `extract_requirements` tool (LLM structured output → schema-validated `Requirement[]`).
- **Dependencies:** Phase-0 `Requirement` model; `web_fetch` tool.
- **Files:** `tools/extract.py`, `models/requirement.py`, `tests/tools/test_extract.py`.
- **Behavior:** given page text, return schema-valid `Requirement[]` with `category`, `mandatory`, `confidence`; invalid JSON triggers one retry then error.
- **Tests:** schema validation; known-page fixture → expected fields; malformed-input handling.
- **Acceptance/DoD:** ≥N fixtures pass; 100% outputs schema-valid; no network in unit tests (mocked).

**Example Issue 2 — `[P1][matching] Explainable matching service`**
- **Objective:** produce the §18 verdict object from Profile × Requirement[].
- **Files:** `services/matching.py`, `models/match.py`, `tests/services/test_matching.py`.
- **Behavior:** deterministic rules for hard criteria; LLM tool only for fuzzy, output labeled `inferred`; never returns bare percentage.
- **Acceptance/DoD:** verdict correct on fixture matrix (eligible/failed/unknown); every criterion categorized; missing docs listed.

**Example Issue 3 — `[P1][qa] Grounded Q&A endpoint`**
- **Objective:** answer a scholarship question grounded via RAG, escalating to live fetch when context is weak.
- **Files:** `agents/research_qa/`, `rag/`, `api/qa.py`, `tests/agents/test_qa_grounding.py`.
- **Behavior:** retrieve → grounding-check → if weak, MCP fetch → answer with source URL + date + Verified/Inferred/Unknown.
- **Acceptance/DoD:** answers cite a source; unsupported claims labeled Unknown, never fabricated; grounding test passes.

**Example Issue 4 — `[P2][sources] Source Registry + governed access`**
- **Objective:** governed store of trusted sources with rules + reliability, and the only access path connectors may use.
- **Scope:** `source_registry` table + `source_registry` service (CRUD, filter by country/type, mark status); connectors must resolve a `source_id` before fetching.
- **Files:** `services/source_registry.py`, `sources/registry.py`, `models/source.py`, migration, `tests/services/test_source_registry.py`.
- **Behavior:** connectors reject any fetch whose `source_id` isn't `active` in the registry; discovered new sources are written to `candidate_sources` as `pending`, never used as authoritative.
- **Tests:** CRUD; filter; governance (candidate not usable until approved); disabled source blocks fetch.
- **Acceptance/DoD:** seed registry loads; a `pending` candidate cannot be fetched-as-authoritative; approval promotes it to `active`.

**Example Issue 5 — `[P2][discovery] Multi-source ingestion pipeline with provenance + retry`**
- **Objective:** turn a candidate pool into verified, stored, source-attributed scholarships.
- **Scope:** `ingestion` workflow (extract→normalize→classify→dedup→verify→store→index); write `scholarship_sources` provenance; log every fetch to `source_fetch_log` with retry policy.
- **Files:** `workflows/ingestion/`, `services/{normalize,classify,dedup,verification,conflict_resolution}.py`, `tests/workflows/test_ingestion.py`.
- **Behavior:** a failed/timed-out source is logged + retried per policy and surfaced as a coverage gap — **never** silently dropped; conflicting facts resolved by policy (official/current preferred); unverifiable facts stored as `unverified`, not guessed.
- **Tests:** dedup determinism; classify labels; verification sets status; conflict policy; failed fetch → logged + retried + gap (not "none found").
- **Acceptance/DoD:** pipeline produces verified records with provenance; coverage summary reflects checked/failed/gaps; anti-hallucination tests pass.

---

## 25. Testing Strategy (mapped to phases)

| Test type | Where | Phase |
|---|---|---|
| Unit | services, tools, models | all |
| API | routers/endpoints | 0+ |
| Agent | tool-calls, handoffs, routing | 1,2 |
| Tool | extraction/parse contracts | 1+ |
| RAG/retrieval | recall + metadata filter | 1,2 |
| Matching | verdict correctness matrix + **guardrail enforcement (hard-constraint lock never overridden)** | 1 |
| Document | parse/associate/satisfy | 3 |
| Anti-hallucination | grounding + no-fabrication + conflict policy | 1,2,3 |
| Source governance | candidate-not-auto-trusted, disabled blocks fetch | 2 |
| Connector contracts | per-source I/O, mocked | 2+ |
| Ingestion / data-quality | classify, dedup, verify, provenance | 2 |
| Failure/retry | failed fetch → logged + retried, not "none" | 2,5 |
| Coverage | counts + gaps correctness | 2,5 |
| Response schemas | per-intent schema conformance | 1,2 |
| Monitoring | scheduled re-fetch + diff | 5 |
| E2E | url-match, discovery, app-prep | 1,2,4 |
| Security | authz, isolation, input validation | 0,5 |

### 25.1 Evals & the Checker *(NEW — v1.6)*

**Distinct from §25 Testing.** Tests are **pass/fail** on fixed cases. **Evals are a scored grading system** for agent outputs, and they gate change:

- **(a) Outputs are graded.** Agent outputs get quality **scores**, not just pass/fail — reusing existing targets: Matching verdict correctness (§7.5, §25), Q&A groundedness/evidence (§25, §34), extraction & verification quality (§31, §32).
- **(b) The checker is itself graded.** The grader/checker's own accuracy is measured against a trusted labeled set, so we can **trust the checker** before trusting its scores.
- **(c) Score-regression gate (CI).** Every code change runs the eval suite; **a change that lowers scores is blocked** in CI. The existing **build-breaking guardrail rule** (hard-constraint lock, §7.5, §25) becomes one **input** to this gate — the gate is broader (scores), the guardrail is absolute (hard fail).
- **Relationship:** per-phase tests (§25) stay as-is; **evals sit above them** as a scored quality layer + merge gate.
- **Timing:** the eval harness + CI score-gate are **established early (Phase 0/1)**, not deferred — so quality is measured from the first agent capability onward (see §22 Phase 0 & Phase 1).
- **Thresholds/targets:** ⚠️ NOT YET DEFINED — needs decision (minimum scores, regression tolerance, checker-accuracy bar).

No new agent; evals are a verification/CI concern (harness §9.1), implemented as a suite + gate.

---

## 26. MVP → Production → SaaS Evolution

- **After MVP (Production):** observability, retries/backoff, caching, rate limits, backups, security hardening, deployment.
- **SaaS (separate future phase):** multi-tenancy enforcement, user isolation guarantees, production auth (OAuth/RBAC), billing, subscription plans, quotas, monitoring/analytics, notifications, and **live approval-gated assisted submission** (the Application/Submission Agent's orchestration + approvals ship earlier in Phase 4; only the live external send is here).
- **Kept out of MVP on purpose** so the first version stays small in scope, strong in architecture.

---

## 27. Assumptions & Open Decisions

- **A1:** Discovery and Research/Q&A kept as separate agents; mergeable into one dual-mode agent if agent count must shrink.
- **A2:** Embeddings default to a local HF model; swap to API embeddings is a config change.
- **A3:** Reranker off by default (flag) to control cost/latency.
- **A4:** Component library (shadcn/ui vs MUI) decided in Phase 0.
- **A5:** MCP servers = a web-fetch + a search server; specific providers chosen in Phase 1.
- **A6:** File storage = local FS in MVP, S3-compatible interface for later.
- **A7:** Async job pattern (submit + poll/stream) for long agent/workflow calls.
- **A8:** Application/Submission is one agent orchestrating shared workflows in agentic mode, with the same workflows exposed as deterministic buttons. Live external submission is Phase 6; a per-portal form-filling sub-agent is added only if portals prove too heterogeneous for a tool.
- **A9 (v1.1):** Discovery is registry-driven and multi-source but stays **one agent**; each source is a connector/tool, each pipeline step a service/workflow. No per-source agents.
- **A10 (v1.1):** Source approval is **human-governed** — MVP uses manual approval of candidate sources; semi-automated validation (still human-confirmed) is a later phase. The LLM never self-authorizes a source.
- **A11 (v1.1):** MVP seeds a **small, carefully researched registry** (a few countries/types) — not an exhaustive world list. Coverage grows by adding registry entries, not by rewriting architecture.
- **A12 (v1.1):** Coverage is reported as *measured* (checked/failed/gaps), never asserted as complete.
- **A13 (v1.3):** Matching is a **guardrailed agent**, not a pure rule-based service. Hard constraints and exclusions are computed deterministically and passed to the agent as locked, read-only context; the agent reasons only over soft preferences and fuzzy criteria. This trades a small amount of determinism for reasoning quality on ambiguous criteria, guarded against by schema-lock, evidence-required, and no-guess output guardrails plus a mandatory hard-constraint regression test matrix (§25).
- **A14 (v1.7, ADR-0012):** the project stays on the **free LLM tier** (observed ~20 requests/day for `gemini-2.5-flash`, per project) until feature 006, where the paid-tier decision is taken. Accuracy is never traded for cost: no lighter model and no skipped verification to save quota.
- **A15 (v1.7, ADR-0013):** **"verified" means confirmed on the scholarship's own official page with a deadline and eligibility present.** A record seen only on a listing page gets the weaker status **`listed`**. Existing records are reclassified in feature 004.
- **A16 (v1.7, ADR-0014):** every LLM call goes through **one central budget** with priority classes (user-facing, one-off backfill, scheduled monitoring, candidate validation) and a reserve for user-facing work. Background work is deferred, never failed, when the reserve is reached; students get a clear "temporarily unavailable, try after <time>" answer, never a server error or a false "not eligible". Provider failures (quota, outage, unparseable response) never mark a source as failing.
- **A17 (v1.7, ADR-0012):** source approval is restricted to **operators** (not any logged-in user); minimal restriction in feature 004, fuller roles and a review queue in feature 006. A10 (human-governed approval) is unchanged. *(v1.9)* the restriction covers approve, reject, manually started monitoring runs, source fetch-log reads, monitoring run detail (per-source outcomes) and candidate-validation reads; operator status is granted and revoked only by a command on the server.
- **A18 (v1.7):** A11 ("small seed registry") still describes the MVP, but **large-scale expansion is now scheduled** as feature 006 instead of Phase 6 (ADR-0012).
- **A19 (v1.8, ADR-0015):** all **five** agents are implemented on the **OpenAI Agents SDK** (as §21 and `specs/001-scholarship-mvp/research.md` D1 state), with Gemini through its OpenAI-compatible endpoint, in feature 011. LangGraph remains the workflow engine and LangChain the tools/RAG glue. Behaviour contracts (§7, Part B) are unchanged.
- **A20 (v1.8, ADR-0015):** the security gaps against §19 are closed in feature **010, before** any other remaining feature. The operator restriction of A17, as widened in v1.9, moves from 004 to 010; fuller roles and a review queue stay in 006.
- **A21 (v1.8):** the entry-point rule, the deviation stop rule and the pre-flight (§23) apply to every feature spec from 010 onward.
- **A22 (v1.9, ADR-0016):** there is **one operator — the owner** — and operator status is set **only by a command run on the server**. The operator-only set is six capabilities (§19). Fuller roles and a review queue remain in feature 006 (A17 unchanged).
- **A23 (v1.9, ADR-0016):** every fetch of a user-supplied or third-party URL checks **each redirect hop** and connects only to a checked public address. This supersedes the redirect residual risk accepted in ADR-0010 / ADR-0011.
- **A24 (v1.9, ADR-0016):** the app uses a **least-privilege database role** (`scholarship_app`, pooled URL); migrations use the **owner** role over the direct URL and are never run by the app. On Neon the role's password is set with `ALTER ROLE … WITH PASSWORD` sent over stdin (Neon rejects pre-hashed passwords; 010 spec D-5).
- **A25 (v1.9, ADR-0016):** e-mail alerts go through the **owner's Gmail account with an App Password** over STARTTLS with certificate verification. A move to a transactional mail service is a later decision, not needed for one owner.
- **A26 (v1.10, ADR-0014, as built):** every LLM call passes through **one central budget** (`app.core.llm_gate`) with four priority classes and a configurable reserve for user-facing work (8 of 20 by default); background work is **deferred and counted, never failed**. A content **fingerprint** (noise-insensitive to markup) skips the LLM call when a monitored page has not changed, with a forced full re-check at least every 7 days. Per-source **cadence** derives from the source's declared update frequency, with operator overrides. A provider failure (quota, outage, unparseable response) is recorded on a distinct `outcome`, never marks a source as failing, and every LLM-backed route answers it with HTTP 503 and a retry time, never 500 — this widens A16/ADR-0014's original "allowance spent" case to any provider failure (003 spec D-2). A refused `classify` call enqueues the record in a small **pending-classification queue**, drained later under the backfill class, filling only dimensions still unknown. Source-specific **deterministic extraction rules** are built and tested but ship **disabled** (owner approval pending). Model names come from configuration, defaulting to today's names, so no model changed by this feature (ADR-0012 keeps that decision at feature 006). The operator reads all of this read-only at `GET /monitoring/budget` (built on 010's `require_operator`).
- **A27 (v1.11, ADR-0013, ADR-0017):** a record becomes **`verified` only through one writer** (`promote_to_verified`, enforced by a static test), after the confirmation step found its **own page** from a listing link whose text names it, inside the source's registry domain and path prefixes (never by the LLM, never by guessing), fetched it, and grounded a deadline (a date, or a stated rolling / not-applicable state) and at least one `known` eligibility requirement by **verbatim quotes re-found in the page** by `ground_check` at 1.0. The model's own confidence is ignored. A page cut off at the model input limit, an off-domain detail link or an ambiguous match leaves the record `listed`. Re-sighting on a listing never verifies (ADR-0009, amended 2026-12-04).
- **A28 (v1.11, decision R-4):** `scholarships.country` is the **host / study-destination country**, stored as ISO 3166-1 alpha-2 codes; eligible nationalities are `nationality` requirements. Group names are kept as text and never expanded; legacy values are kept in `country_raw` and never mapped by guessing. Alias matching of users' input stays in feature 005.
- **A29 (v1.11, decision D-2):** a listing-created record's **Q&A chunks come only from its own confirmed page**, indexed by the confirmation step under the backfill class; a record whose page is never found is not indexed, and Q&A answers Unknown for it. Each re-ingest replaces a page's chunks by a generation token (new points are written before old ones are deleted, so a failure never empties the index); chunks carry `section_type`, `degree_level`, `country`, `generation` and `ingested_at`; an unknown value is an absent key, because Qdrant does not keep null payload values (§50).
- **A30 (v1.11, decision R-3):** a production deploy is **one command** from the owner's machine (`scripts/deploy/deploy.ps1`): it performs the runbook procedure unchanged, prints PASS or FAIL per step, stops at the first failure with the rollback command, then runs the post-deploy checks. On Windows it needs `ssh` on the PowerShell 7 path and a `~/.ssh/config` entry for the VM key (runbook §18).

---

## 28. Requirements Coverage Audit

| Check | Status | Where |
|---|:--:|---|
| Every major requirement covered | ✅ | whole doc |
| No user workflow missing | ✅ | §3, §5 |
| No unnecessary agents / sub-agents | ✅ (5 agents, each justified) | §7–9 (matrix) |
| No unjustified technology | ✅ | §21 |
| React+TS, no Streamlit main UI | ✅ | §5 |
| FastAPI modular monolith | ✅ | §6 |
| Qdrant / Postgres / files boundaries explicit | ✅ | §13 |
| RAG proper; MCP justified | ✅ | §12, §15 |
| Auth + authorization + user isolation | ✅ | §19, §20 |
| BS / MS / PhD supported | ✅ | §2, §14 |
| Discovery, URL-match, profile-match, Q&A, official research | ✅ | §3,7,15,18 |
| Documents + CV/SOP grounded (no fabrication) | ✅ | §16 |
| Planning + preparation + tracker | ✅ | §17 |
| Application/Submission agent (step-by-step, asks details, approval-gated) | ✅ | §7.4, §17, §22 |
| Dual-mode: agentic **and** deterministic button-driven (no duplicated logic) | ✅ | §7.4, §10, §17 |
| Future live submission w/ mandatory human approval | ✅ | §17, §22, §26 |
| Phase independence; specs as artifacts | ✅ | §22, §23 |
| GitHub issue decomposition + Phase-1 examples | ✅ | §24 |
| MVP → Production → SaaS as separate future work | ✅ | §26 |
| Anti-hallucination (Verified/Inferred/Unknown) + conflict policy | ✅ | §7,12,16,18,32 |
| Agentic skill without artificial complexity | ✅ | §7–9 |
| **v1.1** Governed multi-source discovery, no single-provider reliance | ✅ | §29,30 |
| **v1.1** Source Registry + controlled expansion (human-approved) | ✅ | §29 |
| **v1.1** Official source = final authority; provenance preserved | ✅ | §32 |
| **v1.1** Measurable coverage (checked/failed/gaps), no completeness claim | ✅ | §30.4 |
| **v1.1** Failure/retry: failed fetch ≠ "none found" | ✅ | §33 |
| **v1.1** Data-quality pipeline (classify + dedup added) | ✅ | §31 |
| **v1.1** Structured per-intent response schemas | ✅ | §34 |
| **v1.1** Monitoring designed, deferred to later phase | ✅ | §35, §22-P5 |
| **v1.1** No new agent added; discovery stays one agent | ✅ | §7.3, §9 |
| **v1.3** Matching upgraded to guardrailed agent; hard constraints rule-locked; agent count now 5 | ✅ | §7.5, §9, §18 |

*Audit note (Amended 2026-10-27, v1.8):* the ✅ marks above are design-time claims. The full-project audit checked all 31 against the code, and the code agrees with 11 of them (`docs/full-project-audit.md` P2.2, rows B-60…B-90, and §17 item 9). The remaining gaps are scheduled in the §22 amended build order.

---

## 29. Source Registry & Governance *(NEW — v1.1)*

**Why:** a general LLM/search can't be trusted to know or authorize every scholarship source. Coverage and trust must be **human-governed**. **Where:** `services/source_registry` + `sources/` + Postgres `source_registry` / `candidate_sources`. **Phase:** MVP-minimal in Phase 2; scales later. **Classification:** Service + DB (not an agent).

**Governed split:**
- **Human defines:** trusted sources, categories, boundaries, per-source rules, verification rules, extraction requirements, update frequency, reliability level.
- **AI does at runtime:** retrieve, extract, filter, normalize, classify, dedup, verify, store, match, reason — **only over approved sources**. It never self-authorizes a domain as authoritative.

**Registry entry (schema in §14 `source_registry`):** id, name, organization, country, region, type (gov / national-education / university / department / provider / foundation / NGO / embassy / international-org / research / API / approved-aggregator), official_status, domain, access_method (api/mcp/web), discovery_role, verification_role, reliability_level, update_frequency, status, extraction_rules, constraints, last_checked_at, last_success_at, notes.

**Controlled expansion (candidate → approved):**
```
Approved Registry ──► Runtime Discovery ──► {Approved source: use per rules}
                                        └──► {Candidate source (pending)} ──► source_validate workflow
                                                     reachability + type + reliability checks
                                                              ▼ [HUMAN APPROVAL GATE]
                                                        promote to Approved
```
A newly discovered source is **never** authoritative until approved. MVP = manual approval; Phase 5 = semi-automated checks, still human-confirmed.

*Amended 2026-11-20 (v1.9, feature 010):* the operator restriction is **delivered** — see §19 for the six operator-only capabilities and A22. *Amended 2026-10-25 (v1.7, ADR-0012):* the approval gate is restricted to **operators**. As built in Phase 5, any logged-in user could approve or reject a candidate source, and signup is open. Minimal operator restriction ships in feature 004; fuller roles and an approval queue in feature 006. *Coverage target:* the registry must grow to **national, regional/state and individual-university** sources in **any country** (any user, not one profile), discovered through official directories and validated candidates, never through unofficial pages as facts (feature 006).

---

## 30. Multi-Source Discovery & Coverage Engine *(NEW — v1.1)*

**Why:** maximize *practical* coverage without single-provider reliance. **Where:** Discovery Agent (§7.3) + `sources/` connectors + `coverage` service. **Phase:** Phase 2 (seed), Phase 5 (analytics). **Classification:** Agent (orchestration) + Tools (connectors) + Service (coverage).

**30.1 Channels (combined per registry):** approved scholarship APIs · MCP-connected services · approved search tools · official gov/national sources · university (+ department) pages · provider/foundation sites · research/fellowship sources · carefully selected trusted aggregators (signal only).

**30.2 Rule — no per-source agents:** each channel is a **connector/tool**; combining/dedup/verify are **services/workflows**. One Discovery Agent orchestrates.

**30.3 Exhaustive (systematic) search strategy:** the agent builds a **query plan** across dimensions — country · university · degree level · field · nationality · funding type · intake · academic/language requirements · scholarship type (gov/university/provider) · research/fellowship · current & upcoming deadlines — rather than one generic query like *"scholarships for Pakistani students."* Multiple targeted strategies run through approved tools.

*Amended 2026-10-25 (v1.7):* the country dimension must match **names and aliases** (for example "USA", "US", "United States", local-language names, and demonyms such as "Pakistani" for nationality) through a deterministic alias table with ISO codes as the canonical form, applied to both user input and stored values. As built, the filter compared exact strings, so "Germany" matched nothing. Storage-side normalisation: feature 004; alias matching: feature 005.

*Amended 2026-12-07 (v1.11, feature 004, R-4):* storage-side normalisation is **delivered** for the host country (A28): new values are mapped case-insensitively to ISO codes through a table in code that 005's alias matching can reuse; nationality stays a requirement, never a country. Alias matching of users' input remains feature 005.

**30.4 Coverage engine (measurable, not guaranteed):** derived from `source_registry` + `source_fetch_log`, exposes per country/region: configured sources · active sources · successfully checked · failed · last checked · **countries covered · universities covered · providers covered** · newly discovered candidates · verified opportunities · **coverage gaps**. Coverage spans both high-visibility destinations and **less-obvious countries/regions** (e.g., China, Norway, Morocco, other European/African/Asian/Middle-Eastern/Americas/Oceania sources). The UI states coverage as *measured*, and never claims "no scholarship missed" or 100% global coverage.

```
Registry (per country/type) ─► Discovery Agent ─► [API | official | search] connectors
        │                                                   │
        └─────────────── coverage service ◄── source_fetch_log (ok/fail/last_checked)
                                   ▼
                 Coverage summary: checked / failed / gaps  ─► UI
```

---

## 31. Data-Quality Pipeline *(EXPANDED — v1.1)*

**Why:** raw candidates from many sources need controlled, provenance-preserving processing. **Where:** `ingestion` workflow (§10) + supporting services. **Phase:** Phase 2. **Classification:** Workflow + Services (+ extraction/classify tools).

```
DISCOVER → EXTRACT → NORMALIZE → CLASSIFY → DEDUPLICATE → VERIFY(official) → STORE → INDEX → MATCH
   provenance (source_id, url, fetched_at) carried at every step
```
- **Classify (new):** degree level, funding type, provider type, country, field — rules + LLM tool for fuzzy.
- **Deduplicate (new):** deterministic keys (name+university+intake) + vector similarity threshold for near-dupes.
- **Validation rules:** required fields (name, degree_level, country, at least one official source, deadline-or-status) must be present/typed before `STORE`; missing required fields → held as incomplete, flagged, not published as fact.
- *Amended 2026-12-07 (v1.11, feature 004, deviation D-2):* **INDEX** does not run for every ingested record. A listing-created record is indexed only when the confirmation step finds and fetches its **own page** (A29), because the listing page, or the source homepage stored as its URL, is not the record's page and would put unrelated text behind its Q&A answers. URL match still indexes the page the user gave.
- *Amended 2026-12-07 (v1.11, feature 004):* **DEDUPLICATE** uses one shared name key (`core/names.py`: case, accents and spacing folded) for exact matches; a record that is only similar gets a `_possible_duplicate_of` marker and is never merged by guess (plan decision OQ-7). Existing duplicates are merged by the operator command `merge_duplicates` (dry-run by default; production had 0 groups on 2026-12-07).

---

## 32. Verification, Evidence & Conflict Resolution *(NEW — v1.1)*

**Why:** third-party data is a signal; the **official source is the final authority**. **Where:** `verification` + `conflict_resolution` services, reusing the Research/Q&A agent's grounding decision. **Phase:** Phase 2. **Classification:** Service (+ agent grounding).

- **Provenance on every record:** `scholarship_sources` stores source_id, url, retrieved_at, verified_at, verification_status (verified / unverified / conflicting), reliability, evidence_snippet.
- **Lifecycle/freshness status (v1.2, first-class):** each scholarship carries `lifecycle_status` ∈ `newly_discovered · verified · unverified · updated · expired · closed · reopened · stale · source_unavailable`, plus `retrieved_at` / `last_verified_at` / `deadline`. Freshness is a first-class field, not an afterthought.
- **Meaning of `verified` (Amended 2026-10-25, v1.7, ADR-0013):** `verified` requires that the scholarship's **own official page** was read and that a **deadline and eligibility** are present. A record only re-sighted on an approved listing page is **`listed`**, a weaker status, and is shown as such. This tightens ADR-0009, under which a re-sighting on a listing counted as confirmation; at the time of the gap analysis all 34 stored records were marked verified while none had a deadline. Implemented in feature 004.
- *Delivered 2026-12-07 (v1.11, feature 004, ADR-0017):* the rule above is enforced (A27). The migration reclassified every stored `verified` row to `listed` (production: 56 listed and 1 unverified, 0 verified), and records are promoted one by one as the scheduled confirmation step succeeds. Its dry-run on 2026-12-07 found the own page of 28 of the 56 listed records (HEC); the other 28 have no detail link (17) or only an off-domain one (11, EACEA) and stay `listed`. Every stored fact keeps its evidence quote (`evidence_snippet`); the conflict policy runs on the live monitoring and confirmation paths (it was dormant before); a past deadline sets `expired` and a grounded closing sentence sets `closed`; a provider or fetch failure changes no record.
- **Rule:** the system never presents unsupported claims as fact. If official info can't be confirmed → mark **unverified / could-not-confirm**, don't invent or guess. It does not invent facts, eligibility, spouse/dependent policy, funding, or deadlines.
- **Conflict-resolution policy (when sources disagree):** prefer **official over third-party**, **more-recent over older**, **higher-reliability over lower**; if still unresolved → mark **conflicting** and surface both with sources rather than picking silently.

---

## 33. Failure & Retry Strategy *(NEW — v1.1)*

**Why:** a failed fetch must never masquerade as "no scholarship found." **Where:** `sources/` retry policy + `source_fetch_log`. **Phase:** Phase 2 (basic), Phase 5 (health monitoring). **Classification:** Service / cross-cutting.

| Failure | Handling |
|---|---|
| Source unavailable / timeout | log `fail/timeout`, retry per policy (backoff, capped), mark source `failing` after N |
| API / MCP tool error | log, retry; if persistent, flag source health, surface as coverage gap |
| Page structure changed / extraction fails | log, keep prior record, flag for re-check; never overwrite good data with empty |
| Verification fails | store as `unverified`, do not publish as fact |
| Scholarship can't be confirmed | present as *could-not-confirm*, not absent |
| LLM provider failure during extraction/validation (quota exhausted, outage, unparseable response) — *v1.7, ADR-0014; delivered v1.10* | record a **provider outcome** in `source_fetch_log` (not a site failure); do **not** count it toward the source's failure streak or health; keep existing records unchanged; back off until the provider's retry time; never shown as "no scholarship found" |

Every outcome lands in `source_fetch_log`, feeding coverage (§30.4) and source health (Phase 5).

---

## 34. Structured Response Schemas *(NEW — v1.1)*

**Why:** controlled input + controlled sources demand **controlled output** — the agent must not answer free-form on scholarship facts. **Where:** `schemas/` used by agents/services. **Phase:** Phase 1 (Q&A/match), Phase 2 (discovery). **Classification:** Service + Det. code (per-intent contracts).

Principle: **CONTROLLED INPUT → CONTROLLED TOOLS/SOURCES → CONTROLLED PROCESSING → STRUCTURED OUTPUT.** Examples:

| Intent | Response schema |
|---|---|
| Eligibility? | verdict · eligibility criteria · failed criteria · missing information · conditions · evidence · official source · last_verified |
| Spouse/dependents? | verdict (Yes/No/Unclear) · policy · conditions · evidence · official source · last_verified |
| Funding/benefits? | tuition · stipend · accommodation · travel · insurance · other benefits · conditions · evidence/source · last_verified |
| Is this a match? | match strength (Strong/Possible/Not) · hard-constraint results · soft-preference results · exclusions triggered · missing info · reasons · evidence |
| How do I apply? | steps · required docs · missing docs · deadlines · official application route · next action |

Each schema is **intent-specific** — no single universal template — while every answer stays predictable, evidence-backed, and controlled. Every schema carries **evidence + official source + verification/last_verified label** so uncertainty is explicit, never hidden.

---

## 35. Continuous Monitoring *(DESIGNED NOW, BUILT LATER — v1.1)*

**Why:** approved sources change; the platform should catch new/closed/changed scholarships, not only search on demand. **Where:** `source_monitor` workflow + scheduler + notification service. **Phase:** **Phase 5** (not MVP — avoid over-engineering early). **Classification:** Workflow + scheduler (deterministic; no agent).

```
Source Registry ─► Scheduled Monitoring ─► New/Changed content ─► ingestion (§31) ─► profile re-match ─► Notify/Alert
```
Detects: newly published scholarships · changed requirements/deadlines · closing/reopening · funding changes · source failures · stale records. MVP ships the registry + fetch-log that make this a later drop-in — **no MVP monitoring load.**

*Amended 2026-10-25 (v1.7, ADR-0014, feature 003):* monitoring must be **cost-governed**. A page whose content has not changed since the last successful extraction costs **no LLM call** (fingerprint skip, plus a forced full re-check at least every 7 days and within the freshness window); each source is checked on a **cadence derived from its `update_frequency`** instead of a global timer; every LLM call passes the central budget (A16). Built Phase 5 monitoring called the LLM on every run, about 48 requests/day for 2 sources against the ~20/day free quota; until 003 ships, the monitoring interval is **360 minutes** (stopgap, 2026-10-25).

*Amended 2026-11-29 (v1.10, feature 003 delivered):* the fingerprint skip, per-source cadence and central budget above are **live in production**. The 360-minute interval is still in effect as of deploy — lowering it to 60 minutes, now that the budget gate governs cost, is a decision the owner takes about a week after deploy (A26, task T326), not an automatic change.

---

## Revision Notes — v1.0 → v1.1

| # | Change | Modified/New | Where | MVP or Future | Classification |
|---|---|---|---|---|---|
| 1 | Controlled-coverage principle | Modified | §1, §2 | MVP | principle |
| 2 | Registry-driven, multi-source discovery flow | Modified | §3.1, §4 | MVP (seed) | Agent+Tools |
| 3 | New backend modules (`sources/`, `schemas/`, services) | Modified | §6 | MVP | Service/Tool |
| 4 | Discovery Agent refined (registry-driven, one agent) | Modified | §7.3 | MVP | Agent |
| 5 | Decision-matrix rows for all new capabilities | Modified | §9 | — | mixed |
| 6 | New workflows: `ingestion`, `source_validate`, `source_monitor` | Modified | §10 | MVP (2), Future (monitor) | Workflow |
| 7 | Connectors + classify tool | Modified | §11 | MVP | Tool |
| 8 | Qdrant ≠ source of truth for fresh facts | Modified | §12 | MVP | rule |
| 9 | Registry/log/candidate/provenance tables | Modified | §13, §14 | MVP | DB |
| 10 | MCP registry-governed, multi-connector | Modified | §15 | MVP | Tool |
| 11 | Phase 2 expanded; Phase 5/6 monitoring+coverage+expansion | Modified | §22 | MVP + Future | phases |
| 12 | Phase-2 example issues (registry, ingestion) | Modified | §24 | MVP | spec |
| 13 | Testing rows for governance/ingestion/coverage/etc. | Modified | §25 | — | tests |
| 14 | Assumptions A9–A12 | Modified | §27 | — | — |
| 15 | Source Registry & Governance | **New** | §29 | MVP-minimal | Service+DB |
| 16 | Multi-Source Discovery & Coverage Engine | **New** | §30 | MVP (seed), Future (analytics) | Agent+Tool+Service |
| 17 | Data-Quality Pipeline (classify+dedup) | **New/Expanded** | §31 | MVP | Workflow+Service |
| 18 | Verification, Evidence & Conflict Resolution | **New** | §32 | MVP | Service |
| 19 | Failure & Retry Strategy | **New** | §33 | MVP (basic) | Service |
| 20 | Structured Response Schemas | **New** | §34 | MVP | Service |
| 21 | Continuous Monitoring | **New (design)** | §35 | Future (Phase 5) | Workflow+scheduler |

**Net effect:** discovery moved from "autonomous web search" to a **governed, multi-source, verified, measurable** system — with **zero new agents** and no new heavyweight infrastructure. Every addition is a service, workflow, tool/connector, DB table, or schema, each justified in §9.

---

## 36. Capability Scope Labels — MVP / Post-MVP / Production / Future *(NEW — v1.2)*

Every major capability, explicitly labeled. **MVP** = built first for personal use; **Post-MVP** = next practical increment; **Production** = hardening/scale; **Future/Advanced** = SaaS or advanced automation.

| Capability | Label |
|---|---|
| Auth + user profile | **MVP** |
| Advanced constraint-typed profile (hard/soft/exclusion/missing) | **MVP** |
| Controlled Source Registry + initial high-quality source set | **MVP** |
| MCP/API integrations (justified) | **MVP** |
| Multi-source discovery + normalization + deduplication | **MVP** |
| Official-source verification + provenance | **MVP** |
| Scholarship DB + Qdrant retrieval (justified) | **MVP** |
| Profile matching (hard/soft/exclusion) | **MVP** |
| Scholarship URL matching | **MVP** |
| Scholarship Q&A + structured responses | **MVP** |
| Basic application planning + document requirement tracking | **MVP** |
| Basic CV/SOP assistance | **MVP** |
| Coverage summary (basic counts + gaps) | **MVP** |
| Application/Submission Agent orchestration (prepare + approvals, no live send) | **Post-MVP (Phase 4)** |
| Full document intelligence (inconsistency detection at depth) | **Post-MVP** |
| Scheduled source monitoring + notifications | **Production (Phase 5)** |
| Coverage analytics dashboards + source-health | **Production (Phase 5)** |
| Semi-automated candidate-source validation | **Production (Phase 5)** |
| Large-scale source/country expansion | **Future/Advanced (Phase 6)** → *amended v1.7: pulled forward to feature 006 (ADR-0012)* |
| LLM quota governance + cost-aware monitoring *(v1.7)* | **Production (feature 003)** — *delivered and deployed 2026-11-29 (v1.10)* |
| Official-page verification + `listed` status *(v1.7)* | **Production (feature 004)** | — *delivered and deployed 2026-12-06 (v1.11)*
| Security hardening against §19 (roles, URL address check, least-privilege DB, credential and upload rules, audit log) *(v1.8)* | **Production (feature 010, first)** — *delivered and deployed 2026-11-20 (v1.9)* |
| Agent layer on the OpenAI Agents SDK (five agents, chat route, MCP, checkpoints/HITL) *(v1.8)* | **Re-implementation of the MVP / Post-MVP agent capabilities (feature 011)** |
| Live approval-gated portal submission | **Future/Advanced (Phase 6)** |
| SaaS multi-tenancy, billing, quotas | **Future/Advanced (Phase 6)** |

**MVP rule:** do **not** force full autonomous application submission or production monitoring into the MVP.

---

## 37. Future Submission Architecture *(NEW — v1.2, high-level, deferred)*

Actual submission is **Future (Phase 6)**, but its shape is fixed now so nothing built earlier blocks it.

```
Identify portal → portal-specific workflow → (browser interaction where needed) →
form-field mapping ← user-data mapping → document upload → validation →
completeness checks → FINAL REVIEW → [EXPLICIT HUMAN APPROVAL] → submit → confirmation → tracker
```
- **Classification:** the Application/Submission Agent (existing, §7.4) orchestrates; portal field-mapping is a **tool**; an optional per-portal form-filling **sub-agent** is added *only* if portals prove too heterogeneous for a tool (§8) — never by default.
- **CRITICAL SAFETY RULE:** the system **never autonomously performs the final irreversible submission.** A mandatory human review/approval step immediately precedes submit. This rule is invariant across MVP, Production, and SaaS.

---

## 38. v1.2 Revision Notes + Consistency Audit

### What changed (v1.1 → v1.2)
| # | Change | Modified/New | Where | Label |
|---|---|---|---|---|
| 1 | Per-capability I/O contracts for all buttons | **New** | §5.1 | MVP |
| 2 | Comprehensive scholarship schema + per-field value-status | Modified | §14 | MVP |
| 3 | Constraint-typed living profile (hard/soft/exclusion/missing) | Modified | §14 | MVP |
| 4 | No-guess value-status discipline | Modified | §14 | MVP |
| 5 | Document intelligence strengthened | Modified | §16 | MVP/Post-MVP |
| 6 | CV/SOP requirement-awareness (Europass, specified questions) | Modified | §16 | MVP |
| 7 | Application material model + long-term workflow | Modified | §17 | MVP→Future |
| 8 | Matching uses hard/soft/exclusion differently; Strong/Possible/Not | Modified | §18 | MVP |
| 9 | Coverage metrics (countries/universities/providers) + regions | Modified | §30.4 | MVP/Prod |
| 10 | Lifecycle/freshness status first-class | Modified | §32, §14 | MVP |
| 11 | Response schemas expanded (eligibility/funding/matching) | Modified | §34 | MVP |
| 12 | Capability Scope Labels | **New** | §36 | — |
| 13 | Future Submission Architecture | **New** | §37 | Future |

### Consistency audit (§14 checks — no contradictions)
- **Agent count (v1.3):** **5 agents** — Main, Research/Q&A, Discovery, Application/Submission, Matching. The Matching Agent is guardrailed (hard constraints rule-locked). Every place that previously said "4 agents" is updated (§1, §4, §6, §7, §21). ✅ (§7, §9)
- **Source strategy ↔ MCP ↔ discovery:** registry governs connectors; discovery reads registry; MCP is registry-bound. Consistent. ✅ (§15, §29, §30)
- **RAG/Qdrant ↔ verification:** Qdrant is knowledge-retrieval only; fresh facts verified vs official source; freshness status first-class. No conflict. ✅ (§12, §32)
- **PostgreSQL ↔ schema:** value-status/lifecycle/constraint tables all in Postgres; provenance intact. ✅ (§13, §14)
- **Profile ↔ matching:** `profile_criteria` kinds drive the matching logic; hard constraints computed deterministically pre-agent and locked; hard-fail ≠ soft-miss. ✅ (§14, §18, §7.5)
- **UI ↔ backend:** §5.1 contracts map 1:1 to agents/workflows/services already defined; OpenAPI generated from them. ✅
- **Application workflow ↔ submission safety:** prepare/approve in Phase 4; live submit Phase 6 with mandatory human approval. ✅ (§17, §37)
- **MVP ↔ future scope:** §36 labels every capability; submission/monitoring/expansion/SaaS all Future. ✅ (§2, §22, §36)
- **Spec-driven ↔ phase independence:** each phase executable from blueprint + phase spec + contracts + issues; no chat context. ✅ (§22, §23)

### What changed (v1.2 → v1.3) — Matching becomes a guardrailed agent
| # | Change | Modified/New | Where | Label |
|---|---|---|---|---|
| 1 | Version → v1.3 + change-theme line | Modified | header | — |
| 2 | "Exactly 4 agents" → "Exactly 5 agents (…Matching)"; Matching removed from not-an-agent list | Modified | §1 | — |
| 3 | Agent list in system diagram + walkthrough (add Matching; drop matching from services) | Modified | §4 | — |
| 4 | Backend modules: matching moved agents/; add `hard_constraints` service | Modified | §6 | — |
| 5 | Intro "Four agents" → "Five agents"; diagram note | Modified | §7 | — |
| 6 | **New §7.5 Matching Agent (guardrailed)** with guardrails a–f + diagram | **New** | §7.5 | MVP |
| 7 | Decision Matrix: Matching row → Agent, footnote ¹ | Modified | §9 | — |
| 8 | Closing line now "Matching Agent (guardrailed) — see §7.5" | Modified | §18 | MVP |
| 9 | SDK row → 5 agents + output-guardrails note | Modified | §21 | — |
| 10 | Phase 1 scope → guardrailed Matching Agent; tests → guardrail-violation build-breakers | Modified | §22 | MVP |
| 11 | Testing: Matching row + guardrail enforcement | Modified | §25 | Phase 1 |
| 12 | Assumption A13 | Modified | §27 | — |
| 13 | Coverage audit + consistency audit: agent count now 5, no contradiction | Modified | §28, §38 | — |

**Net effect (v1.3):** Matching moves from a pure service to a **guardrailed agent** — better judgment on soft/fuzzy criteria, while hard-constraint facts stay deterministic and rule-locked. Agent count 4 → 5. No other agent, workflow, service, schema, or phase changes.

---

*End of Master Blueprint v1.3 — Matching is now a guardrailed agent; hard constraints remain rule-locked; ready for phase-by-phase execution from artifacts alone.*

---

## 39. Development Execution Model — Manager / Worker *(NEW — v1.4)*

The project is built through **two separate Claude Code contexts with no shared memory**; the developer manually transfers information between them.

- **Manager = Claude Code Chat UI** — planning, reasoning, decomposition; produces focused implementation prompts and reads completion summaries. Holds the Master Blueprint.
- **Worker = Claude Code CLI** — implementation; inspects repo, writes/edits files, runs commands + tests, validates. Receives one Workstream Brief at a time.

```
                       ┌───────────────── Manager Handoff Packet (Manager sessionⁿ → sessionⁿ⁺¹) ───────────────┐
                       ▼                                                                                          │
Manager (Chat UI) ──produces──► Workstream Brief ──[you paste]──► Worker (CLI)                                    │
       ▲                                                              │ implements + tests                       │
       │                                                              ▼                                          │
       └──────────[you paste]◄── Completion Summary ◄──────────── Worker (CLI)                                   │
       │                                                                                                          │
       └── at end of Manager session: distill Completion Summary + state → Manager Handoff Packet ───────────────┘
```

**Two handoff axes, three artifacts:**
- **Manager → Worker:** `Workstream Brief` (§42) — focused execution context.
- **Worker → Manager:** `Completion Summary` (§42) — verified implementation result.
- **Manager → new Manager session:** `Manager Handoff Packet` (§42) — compact planning state so a fresh Chat UI session continues without the old conversation.

**Cycle:** plan → Brief → (transfer) → implement + test → Completion Summary → (transfer) → update plan → *(when starting a fresh Manager session)* boot from Manager Handoff Packet → plan next.

**Design consequences (these shape §40–§42):**
- The two contexts do **not** share history — every handoff must be **self-contained** and explicit.
- **Technical dependencies are fine** (Matching needs Profile data); **conversational dependencies are not** ("remember what we discussed"). Continuity lives in **artifacts** (specs, contracts, code, summaries), never in chat history.
- A **fresh session should be startable at any completed Workstream boundary** — but not after every tiny task.

---

## 40. Workstream Decomposition *(NEW — v1.4)*

A **Workstream** sits between Phase and Task: **a meaningful, coherent, independently executable unit of several related tasks** whose completion is a natural fresh-session boundary.

```
Project → Phases → Workstreams → Tasks → Issues
                    └── the fresh-session boundary (not Task, not Phase)
```

**What makes a good Workstream (heuristics, not rules):**
- Delivers one coherent capability slice that can be **built + tested + left stable** in one working context.
- Ends with **stable contracts** (schema/OpenAPI/interfaces/tests) the next Workstream can depend on **without chat history**.
- Small enough to fit comfortably in one CLI session's context; large enough to avoid session-churn overhead.
- Respects **technical** dependencies (ordered by them), not conversational ones.
- **Do not** make every task its own session; **do not** optimize for the smallest unit. Optimize for *practical, meaningful* units.

**Example decomposition (illustrative — the Manager finalizes per phase):**

| Phase | Example Workstreams | Ends with (contracts) |
|---|---|---|
| 0 Foundation | WS0.1 repo+compose+CI · WS0.2 auth+base schema+OpenAPI v0 | OpenAPI v0, schema v0, ADRs |
| 1 Core tool | WS1.1 Profile (constraint-typed) · WS1.2 URL-match workflow · WS1.3 RAG + Research/Q&A agent · WS1.4 `hard_constraints` service + Matching Agent (guardrailed) | Profile/Requirement/Match models frozen; RAG collection; endpoints |
| 2 Discovery | WS2.1 Source Registry + governance · WS2.2 connectors · WS2.3 ingestion/data-quality · WS2.4 coverage + ranking | registry/log/candidate/provenance schemas; connector interface |
| 3 Docs/Gen | WS3.1 doc_pipeline · WS3.2 cv_gen · WS3.3 sop_gen | material→requirement mapping; generated-doc contracts |
| 4 Application | WS4.1 app_plan + tracker · WS4.2 Application/Submission Agent + approval gates | case model, progress/approval contract |
| 5 Production | WS5.1 monitoring · WS5.2 coverage analytics + source health | scheduler + alert contracts |
| 6 SaaS | WS6.1 multi-tenancy · WS6.2 billing/quotas · WS6.3 live submission | tenancy + submission contracts |

Each Workstream maps to a phase spec section and its own set of GitHub issues (§24).

---

## 41. Context Ladder — what each session actually needs *(NEW — v1.4)*

The Master Blueprint must **not** be pasted into every session. Information is tiered; a session loads only its tier(s).

| Tier | Artifact | Size | When loaded |
|---|---|---|---|
| T0 | **Project Charter** — 1-page: vision, 5-agent map, tech boundaries, hard rules (anti-hallucination, HITL submission, source governance) | tiny, stable | every session (cheap) |
| T1 | **Phase Spec** — objective, scope, contracts for the current phase | small | when working in that phase |
| T2 | **Workstream Brief** — the actual session input (§42) | small, self-contained | the working session |
| T3 | **Contracts** — OpenAPI, JSON schemas, DB schema, ADRs (from repo) | as needed | referenced, not pasted |
| — | **Master Blueprint** | large | Manager (Chat UI) only; rarely the Worker |

**Rule:** the **Worker (CLI)** normally receives **T0 + T2 + pointers to T3 in the repo** — *not* the full blueprint. A **fresh Manager (Chat UI) session** boots from **T0 + the latest Manager Handoff Packet (§42) + T3 contracts as needed** — *not* the full prior conversation, and only reloading the full blueprint when a broad re-plan is required. The Manager holds/distills the blueprint; the Worker never needs it.

`specs/` layout supports this:
```
specs/
  charter.md            # T0 — regenerated only when a hard rule changes
  phase-N/spec.md       # T1
  phase-N/workstreams/WSN.x.md   # T2 briefs
  contracts/            # T3 (OpenAPI, schemas, ADRs)
  handoffs/WSN.x.summary.md       # Worker → Manager completion summaries (§42)
  handoffs/manager-state.md       # Manager → new-Manager rolling handoff packet (§42)
```

---

## 42. Handoff Artifacts — three distinct artifacts *(NEW — v1.4, expanded v1.5)*

Because no two sessions share memory, these artifacts *are* the continuity mechanism. There are **three**, each with a different author, consumer, and purpose — **do not merge them**:

| Artifact | Author | Consumer | Purpose | Focus |
|---|---|---|---|---|
| **Workstream Brief** | Manager | Worker (CLI) | tell the worker exactly what to implement now | focused **execution** |
| **Completion Summary** | Worker (CLI) | Manager | report the verified result of a Workstream | **implementation / verification** |
| **Manager Handoff Packet** | Manager (session ending) | **new Manager session** | carry compact planning state so a fresh Chat UI session plans the next WS | cumulative **planning** |

Keep all three to **minimum sufficient context** — never a transcript.

**Workstream Brief (Manager → Worker):**
```
Workstream: WS<id> — <name>              Phase: <n>
Goal: <one sentence — the capability slice>
In scope: <bullet tasks>       Out of scope: <explicit exclusions>
Technical dependencies: <prior contracts/modules it builds on — names, not history>
Relevant contracts: <paths in specs/contracts + repo files to read first>
Hard rules that apply: <e.g., matching guardrails §7.5; no fabrication; provenance>
Implementation notes: <only what's non-obvious>
Definition of Done: <checklist>
Tests required: <list, incl. any build-breaking guardrail tests>
Deliverables: <files/endpoints/migrations expected>
```

**Completion Summary (Worker → Manager):**
```
Workstream: WS<id> — <name>              Status: done / partial / blocked
Completed: <what now works>
Changed: <files/modules created or modified — paths>
Key decisions: <choices a planner must know; deviations from the Brief>
Contracts produced/changed: <schemas/OpenAPI/interfaces — the stable surface next WS depends on>
Tests: <run + results; guardrail/regression status>
Known limitations / TODO: <carry-forward items>
Unresolved / blockers: <if any>
Next-session inputs: <what the next Brief will need — pointers, not narration>
```

### 42.1 Manager Handoff Packet (Manager session → new Manager session) *(v1.5)*

Produced by the Manager **at the end of a Chat UI session** (or when moving from WS-N to WS-N+1), by distilling: the prior Manager Handoff Packet + the Completion Summary/Summaries just received + the current plan. A **fresh Chat UI Manager session boots from this packet alone** (plus T0 Charter and repo contracts) — **never** from the old conversation. Recommended as a **rolling document** (`specs/handoffs/manager-state.md`, latest supersedes), with per-WS Completion Summaries archived beside it.

```
=== MANAGER HANDOFF PACKET ===
As of: WS<id> complete → planning WS<next-id>        Phase: <n>

PROJECT STATE
- One-line status + position in phase/workstream map (§40)

COMPLETED SO FAR (cumulative — do NOT rebuild these)
- <capability / module> — stable, contracts frozen
- <capability / module> — ...

JUST FINISHED (WS<id>)
- Key outcomes (distilled from its Completion Summary)
- Tests/status: <pass/fail, guardrail status>

IMPORTANT DECISIONS (still in force)
- <decision + 1-line why>  (link ADR if any)

ARTIFACTS & CONTRACTS AVAILABLE
- Created/changed files: <paths>
- Stable contracts next WS can rely on: <schemas / OpenAPI / interfaces — paths>

KNOWN LIMITATIONS / BLOCKERS / CARRY-FORWARDS
- <item> ...

NEXT WORKSTREAM: WS<next-id> — <name>
- Objective: <one sentence>
- Scope: <in / out>
- Technical dependencies it consumes: <from COMPLETED/CONTRACTS above>
- Context it needs (pointers only): <spec/contract/repo paths>
- Already-done guard: <things that exist so the new session won't recreate them>

NEXT ACTIONS (for the new Manager session)
- <first planning step> → produce WS<next-id> Workstream Brief (§42)

NOT INCLUDED (by design): full prior conversation / transcripts.
=== END PACKET ===
```

**Principle:** the Manager Handoff Packet answers *"what's true now + what to plan next"* for a **planner**; the Completion Summary answers *"what did the worker just verify"* for the **manager to absorb**. The packet **absorbs** the latest Completion Summary; it does not replace or duplicate the Brief. Minimum sufficient context, never maximum.

*As practised (Amended 2026-10-27, v1.8):* the three artifacts exist in practice, but not as files under `specs/handoffs/`. The **Workstream Brief** is the feature's `tasks.md` plus the manager's CLI prompt for each slice; the **Completion Summary** is the worker's final report, pasted into the manager chat; the **Manager Handoff Packet** is the handoff prompt written at the end of each phase or session and pasted into the next manager chat (Phase 1→2, 2→3, 3→4, 4→5). No `specs/handoffs/` folder is required; the audit's "missing" finding for these artifacts (B-152…B-154) is resolved by this note, not by new files.

---

## 43. v1.4 Revision Notes

| # | Change | Modified/New | Where |
|---|---|---|---|
| 1 | Version → v1.4 + change theme; build method now "phase- and session-independent" | Modified | header |
| 2 | Phase plan cross-refs Workstreams | Modified | §22 |
| 3 | Development Execution Model (Manager/Worker, manual transfer, cycle) | **New** | §39 |
| 4 | Workstream Decomposition (layer + heuristics + example phase→WS map) | **New** | §40 |
| 5 | Context Ladder (T0–T3; Worker gets Charter+Brief, not full blueprint) + `specs/` layout | **New** | §41 |
| 6 | Handoff artifacts (Workstream Brief + Completion Summary templates) | **New** | §42 |

**Net effect (v1.4):** the project is now decomposable into **practical, meaningful Workstreams** that hand off between sessions via **explicit artifacts** (Charter, Brief, Summary, contracts) instead of conversation history — solving the token/context growth problem while preserving legitimate technical dependencies. **No architecture, agent, workflow, service, schema, or phase changed** — this is purely the execution/continuity model. Agent count remains **5**.

*Consistency note:* this reinforces the existing phase-independence (§22) and Spec-Driven (§23) principles; no contradiction introduced. "Session independence" is a **process** property (artifacts over chat history) — it does **not** mean every component becomes an agent (§14 principle upheld).

---

## 44. v1.5 Revision Notes

| # | Change | Modified/New | Where |
|---|---|---|---|
| 1 | Version → v1.5 + change theme | Modified | header |
| 2 | Execution cycle diagram now shows the Manager → new-Manager-session loop; names the two axes / three artifacts | Modified | §39 |
| 3 | Context ladder: explicit **Manager-session boot inputs** (Charter + Manager Handoff Packet + contracts), distinct from Worker boot inputs; `specs/handoffs/manager-state.md` added | Modified | §41 |
| 4 | §42 restructured to **three distinct artifacts** with an author/consumer/purpose table | Modified | §42 |
| 5 | **New §42.1 Manager Handoff Packet** template (Manager → new Manager session) | **New** | §42.1 |

**Gap closed:** previously the blueprint defined Manager→Worker (Brief) and Worker→Manager (Completion Summary) but **not** Manager-session → new-Manager-session continuity. v1.5 adds the **Manager Handoff Packet** as a *distinct* artifact — planning-focused, cumulative, "already-done" guarded — so a fresh Chat UI Manager session continues from a compact packet, not the old conversation. The three artifacts stay separate: Worker gets focused execution context (Brief), the Manager absorbs verified results (Completion Summary), and a new Manager session inherits planning state (Handoff Packet).

**Net effect (v1.5):** the continuity model is now complete across **all three transfer axes**. No architecture, agent, workflow, service, schema, or phase changed. Agent count remains **5**.

---

*End of Master Blueprint v1.5 — architecture stable (5 agents); full three-axis session-continuity model (Brief · Completion Summary · Manager Handoff Packet); ready for Workstream-by-Workstream execution from artifacts alone.*

---

## 45. v1.6 Revision Notes — production-grade concepts integration

| # | Change | Modified/New | Section | MVP/Phase | Why (one line) |
|---|---|---|---|---|---|
| 1 | v1.6 change theme + FDE positioning pointer | Modified | header | — | Records the integration; routes FDE material out of the technical doc |
| 2 | **Agent Loop & Human Gates** named + cross-referenced | Consolidation | §7.0 | MVP | Loop Engineering already existed implicitly; now named, no new loops/gates |
| 3 | **Harness** (model + permission walls + non-LLM checks) named + **sandbox requirement** added | Consolidation + 1 new req | §9.1 | MVP (sandbox mechanism ⚠️ TBD) | Frames model+harness; adds the one missing piece (isolated safe execution) |
| 4 | **Evals & the Checker** (scored grading, checker-graded, CI score-gate) | **New** | §25.1 | MVP, established Phase 0/1 | Distinct from pass/fail tests; gates change on score regression |
| 5 | Eval harness scaffold + CI score-gate | Modified | §22 Phase 0 | Phase 0 | Establish evals early, not deferred |
| 6 | First real evals attached | Modified | §22 Phase 1 | Phase 1 | Matching-correctness + Q&A-groundedness + checker-accuracy |
| 7 | **Minimal cloud runtime** (public endpoint + managed services) | Modified | §22 Phase 2, §21 | end of Phase 2 | "Leaving the laptop" early; full prod/SaaS infra stays Phase 5/6 |
| 8 | FDE (Forward Deployed Engineer) material excluded → positioning README | Pointer only | header note | — (business) | Positioning, not architecture |

### Consistency audit (v1.6)
- **No new agent added** — Loop/Harness/Evals/Deploy are control/verification/infra concerns; §9 decision-matrix discipline intact. ✅
- **Loop (§7.0) & Harness (§9.1) are consolidations** — they cross-reference existing sections, don't duplicate them. ✅
- **Evals (§25.1) are distinct from Testing (§25)** — scored + checker-graded + score-gate; timing moved early in §22 (Phase 0/1). ✅
- **Cloud runtime added early (end Phase 2)** without deleting Phase 5 (production) or Phase 6 (SaaS) infra. ✅
- **FDE (Forward Deployed Engineer) material excluded** from technical sections; routed to a separate positioning README via a one-line pointer. ✅
- **All existing sections, agent names (5), phase numbers (0–6), requirement IDs preserved**; nothing deleted or reordered. ✅
- **Nothing invented** — undecided items are marked ⚠️ NOT YET DEFINED — needs decision. ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.6)
1. **Sandbox isolation mechanism** for safe tool/browser-portal execution (§9.1).
2. **Eval thresholds/targets** — minimum scores, regression tolerance, checker-accuracy bar (§25.1).
3. **Cloud provider + managed services** for the minimal cloud runtime (§22 Phase 2, §21).
4. **FDE (Forward Deployed Engineer) positioning README** — separate doc, not yet written (header note).

**Net effect (v1.6):** the blueprint now explicitly names its **loop** and **harness** discipline, adds a **scored eval + CI gate** established early, and **leaves the laptop** at end of Phase 2 — all with **zero new agents** and no deleted content. Business/positioning stays out. Agent count remains **5**.

---

*End of Master Blueprint v1.6 — 5 agents; loop + harness named; evals & CI score-gate (early); minimal cloud runtime at Phase 2; FDE/positioning routed out. Ready for Workstream-by-Workstream execution from artifacts alone.*

## 46. v1.7 Revision Notes — post-Phase-5 decisions *(2026-10-25)*

These decisions were taken after Phase 5 shipped, from a gap analysis of this blueprint and the PRD against the built system (`docs/blueprint-gap-analysis.md`: 77 requirements, 35 Built, 26 Partial, 5 Missing, 11 Deferred-by-decision). The full reasoning is in the cited ADRs; this table records what changed in the blueprint.

| # | Change | Modified/New | Section | Phase / feature | Why (one line) | Source |
|---|---|---|---|---|---|---|
| 1 | v1.7 change theme | Modified | header | — | Records the post-Phase-5 decisions | gap analysis |
| 2 | `listed` status noted beside the lifecycle/verification enums | Modified | §14 | 004 | Listing-only records must not look verified | ADR-0013 |
| 3 | LLM provider, free-tier limit, central budget; embeddings drift flagged | Modified | §21 | 003, 006 | The provider and its quota were not recorded anywhere | ADR-0012, ADR-0014 |
| 4 | Phase 5 status + 360-minute stopgap | Modified | §22 Phase 5 | 002 (done) | Records what shipped and the quota gap found | runbook, 2026-10-25 |
| 5 | Wider coverage pulled out of Phase 6 | Modified | §22 Phase 6 | 006 | Owner's product goal needs it before SaaS | ADR-0012 |
| 6 | **Post-Phase-5 roadmap 003–009** with build order | **New** | §22 | 003–009 | Spec-kit rule: new capability = new feature folder | gap analysis §6, ADR-0012 |
| 7 | Assumptions A14–A18 | **New** | §27 | — | Free tier, verified meaning, budget, operator approval, expansion timing | ADR-0012/13/14 |
| 8 | Operator-only approval; coverage at every level in any country | Modified | §29 | 004, 006 | Any logged-in user could approve sources | ADR-0012 |
| 9 | Country names and aliases | Modified | §30.3 | 004, 005 | Exact-string filter missed common names | gap analysis M-12 |
| 10 | Meaning of `verified` | Modified | §32 | 004 | `verified` overstated what was known | ADR-0013 |
| 11 | LLM provider failure row | Modified | §33 | 003 | A quota error was recorded as a site failure | ADR-0014 |
| 12 | Cost-governed monitoring | Modified | §35 | 003 | Monitoring alone exceeded the free quota | ADR-0014 |
| 13 | Capability labels for expansion, quota governance, official-page verification | Modified | §36 | 003, 004, 006 | Labels must match the new order | ADR-0012/13/14 |

### Consistency audit (v1.7)
- **No new agent** — budget, cadence, fingerprint skip and verification status are services/workflow rules; agent count stays **5**. ✅
- **Governance kept** — A10 (human approval) and FR-VERIFY-2 are unchanged; approval is narrowed to operators, not loosened. ✅
- **Groundedness kept** — the `verified` change makes labels stricter, never looser; deterministic extraction rules must pass the same grounding check as LLM output (feature 003). ✅
- **Phase numbering kept** — Phases 0–6 are unchanged; only the *wider coverage* item moves from Phase 6 to feature 006, recorded here and in ADR-0012. ✅
- **Nothing deleted** — every v1.6 sentence is kept; amendments are added beside it with a date and source. Part B (agent PRD) is unchanged. ✅
- **ADR-0009 superseded in part** by ADR-0013 (meaning of a listing re-sighting); ADR-0008's failed-run definition amended by ADR-0014 (provider failures excluded). ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.7)
1. **Paid LLM tier** — taken at feature 006 (ADR-0012); cost model to be measured first.
2. **Embeddings provider** — the implementation uses Gemini embeddings; A2 and §21 say a local Hugging Face model. Decide which is canonical and update A2/§21 or the code. → *Decided (v1.11, 004 R-1):* embeddings stay on Gemini (§21).
3. **DAAD, Stipendium Hungaricum, KAUST** — seeded but not monitored (`discovery_role=false`, robots review pending): enable, retire, or keep as verification-only (004 or 006 spec). → *Decided (v1.11, 004 R-2):* `discovery_role` stays `false`; the robots.txt review and any enabling move to feature 006.
4. **EACEA listing extraction** — 136/136 recent attempts yielded 0 grounded candidates; fix or retire in feature 004. → *Resolved (v1.11, 004 D-1):* already fixed by feature 002 (defect T140); re-verified against production on 2026-12-04; no 004 work.

**Net effect (v1.7):** the blueprint now states the **free-tier constraint and how it is governed**, a **stricter meaning of verified**, **operator-only source approval**, **country aliases**, and the **post-Phase-5 build order 003 → 004 → 006 → 005 → 007 → 008/009**, with every change traced to an ADR or the gap analysis. No agent, phase number or requirement ID was removed. Agent count remains **5**.

---

*End of Master Blueprint v1.7 — 5 agents; post-Phase-5 decisions recorded (free-tier governance, verified vs listed, operator approval, country aliases, roadmap 003–009).*

## 47. v1.8 Revision Notes — full-project audit and the security / agent plan *(2026-10-27)*

These changes follow the **full-project audit** (`docs/full-project-audit.md`, Parts 1–4, merged to `main` on 2026-10-26: 595 marked rows; PRD IDs Met 26 / Partly 50 / Not met 16), read-only checks of the VM, database and CI run by the owner on 2026-10-26/27, and a review of this blueprint, the PRD, all ADRs and the prior phase sessions. The reasoning is in **ADR-0015**.

| # | Change | Modified/New | Section | Feature | Why (one line) | Source |
|---|---|---|---|---|---|---|
| 1 | v1.8 change theme | Modified | header | — | Records the audit outcome and the plan | audit |
| 2 | Implementation status of the five agents | Modified | §7 | 011 | Agents were plain functions; the SDK was never installed | audit §1 |
| 3 | Checkpoints/HITL and `normalize` node not built | Modified | §10 | 011 | Workflows have no save/resume or pause | audit §2 |
| 4 | MCP not built | Modified | §15 | 011 | No MCP anywhere in the code | audit §3 |
| 5 | Missing §19 controls | Modified | §19 | 010 | The live server is exposed to these gaps | audit §8, VM/DB checks |
| 6 | Agent framework status; embeddings decision moved to 004 | Modified | §21 | 011, 004 | The §21 row was not implemented | audit §1, 002 research |
| 7 | Amended build order with 010 and 011 | **New** | §22 | 010, 011 | Security first; agents after correct tools | ADR-0015 |
| 8 | Folder layout as practised; entry-point, deviation-stop and pre-flight rules | Modified | §23 | all | Prevent "built but unreachable" and silent deviations | audit, ADR-0015 |
| 9 | Assumptions A19–A21 | **New** | §27 | — | SDK for all five agents; security first; process rules | ADR-0015 |
| 10 | Audit note on the self-audit table | Modified | §28 | — | 31 ✅ claims; the code agrees with 11 | audit P2.2 |
| 11 | Labels for 010 and 011 | Modified | §36 | 010, 011 | Labels must match the order | ADR-0015 |
| 12 | Handoff artifacts as practised | Modified | §42 | — | They exist as chat prompts, not repo files | owner, 2026-10-27 |

### Consistency audit (v1.8)
- **Agent count stays 5** — 011 re-implements the same five agents; no agent is added; the §8 sub-agent rule is unchanged. ✅
- **Behaviour contracts kept** — §7, the §7.5 guardrails a–f, dual-mode parity, the approval gates and Part B are unchanged; only the implementation framework is brought back in line with §21. ✅
- **FR-ROUTE kept** — the Main Agent on the SDK must still ask for clarification instead of guessing; the Phase 1 router's clarification tests become its acceptance tests. ✅
- **Governance kept and narrowed** — the operator restriction arrives earlier (010); A10 human approval is unchanged. ✅
- **Free-tier stance kept** — 011 runs after 006, where the paid-tier decision is taken (ADR-0012); 003 governs every LLM call before that. ✅
- **ADRs respected** — ADR-0003 (lexical grounding), ADR-0004 (append-only approvals), ADR-0005 (link-based candidate discovery), ADR-0007 (alert triggers) and ADR-0010/0011 (SSRF redirect residual risk) remain in force; ADR-0012's build order is amended by ADR-0015. ✅
- **Nothing deleted** — every v1.7 sentence and the v1.7 roadmap table are kept; amendments are added beside them with a date and a source. ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.8)
1. **Paid LLM tier** — still at feature 006 (ADR-0012); 011 depends on it.
2. **Embeddings provider** — decided in the 004 spec (§46 ⚠️ 2). → *Decided (v1.11, R-1).*
3. **DAAD, Stipendium Hungaricum, KAUST** — 004 or 006 spec (§46 ⚠️ 3). → *Deferred to 006 (v1.11, R-2).*
4. **EACEA listing extraction** — 004 (§46 ⚠️ 4). → *Resolved (v1.11, D-1).*
5. **SMTP provider** for email alerts, and **how the least-privilege database role is created and used** — 010 spec. → *Decided (v1.9, D-4, §48):* SMTP provider: the owner's Gmail account, smtp.gmail.com port 587 (STARTTLS, verified certificate), authenticated with a Google App Password held only in the VM environment. Least-privilege database role: created with SQL (not the Neon console) as scholarship_app, used by the app over the pooled connection; migrations run as the owner over the direct connection. *(D-5, 2026-11-20:)* its password is set with `ALTER ROLE … WITH PASSWORD` over stdin, because Neon rejects psql's `\password`.
6. **MCP fetch/search server providers** (A5) — 011 spec.
7. **Search channel vs ADR-0005** — 006 spec.
8. **Real Gemini key in Deep CI** (weekly live smoke tests) — housekeeping.
9. **Eval thresholds and checker-accuracy bar** (§25.1) — 009 spec.

**Net effect (v1.8):** the blueprint now states honestly what the audit found, brings the OpenAI Agents SDK back as the framework for all five agents (feature 011), schedules the missing §19 controls first (feature 010), amends the build order to **010 → 003 → 004 → 006 → 005 → 011 → 007 → 008/009**, and adds three process rules so a capability cannot again count as done while unreachable. No agent, phase number or requirement ID was removed. Agent count remains **5**.

---

*End of Master Blueprint v1.8 — 5 agents (rebuilt on the OpenAI Agents SDK in 011); audit-driven plan recorded: security first (010), agents after matching (011), process rules (§23), handoff as practised (§42).*

## 48. v1.9 Revision Notes — feature 010 delivered *(2026-11-21)*

Feature **010 security hardening** (`specs/010-security-hardening/`) was specified, planned and built with the spec-kit flow, merged to `main` on 2026-11-02 (`33eeabd`; CI 1506 tests passed, 0 skipped), deployed to the VM on 2026-11-20 and verified by an eight-check post-deploy script plus one manual e-mail check on 2026-11-21. The decisions behind it are in **ADR-0016**; its spec records five deviations from earlier text (D-1…D-5), which the 010 deviation stop rule (§23) requires to be written here and in the PRD.

| # | Change | Modified/New | Section | Feature | Why (one line) | Source |
|---|---|---|---|---|---|---|
| 1 | v1.9 change theme | Modified | header | — | Records the delivery and its decisions | 010 |
| 2 | `audit_log` as built; `users.is_operator`; case-insensitive e-mail index | Modified | §14 | 010 | Schema now matches the code | 010 data-model, ADR-0016 |
| 3 | §19 controls built and live; redirect residual risk superseded | Modified | §19 | 010 | The v1.8 status said "missing" | 010 spec D-1, ADR-0016 |
| 4 | Password, e-mail and secret rules; operator flag | Modified | §20 | 010 | Authentication rules changed | 010 FR-CRED, FR-AUTHZ |
| 5 | Hosting as built | Modified | §21 | (Phase 2, unrecorded) | The hosting choice was never written down | VM, runbook |
| 6 | 010 status: done | Modified | §22 | 010 | Roadmap state | deploy record |
| 7 | Assumptions A22–A25 | **New** | §27 | 010 | Single operator; every redirect hop checked; DB roles; Gmail | ADR-0016, D-1…D-5 |
| 8 | Operator restriction delivered | Modified | §29 | 010 | Roadmap state | 010 |
| 8a | §22 010 row scope widened; A17 appended; A20 wording | Modified | §22, §27 | 010 | Match D-1 and D-2 | 010 plan "Records to update" |
| 9 | 010 label: delivered | Modified | §36 | 010 | Label must match reality | 010 |
| 10 | §47 ⚠️ 5 marked decided | Modified | §47 | 010 | Open item closed | 010 spec D-4, D-5 |

**010 deviations recorded here (owner decisions; the owner delegated "best option, no compromise" on 2026-10-29, and D-5 was a manager decision during the deploy):**
- **D-1** — the address check covers **every redirect hop**, including candidate validation. Supersedes the redirect residual risk accepted in ADR-0010 (decision 2), ADR-0011 Q4, ADR-0015 decision 1 and the v1.8 §19 text.
- **D-2** — operator-only also covers **reading** a monitoring run's detail, a source's fetch log and a candidate's validation results (six capabilities in total). Widens the §22 010 row and A17. *(The v1.8 §22 010 scope began: "Operator role and the **minimal** operator restriction on source approve/reject and monitoring runs (moved here from 004); address check on user-supplied URLs (URL match, source approval)"; replaced in v1.9 as the 010 plan prescribes.)*
- **D-3** — **granting operator status** is an audited action (adds `operator.grant`).
- **D-4** — **Gmail with an App Password** is the mail provider (closes §47 ⚠️ 5, first half).
- **D-5** — on Neon the app-role password is set with **`ALTER ROLE scholarship_app WITH PASSWORD '…'` piped over stdin**, not psql's `\password`: Neon answers *"Neon only supports being given plaintext passwords"* to the hash `\password` sends. Found in production on 2026-11-20 (closes §47 ⚠️ 5, second half).

**Lessons recorded for later features (process, not architecture):** CI cannot catch differences between its own Postgres and Neon (D-5 passed CI and failed in production), so every deploy keeps a live post-deploy check; Neon needs psql 14 or newer; secrets typed on a Windows owner machine are held in PowerShell variables and sent to the VM over stdin, never pasted into the remote shell (runbook §14).

### Consistency audit (v1.9)
- **Agent count stays 5** — 010 changed no agent, workflow graph or tool interface. ✅
- **Governance narrowed, not loosened** — operator-only grows from two capabilities to six; A10 (human approval) and A17 (fuller roles in 006) are unchanged. ✅
- **ADRs** — ADR-0016 is the record; ADR-0010 is amended and ADR-0011 Q4 superseded for redirects (D-1); ADR-0012, 0013, 0014 and 0015 stand. ✅
- **Free-tier stance kept** — 010 added no LLM call. ✅
- **Behaviour kept** — student features, alerts in the app, matching and Q&A behave as before; FR-ROUTE, FR-AGENTIC and FR-APP are unchanged. ✅
- **Nothing deleted except as the approved 010 plan prescribes** — the one §19 sentence that accepted the redirect risk is replaced by its dated D-1 amendment (`specs/010-security-hardening/plan.md`, "Records to update"); every other v1.8 sentence is kept, and the old §22 010 scope text is preserved in this section. ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.9)
1. Items 1–4 and 6–9 of §47 are unchanged and still open.
2. **Document storage backup** — uploads live in a VM volume with no backup (§21 hosting note); decide before real users upload documents (008 at the latest).
3. **A domain name** — without one, Caddy serves its own CA and browsers warn; needed before the frontend (008).
4. **External MCP server for Claude / ChatGPT clients** — proposed by the owner on 2026-11-20: expose the product's capabilities (search, match, details, deadlines) as an MCP server that Claude and ChatGPT can use as a plugin/app, with OAuth for outside users. If approved, it belongs to feature **011** (where MCP is built) and would use the same `scholarship_app` database role behind the API. **Owner decision pending.**

**Net effect (v1.9):** the §19 security controls are no longer a plan — they are built, deployed and checked on the live server; the redirect risk earlier accepted is closed; and the hosting that has run since Phase 2 is written down. Build order unchanged: **003 → 004 → 006 → 005 → 011 → 007 → 008/009**. Agent count remains **5**.

---

## 49. v1.10 Revision Notes — feature 003 delivered *(2026-11-30)*

Feature **003 LLM quota governance and cheap monitoring** (`specs/003-quota-governance/`) was specified, planned and built with the spec-kit flow, merged to `main` on 2026-11-28 (`50ff75e`; CI #154, 1994 tests passed, 1 skipped), deployed to the VM on 2026-11-29 and verified by a 13-check post-deploy script (11 PASS, 2 MANUAL — the e-mail check last confirmed under 010 on 2026-11-21, the start-up configuration log line confirmed by hand on 2026-11-29). The deployment record and an owner password-reset procedure were added to the runbook on 2026-11-30 (`a5f9418`). The decisions behind it are in **ADR-0014** (original decision record), amended by two dated notes recorded in the 003 spec (D-1, D-2), which the entry-point and deviation-stop rules (§23, A21) require to be written here and in the PRD.

| # | Change | Modified/New | Section | Feature | Why (one line) | Source |
|---|---|---|---|---|---|---|
| 1 | v1.10 change theme | Modified | header | — | Records the delivery | 003 |
| 2 | Four new tables (`llm_budget_ledger`, `llm_budget_state`, `source_check_state`, `classify_pending`); `source_fetch_log.outcome`; `monitoring_runs.sources_skipped`/`sources_deferred` | Modified | §14 | 003 | Schema now matches the code | 003 data-model, migration `b4e7a91c3d52` |
| 3 | LLM provider & quota paragraph notes delivery | Modified | §21 | 003 | The budget is now running, not only designed | 003 |
| 4 | 003 row: delivered | Modified | §22 | 003 | Roadmap state | deploy record |
| 5 | Provider-failure row: delivered | Modified | §33 | 003 | Mechanism is live | 003 |
| 6 | Cost-governed monitoring: delivered; interval decision still owner-pending | Modified | §35 | 003 | Fingerprint/cadence/budget are live; the interval itself is a separate decision | 003 tasks T326 |
| 7 | Capability label: delivered | Modified | §36 | 003 | Label must match reality | 003 |
| 8 | Assumption A26 — the budget gate, fingerprint skip, cadence, provider-error handling, classify deferral queue and model config, as built | **New** | §27 | 003 | Records the mechanism actually running in production | 003 spec, ADR-0014 |

**003 deviations recorded here (manager decisions taken during specification, per the entry-point and deviation-stop rules):**
- **D-1** — the operator command that sets extraction rules or a source's check interval (`source_rules set`) is an **audited** action (`source.rules.set`), naming the operator by a required `--operator-email` argument and refusing if that email does not belong to an existing operator. Extends PRD NFR-SEC-7's audited-action list by one (closes 003 spec D-1).
- **D-2** — the temporary-unavailable answer (HTTP 503 + a retry time) now covers **any** provider failure on a user-facing route (quota, outage, unparseable response, provider not configured), not only "allowance spent". ADR-0014's original text is unchanged; this is a dated amendment (closes 003 spec D-2).

**Lessons recorded for later features (process, not architecture):** a worker's local test run is not proof that CI will pass — the manager now reproduces the deploying branch's full suite (a real Postgres, pip-audit, the eval gate) before telling the owner CI is green, because a worker reporting a partial run as the whole one passed undetected once during this feature; account-password loss has no in-product recovery path yet, so a documented, unaudited VM-side reset (`docs/operations-hardening.md`, "Account password reset") is the stopgap until a later feature adds an audited one.

### Consistency audit (v1.10)
- **Agent count stays 5** — 003 changed no agent, workflow graph or tool interface. ✅
- **Free-tier stance kept, now enforced** — A14's free-tier assumption is the gate A26 now runs in production; no model changed (FR-BUDGET-12 keeps today's names as defaults). ✅
- **Groundedness unchanged** — extraction rules must pass the same grounding as LLM results (FR-RULES-2) and ship disabled, not substituted silently; NFR-REL-6 ("accuracy not traded for cost") is unviolated. ✅
- **ADRs** — ADR-0014 is the record, amended by D-1 and D-2 (dated notes, original text kept); ADR-0010…0013, 0015, 0016 stand. ✅
- **Behaviour kept** — student-facing matching, Q&A and alerts are unchanged; a provider failure now answers 503 consistently across every LLM route instead of a mix, which widens FR-ERR-6's existing intent rather than changing it. ✅
- **Nothing deleted** — every v1.9 sentence is kept; §22's 003 row and §33/§35/§36 notes are appended to, not replaced. ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.10)
1. Items 1–4 of §47 are unchanged and still open; item 4 (external MCP server for Claude/ChatGPT) still awaits the owner's yes/no.
2. Document storage backup, a domain name — unchanged, still open (§48 items 2–3).
3. **Deterministic extraction rules** (FR-RULES) are built and tested but **shipped disabled** in production; enabling them needs one owner-approved rule set per source first (003 tasks T319-T321).
4. **Monitoring tick interval** — still the 360-minute stopgap from v1.7 (§22 Phase 5, §35). Lowering it to 60 minutes, now that the budget gate governs cost, is a decision due about one week after the 003 deploy (~2026-12-06, task T326).

**Net effect (v1.10):** every LLM call in production now passes through one governed budget with a user-facing reserve; an unchanged monitored page costs no LLM request; a provider outage or quota exhaustion is recorded distinctly and never looks like "no scholarships found" or a server error; one-off backfill work (like classification) is deferred and drained later instead of silently failing. Build order unchanged: 003 delivered → **004** → 006 → 005 → 011 → 007 → 008/009. Agent count remains **5**.

---

*End of Master Blueprint v1.10 — 5 agents; features 010 and 003 delivered and deployed (security controls of §19 live; LLM quota governed in production); next: 004.*

## 50. v1.11 Revision Notes — feature 004 delivered *(2026-12-07)*

Feature **004 trustworthy scholarship records** (`specs/004-trustworthy-scholarship-records/`) was specified, planned and built with the spec-kit flow in five batches. The developer machine could not run the full suite (memory), so from Batch 3 on every batch was pushed to a temporary branch, run in full by the manager on Linux with Postgres 16 (UTC), `pip-audit` and the eval gate, and only then pushed to the feature branch; the last run (`4492f80`) was 2609 passed, 3 skipped, and GitHub Actions passed on every commit pushed to the feature branch. The branch was deployed on 2026-12-06 21:19 UTC with the new deploy script, and the owner fast-forwarded `main` (`8533f08 → 56394ec` for the deploy, `→ 4492f80` for the close-out). The decisions behind it are in **ADR-0013** (implemented as written), **ADR-0017** (new: official-page confirmation and evidence policy) and a dated amendment to **ADR-0009**.

| # | Change | Modified/New | Section | Feature | Why (one line) | Source |
|---|---|---|---|---|---|---|
| 1 | v1.11 change theme | Modified | header | — | Records the delivery | 004 |
| 2 | `listed` built; `country` = host country; three new tables; four new columns | Modified | §14 | 004 | Schema now matches the code | 004 data-model, migration `d7f3a1b8c906` |
| 3 | Embeddings stay on Gemini; batches of at most 100 texts | Modified | §21 | 004 | Closes §46 ⚠️ 2 | R-1 |
| 4 | 004 row: delivered; dated notes on the EACEA and T140 wording | Modified | §22 | 004 | Roadmap state; stale wording | deploy record, D-1 |
| 5 | Assumptions A27–A30 | **New** | §27 | 004 | The verified rule, country, indexing and the deploy, as built | ADR-0017, R-3, R-4, D-2 |
| 6 | Host-country normalisation delivered | Modified | §30.3 | 004 | Storage half of the country item is done | R-4 |
| 7 | INDEX at confirmation; DEDUPLICATE by one name key | Modified | §31 | 004 | The listing page is not the record's page; merging by similarity would guess | D-2, OQ-7 |
| 8 | `verified` rule enforced; production numbers | Modified | §32 | 004 | The rule is live | ADR-0017 |
| 9 | Capability label: delivered | Modified | §36 | 004 | Label must match reality | 004 |
| 10 | §46 ⚠️ 2–4 and §47 ⚠️ 2–4 marked decided or resolved | Modified | §46, §47 | 004 | Open items closed | R-1, R-2, D-1 |

**004 decisions and deviations recorded here (the deviation stop rule, §23, requires them in the Blueprint and the PRD):**
- **D-1** — EACEA's "zero grounded candidates" was already fixed by feature 002 (defect T140); re-verified against production on 2026-12-04; no 004 work. EACEA's fetch-failure rate (about 14% over 30 days, against HEC's about 0.5%) is a follow-up, not a 004 item.
- **D-2** — a listing-created record is indexed when the confirmation step finds and fetches its own page, not when discovery finishes (A29, §31).
- **R-1** — embeddings stay on Gemini (§21).
- **R-2** — DAAD, Stipendium Hungaricum and KAUST keep `discovery_role=false`; the robots.txt review moves to 006.
- **R-3** — a one-command deploy script that performs the runbook procedure unchanged (A30).
- **R-4** — `country` is the host / study country; legacy values are kept unmapped in `country_raw` (A28).
- **Found in production (2026-12-07):** (1) `reindex_chunks --apply` deletes **orphan** chunk points, whose scholarship row no longer exists (production had 14, on 2 pages; origin unknown, since no app path deletes scholarship rows except `merge_duplicates`, which merged none); (2) unknown chunk metadata is an **absent** payload key, because Qdrant does not keep null values (the test double now does the same); (3) deploy-script fixes from the owner's first Windows run: an explicit final `exit`, so the CRLF that Windows PowerShell appends when it pipes to `ssh` is never run (T590); the Windows `ssh` prerequisites (runbook §18); a refusal of empty secret input before anything runs (T592); and a shellcheck directive valid on 0.9 to 0.11. Items (1) and (2) are on `main` and run from the next deploy; the 14 orphan points stay in production until then.

**Plan decisions worth naming at architecture level (approved 2026-12-04):** the official URL is replaced only on promotion (OQ-2); an alert may fire for a `listed` record whose only unknown hard criterion is the deadline, and shows its status (OQ-3); dropped alert pairs are counted (`alerts_dropped`), with no retry queue (OQ-4); `listing_complete` stays unset, so absence from a listing never closes a record (OQ-5); a near-duplicate is only marked (OQ-7); an off-domain detail link leaves the record `listed` until 006 (OQ-8).

**Lessons recorded for later features (process, not architecture):**
- A test double can hide real behaviour: the fake Qdrant kept null values that real Qdrant drops, so every test passed while production reported "missing metadata". When production differs, prove it read-only, make the fake match, then fix.
- CI on Linux cannot see Windows-only behaviour (the trailing CRLF). Every deploy starts with a dry run on the owner's machine; it caught this before the real run.
- The full suite is run independently of the worker for every batch, and a partial run is never reported as the whole one. A linter pass caught one vacuous test (literal backspace bytes in a regex) that green tests had hidden.
- Secrets are entered through masked prompts or moved from the VM into a shell variable over `ssh`, never pasted into a remote shell. Both account passwords were reset on 2026-12-07 with the runbook procedure (the unaudited stopgap of §49).

### Consistency audit (v1.11)
- **Agent count stays 5** — 004 changed no agent; the confirmation step, the maintenance commands and the deploy script are a workflow step, operator commands and tooling. ✅
- **Groundedness stricter** — `verified` now needs the record's own page and quoted evidence; the model's confidence is ignored; a fact without a re-found quote stays `unknown`. ✅
- **Governance kept** — pages are found only inside approved registry domains and prefixes; an off-domain link never verifies; A10 and the operator rules of 010 are unchanged. ✅
- **Free-tier stance kept** — every confirmation extraction and embedding passes the 003 budget's backfill class; an unchanged page is not extracted again. ✅
- **ADRs** — ADR-0013 implemented as written; ADR-0017 new; ADR-0009 amended (dated, original text kept); ADR-0010…0012 and 0014…0016 stand. ✅
- **Behaviour kept** — matching verdicts and the conflict-resolution rules are unchanged (a hash test pins `conflict_resolution.py`); student routes are unchanged except that a listing-only record now reads `listed`. ✅
- **Nothing deleted** — every v1.10 sentence is kept; the stale §22 wording is annotated with dated notes, not removed. ✅

### ⚠️ NOT YET DEFINED — needs decision (introduced/confirmed by v1.11)
1. **Paid LLM tier** (§47 ⚠️ 1) — at feature 006. MCP providers, the search channel, the Deep CI key and eval thresholds (§47 ⚠️ 6–9) — unchanged. The external MCP server for Claude / ChatGPT (§48 ⚠️ 4) still awaits the owner.
2. **Document storage backup** and **a domain name** — unchanged (§48 ⚠️ 2–3).
3. **Deterministic extraction rules** still shipped disabled, and the **monitoring tick interval** still 360 minutes (the start-up log at the 004 deploy shows both unchanged). The 60-minute decision (003 task T326, due about 2026-12-06) is overdue and should be taken before 006 adds sources.
4. **14 orphan chunk points** stay in production until `reindex_chunks --apply` runs from an image that contains T591 (after the next deploy).
5. **URL match on a homepage** — `get_by_official_url` returns the first record with a given URL, and 57 listing-created rows share 2 homepage URLs, so a URL match on a homepage can return an unrelated record. Not designed yet (005 or 006).
6. **EACEA fetch failures** (about 14%) and **off-domain detail links** (11 EACEA records stay `listed`) — 006.
7. **Alert e-mail** (post-deploy check 7) was not re-confirmed after the 004 deploy; confirm it on the next alert.
8. **Account recovery** is still the unaudited VM-side password reset (§49); no audited in-product path is scheduled.

**Net effect (v1.11):** a stored scholarship now says honestly what is known about it: `verified` only after its own official page was found, fetched and quoted for a deadline and eligibility; `listed` otherwise; every fact with its evidence quote; one record per scholarship; Q&A chunks only from the record's own page, replaced cleanly on each ingest; `country` with one meaning. A production deploy is one checked command. Build order unchanged: 003 and 004 delivered → **006** → 005 → 011 → 007 → 008/009. Agent count remains **5**.

---

*End of Master Blueprint v1.11 — 5 agents; features 010, 003 and 004 delivered and deployed (security controls of §19 live; LLM quota governed; `verified` means confirmed on the record's own official page); next: 006.*

<!-- The section below is a separate document type (PRD). It defines WHAT/WHY at the product and agent-behavior level. It does not replace or duplicate the architecture defined above. -->

# PART B — PRODUCT REQUIREMENTS DOCUMENT (PRD) — v1

| Field | Value |
|---|---|
| PRD version | v1 |
| Last updated | 2026-09-05 |
| Status | draft |
| Scope | Agent behavior contracts for the 5 agents defined in the Blueprint (§7) |

**Relationship note:** This PRD governs **agent behavior**. The Blueprint above governs **system architecture**. **Blueprint > PRD** in the truth hierarchy for structural decisions; **PRD > Blueprint** for agent-decision-boundary questions. Same agent names, same section numbers (§) as the Blueprint — cross-reference freely.

**How to read each entry:** *Judgment Zone* = where the LLM may reason. *Hard-Gated Zone* = facts/decisions the LLM may NEVER decide; enforced by deterministic non-LLM code, and **LLM output is ignored/overridden if a gate fails**.

---

## B1. Main Orchestrator Agent  *(Blueprint §7.1)*

- **Purpose:** Interpret the user's natural-language request and route it to exactly one capability.
- **Inputs:** User message + user/profile context (current user id, conversation context).
- **Judgment Zone:** Intent understanding; extraction of compound constraints (e.g., "fully funded IT Master's, GRE not required"); which capability/agent/workflow to dispatch to; composing the final reply.
- **Hard-Gated Zone:**
  - Must **not** perform capability work itself (matching, verification, generation) — must delegate. LLM "answers" that bypass the owning component are ignored.
  - Scholarship facts in the final reply must be **schema-structured** (§34) and carry evidence/source — free-text factual claims are not permitted.
- **Outputs:** A dispatched call to one agent/workflow/service; then a composed, schema-structured response back to the user.
- **Failure Behavior:** ⚠️ NOT YET DEFINED IN BLUEPRINT — needs decision (routing-failure policy). General async job pattern (submit→poll/stream, §5 rules) applies to long calls; clarification-on-ambiguous-intent is implied but unspecified.
- **Success Criteria:** Correct dispatch for compound requests; final replies use structured schemas (§34). Tied to Agent tests — routing (§25).

---

## B2. Research / Q&A Agent  *(Blueprint §7.2)*

- **Purpose:** Answer scholarship questions **grounded** in reliable sources, and verify important claims during discovery.
- **Inputs:** Question + scholarship/source context; RAG index; approved connectors.
- **Judgment Zone:** Whether an answer is already grounded in the knowledge base (RAG) vs. needs live official-source research; which approved source to consult; grounding-quality assessment (Self-RAG reflection).
- **Hard-Gated Zone:**
  - **No unsupported claim as fact** (§32). If the grounding-check fails, the LLM's draft answer is **overridden** → escalate to live official-source research; if still unverifiable → labeled **Unknown / could-not-confirm**, never guessed (§15/§32 no-guess).
  - **Official source is final authority**; third-party = signal only. Conflict resolution is a **deterministic policy** (official/current/higher-reliability preferred), not an LLM call (§32).
  - Every answer carries evidence + source + verification label.
- **Outputs:** Grounded answer + evidence + confidence label (Verified / Inferred / Unknown) → back to Main Orchestrator.
- **Failure Behavior:** Weak grounding → live fetch (§12). Source unavailable/timeout → logged to `source_fetch_log`, retried per policy, surfaced as coverage gap; **failed fetch ≠ "no scholarship"** (§33). Unconfirmable → return "could-not-confirm".
- **Success Criteria:** Answers cite a source; unsupported claims labeled Unknown and never fabricated; grounding test passes (§25 anti-hallucination, RAG/retrieval).

---

## B3. Discovery Agent  *(Blueprint §7.3)*

- **Purpose:** Find candidate scholarships matching the profile by orchestrating retrieval across **approved** sources (not the open web at large).
- **Inputs:** Profile + constraints + Source Registry view (approved sources/rules for the relevant countries/types).
- **Judgment Zone:** Which discovery strategies/connectors to run for this profile/country; multi-strategy query planning across dimensions (§30.3); candidate triage; iterating when a source fails or returns thin results.
- **Hard-Gated Zone:**
  - **No self-authorized sources.** A newly seen source becomes a **candidate (pending)** and is **never** treated as authoritative until human approval (§29). Connectors reject any fetch whose `source_id` is not `active` — LLM cannot override this.
  - **Failed fetch ≠ "none found"** — must be logged + retried, surfaced as a coverage gap (§33).
  - Coverage is reported as **measured** (checked/failed/gaps), never asserted as complete (§30.4).
- **Outputs:** Candidate pool (records + provenance) + candidate-source flags + coverage summary → deterministic data-quality pipeline (§31) → Matching.
- **Failure Behavior:** Source unavailable/API/MCP error/timeout → log to `source_fetch_log`, retry per policy (backoff, capped), mark source `failing` after N, surface as coverage gap (§33).
- **Success Criteria:** Profile-driven discovery across ≥2 source types returns ranked, verified, source-attributed results + coverage summary; a discovered source lands as *candidate* (not auto-authoritative). Tied to §22 Phase 2 DoD + §25 source-governance / connector-contract tests.

---

## B4. Application / Submission Agent  *(Blueprint §7.4)*

- **Purpose:** Drive a full application prepare → review → (future) submit, **step-by-step**, requesting missing details and requiring explicit approval at each gate.
- **Inputs:** Target application + user profile/documents + user approvals; the shared workflows it orchestrates (`app_plan`, `doc_pipeline`, `cv_gen`, `sop_gen`, readiness).
- **Judgment Zone:** The next needed step for *this* scholarship/portal; what's still missing; sequencing; which workflow to invoke next; what to request from the user.
- **Hard-Gated Zone:**
  - **Never submit live without explicit human approval** — the final irreversible submit is gated; LLM cannot self-approve (§17, §37). Live external send is deferred to Phase 6.
  - **No fabrication** in generated materials — `ground_check` overrides/rejects any content not traceable to real user data (§16).
  - Deterministic mode parity: the same steps exist as plain buttons; the agent adds no logic the buttons lack.
- **Outputs:** An assembled, approved application case + readiness assessment (labeled Complete / Missing / User-must-obtain / AI-can-generate / Needs-human-review / Needs-official-verification) → Application Tracker / user; (future) a submitted application.
- **Failure Behavior:** Missing item → request from user and pause; blocked → surface as blocked. ⚠️ NOT YET DEFINED IN BLUEPRINT — needs decision (retry/escalation policy for live-submission failures, a Phase 6 concern).
- **Success Criteria:** Agent walks steps, requests missing docs, obtains approvals, outputs a ready case; **button-vs-agent workflow parity** (same case object); **approval-gate enforcement** (nothing advances past a gate without approval). Tied to §22 Phase 4 tests.

---

## B5. Matching Agent (guardrailed)  *(Blueprint §7.5 / §18)*

- **Purpose:** Produce an explainable eligibility / match-strength verdict, reasoning over soft/fuzzy criteria while hard constraints stay rule-locked.
- **Inputs:** Profile + scholarship requirements + **pre-computed hard-constraint & exclusion results** (from the deterministic `hard_constraints` service), passed as **read-only** context.
- **Judgment Zone:** Soft preferences and fuzzy/unstructured criteria only — e.g., "relevant work experience," "research fit," weighing several soft preferences together.
- **Hard-Gated Zone:**
  - **Hard-constraint lock:** GPA threshold, degree level, nationality, deadline, mandatory tests are computed deterministically **before** the agent runs and are **read-only**. The agent cannot alter, override, or re-derive them — **LLM output is ignored/overridden if it contradicts a hard-constraint result.**
  - **Schema-locked output** (Pydantic-enforced §18 verdict object) — no free-text verdicts.
  - **Evidence-required** — every matched/failed/unmet criterion needs an evidence reference or it's rejected by an output guardrail.
  - **No-guess** — any field with `value_status = unknown` (§14) must surface as `missing_information`, never invented.
  - **Bounded tools** — only profile reader / requirement reader / fuzzy-criterion resolver; **no web/search/fetch**.
  - **Deterministic ranking** — the ranking formula stays in the `ranking` service; the agent supplies inputs but never reorders results.
- **Outputs:** The §18 verdict object (eligibility_verdict + match_strength + hard/soft/exclusion breakdown + missing_information + evidence) → deterministic `ranking` service → results.
- **Failure Behavior:** Output failing schema/evidence/no-guess guardrails is **rejected** (not returned). A hard-constraint guardrail violation is a **build-breaking failure**, not a warning (§25). ⚠️ NOT YET DEFINED IN BLUEPRINT — needs decision (runtime fallback when the agent repeatedly fails guardrails: reject-and-retry vs. deterministic-only fallback).
- **Success Criteria:** Passes the fixed **verdict-correctness matrix** (known profile × known scholarship → expected verdict) on every build; **guardrail enforcement test** (hard-constraint lock never overridden) passes. Tied to §22 Phase 1 + §25 Matching.

---

*End of Part B — PRD v1 (draft). Governs agent behavior; defers to the Blueprint for architecture. Items marked ⚠️ require a decision before the relevant phase implements them.*
