# Scholarship AI Assistant — Product Requirements Document (PRD) v1

| Field | Value |
|---|---|
| PRD version | v1.5 (FINAL, amended) |
| Status | **FINAL / LOCKED** — all 8 Open Decisions approved & incorporated (Stage 1 complete); **amended 2026-10-25 (v1.1)** with 4 post-Phase-5 decisions OD-9…OD-12, see §34; **amended 2026-10-27 (v1.2)** after the full-project audit with 3 decisions OD-13…OD-15, see §35; **amended 2026-11-21 (v1.3)** after feature 010 shipped with decision OD-16 (010 D-1…D-4), see §36; **amended 2026-11-30 (v1.4)** after feature 003 shipped with decision OD-17 (003 D-1…D-2), see §37; **amended 2026-12-07 (v1.5)** after feature 004 shipped with decision OD-18 (004 D-1, D-2, R-1…R-4), see §38 |
| Last updated | 2026-12-07 (v1.5); 2026-11-30 (v1.4); 2026-11-21 (v1.3); 2026-10-27 (v1.2); 2026-10-25 (v1.1); v1.0 locked 2026-09-05 |
| Source of truth | Master Blueprint v1.11 (architecture; v1.0 was written against v1.5) — this PRD does not redesign it |
| Document type | Product requirements (WHAT / WHY). Architecture (HOW) stays in the Blueprint. |

**Truth hierarchy.** Blueprint > PRD for structural/architecture decisions; PRD defines product behavior and scope. Section references like *(BP §n)* point to the Master Blueprint for traceability. Requirement IDs (`FR-*`, `NFR-*`) are for downstream Spec-Driven Development.

---

## 1. Document Overview

- **Purpose:** Formalize the product-level requirements for Scholarship AI Assistant so they can be traced into the Blueprint → Phases → Workstreams → Specs → Tests.
- **What this is:** The authoritative statement of *what* the product must do and *why*.
- **What this is not:** An architecture document, an implementation spec, or a rewrite of the Blueprint. Architectural mechanisms (agents, workflows, Qdrant, MCP, LangGraph) appear only as **constraints/dependencies**, not as PRD requirements.
- **Audience:** Product, engineering (Blueprint/Spec authors), and QA.

## 2. Product Vision

Scholarship AI Assistant is an **agentic scholarship intelligence and application-assistance platform** — not a chatbot. It helps a student **discover** scholarships worldwide, **understand** their requirements, **match** them to a personal profile with an explainable verdict, **answer** grounded scholarship questions, **plan and prepare** application materials, **track readiness**, and eventually **assist with submission** under human approval *(BP §1, §64-equivalent vision)*.

It supports Bachelor's, Master's, and PhD scholarships, and — within a governed source strategy — international, country-specific, university, government, provider, and research/fellowship opportunities *(BP §1, §2)*.

## 3. Problem Statement

Students face fragmented, fast-changing scholarship information: opportunities are scattered across less-indexed official and country-specific sources; eligibility and benefits (funding, spouse/dependent, visa, test requirements) are hard to interpret; and generic web/LLM search misses or fabricates details *(BP §Discovery problem, §29–§32)*. Students need a system that finds broadly, verifies against official sources, matches transparently, and helps prepare applications without inventing facts.

## 4. Product Goals

- **G1** Maximize *practical, measurable* global scholarship coverage via a governed multi-source strategy — never claim 100% coverage *(BP §30)*.
- **G2** Give explainable, evidence-backed matching against a constraint-typed profile *(BP §18)*.
- **G3** Answer scholarship questions grounded in verified official sources; never fabricate *(BP §32, §34)*.
- **G4** Help prepare complete, requirement-aware application materials without inventing user facts *(BP §16, §17)*.
- **G5** Keep submission human-approved and never autonomous *(BP §17, §37)*.
- **G6** Demonstrate genuine Agentic AI where reasoning is required, without over-engineering *(BP §7–§9)*.

## 5. Target Users / Personas

- **Primary (MVP): The individual scholarship applicant** — a BS/MS/PhD-seeking student (the product owner is the first user; MVP is a single-user personal tool) *(BP §2)*. Needs global discovery, eligibility clarity, and application preparation help.
- **Secondary (Future SaaS): Multiple independent applicants** — same needs at scale, with tenant isolation *(BP §26, §59-equivalent)*.
- **Decision (OD-7, approved):** The **primary MVP persona is the individual scholarship applicant / student**. Secondary personas (education consultants, agencies, institutions, advisors) are **explicitly Future** and shall **not** be silently added to MVP scope. MVP requirements shall not expand around them.

## 6. User Problems & Jobs-to-be-Done

- "Find scholarships worldwide that fit me" — including less-obvious countries *(BP §30.4)*.
- "Tell me if I'm eligible and *why*" — explainable, not a black-box score *(BP §18)*.
- "Answer a specific question (spouse allowed? GRE required? stipend?) with proof" *(BP §34)*.
- "Check this scholarship URL against my profile" *(BP §3.2, §5.1)*.
- "Plan my application and tell me what documents I still need" *(BP §17)*.
- "Prepare my CV/SOP to the scholarship's actual requirements, using only my real information" *(BP §16)*.
- "Track what's ready and what's missing" *(BP §17)*.

## 7. Product Scope

In scope (product capabilities): authentication; living profile; governed multi-source discovery; scholarship intelligence records; explainable matching; scholarship-URL matching; grounded Q&A; dedicated capability entry points; application planning; document intelligence; CV/SOP generation; application assistant; application tracking/readiness; source verification & coverage; structured outputs. Future: continuous monitoring, coverage analytics, assisted live submission, SaaS multi-tenancy *(BP §2, §36)*.

## 8. MVP Scope

Per Blueprint capability labels *(BP §36)*, the MVP includes:
- Auth + user profile (constraint-typed) — `FR-AUTH`, `FR-PROFILE`
- Controlled Source Registry + initial high-quality source set — `FR-DISC`
- Multi-source discovery + normalization + deduplication + official-source verification — `FR-DISC`, `FR-VERIFY`
- Scholarship database + semantic retrieval where justified — `FR-INTEL`
- Profile matching (hard/soft/exclusion) — `FR-MATCH`
- Scholarship URL matching — `FR-URL`
- Scholarship Q&A + structured responses — `FR-QA`, `FR-OUT`
- Basic application planning + document requirement tracking — `FR-PLAN`, `FR-DOC`
- Basic CV/SOP assistance — `FR-GEN`
- Basic coverage summary (counts + gaps) — `FR-COV`

## 9. Future Scope

- Application/Submission Assistant orchestration (prepare + approvals, no live send) — Post-MVP *(BP §36, Phase 4)*.
- Scheduled source monitoring + notifications, coverage analytics, source-health, semi-automated candidate-source validation — Production *(Phase 5)*.
- Large-scale source/country expansion, **live approval-gated submission**, SaaS multi-tenancy/billing/quotas — Future/Advanced *(Phase 6)*.
  - *Amended 2026-10-25 (v1.1, OD-10):* large-scale source/country expansion is **pulled forward** to feature 006, built after quota governance (003) and trustworthy records (004). Live submission and SaaS multi-tenancy/billing/quotas stay Future *(BP §22, ADR-0012)*.
  - *Amended 2026-10-27 (v1.2, OD-13, OD-14):* after the full-project audit two features are added: **010 security hardening** (closes the NFR-SEC gaps; runs first) and **011 agent layer** (re-implements as genuine agents the behaviour already required by FR-ROUTE, FR-AGENTIC and FR-APP; runs after 005). Build order: **010 → 003 → 004 → 006 → 005 → 011 → 007 → 008/009** *(BP §22 amended order, ADR-0015)*.
  - *Amended 2026-11-21 (v1.3):* **010 is delivered** — deployed 2026-11-20, all post-deploy checks passed. Next: 003 *(BP §22 status update, §48)*.
  - *Amended 2026-12-07 (v1.5):* **003 and 004 are delivered** — 003 deployed 2026-11-29, 004 deployed 2026-12-06. Next: 006 *(BP §22 status updates, §49, §50)*.

## 10. Core User Journeys

- **J1 Discovery → Match → Q&A → Plan:** profile → "find scholarships" → ranked verified results → open one → ask questions → create plan *(BP §3.1, §5.1)*.
- **J2 URL match:** paste a scholarship URL → verdict + gaps + evidence → next action (Q&A / plan / documents) *(BP §3.2)*.
- **J3 Application preparation:** select scholarship → plan → identify materials → upload docs → CV/SOP generated → readiness → human review → (future) submit *(BP §3.3, §17.1)*.

## 11. Functional Requirements (index)

Grouped below in §12–§22. Each capability has **Input → Processing → Output → Next Action** where user-facing *(BP §5.1)*. Processing names product behavior, not architecture.

### 11.1 Intent Routing & Clarification Behavior  (`FR-ROUTE`)  *(OD-1, approved)*

- **FR-ROUTE-1** When the system cannot confidently determine the user's intent or the correct capability, it shall **not guess** and shall **not take an incorrect action** on an uncertain interpretation.
- **FR-ROUTE-2** In such cases the system shall **request clarification** from the user before proceeding.
- **FR-ROUTE-3** When a request legitimately spans multiple capabilities, the system may determine and execute an **appropriate sequence** of actions. *(Product behavior only; orchestration mechanism is a Blueprint concern.)*

## 12. Scholarship Intelligence Requirements  (`FR-INTEL`)

- **FR-INTEL-1** The product shall represent, **where applicable**, per scholarship: name, provider, country, university, program, degree level (BS/MS/PhD/other), field, funding type (see FR-INTEL-5 classification), tuition coverage (amount/percentage where available), stipend, accommodation, travel/airfare, health insurance, visa information, spouse/dependent policy & family benefits, eligibility, nationality restrictions, academic/GPA requirements, IELTS/TOEFL/PTE, GRE/GMAT, age restrictions, work experience, application fee, deadline, intake, required documents, application procedure/method, official application URL, official scholarship URL, official source, opening date, current/closing status, conditions, exceptions, notes *(BP §14)*.
  - *Amended 2026-12-07 (v1.5, OD-18 / R-4):* **country** means the **host / study-destination country** of the scholarship. The nationalities a scholarship accepts are an eligibility requirement (nationality restrictions), never its country. A scholarship held in several countries lists them all; a group or region name (e.g. "Commonwealth countries") is kept as stated and never expanded into member countries; a value whose meaning was never confirmed is kept as recorded and not reinterpreted (FR-INTEL-3).
- **FR-INTEL-2** No scholarship is assumed to contain every field. Each field carries a **value-status**: `known / unknown / not_applicable / conditional / conflicting`, plus a confidence and provenance *(BP §14)*.
- **FR-INTEL-3** Missing information is stored/shown as `unknown` and **never guessed** *(BP §14, §32)*.
- **FR-INTEL-4** Each record carries source provenance and a **last-verified date** *(BP §32)*.
- **FR-INTEL-5 (OD-6, approved)** Funding shall **not** be represented as a simplistic "funded / not funded" flag. It shall use a benefit-status classification: **Fully funded · Substantially funded · Partially funded · Tuition-only · Stipend-only · Other benefit combination · Unknown / not verified**, and shall represent conditions/uncertainty where applicable. The product shall **not** impose a universal percentage threshold for "fully" or "substantially" funded *(BP §14 funding_details)*.

## 13. User Profile Requirements  (`FR-PROFILE`)

- **FR-PROFILE-1** The student shall create and maintain a **living, persistent, updateable** profile (not a one-time form) *(BP §14)*.
- **FR-PROFILE-2** The profile shall support: personal/academic info, education, current degree, target degree/level, target fields, countries/regions, nationality, academic performance/GPA, language tests (IELTS/TOEFL/PTE status), GRE/GMAT status, work/research experience, publications/projects, funding preferences, accommodation/travel preferences, visa/spouse/dependent considerations, skills/background *(BP §14, vision)*.
- **FR-PROFILE-3** The profile shall explicitly classify each criterion as **Hard constraint / Soft preference / Exclusion**, and track **Missing/unknown information** separately *(BP §14 `profile_criteria`, `missing_info`)*.
- **FR-PROFILE-4** Matching (`FR-MATCH`) shall consume these categories differently (see §15).

## 14. Discovery Requirements  (`FR-DISC`)

**Input:** profile + constraints. **Processing:** governed multi-source retrieval → data-quality pipeline. **Output:** ranked, verified, source-attributed results + coverage summary. **Next action:** open / match / Q&A *(BP §3.1, §5.1)*.

- **FR-DISC-1** Discovery shall prioritize fresh, official, and broad-geography sources: government, university (incl. department where relevant), providers/foundations, country-specific portals, international organizations, research/fellowship sources, approved APIs/connectors *(BP §29, §30.1)*.
- **FR-DISC-2** The product shall **not** rely on unrestricted random web search as its primary strategy *(BP §2, §29)*.
- **FR-DISC-3** A **human-defined, controlled Source Registry** shall define trusted sources and their rules; runtime AI/tools operate only within those boundaries *(BP §29)*.
- **FR-DISC-4** Discovery shall support: source discovery, extraction, normalization, deduplication, official-source verification, freshness tracking, expired/closed handling, newly discovered opportunities, and country/source coverage tracking *(BP §31, §32, §30.4)*.
  - *Amended 2026-12-07 (v1.5, OD-18):* the same scholarship seen under slightly different names (case, accents, spacing) is kept as **one record**; a record that only looks similar is flagged for review and never merged by guess.
- **FR-DISC-5** Newly discovered sources become **candidates** requiring governed approval; they are never treated as authoritative automatically *(BP §29)*.
- **FR-DISC-6** Discovery shall support systematic query dimensions (country, university, degree level, field, nationality, funding type, intake, requirements, deadlines) rather than a single generic query *(BP §30.3)*.
- **FR-DISC-7** The product shall **not** claim 100% global coverage; it shall target maximum practical coverage with measurable metrics (§21) *(BP §30.4)*.
- **FR-DISC-8 (v1.1, OD-12)** Approving or rejecting a candidate source shall be restricted to **operators**; an ordinary signed-up user shall not be able to change source authority *(BP §29, ADR-0012)*. *Amended 2026-10-27 (v1.2, OD-13):* the minimal operator restriction is delivered in feature 010 (moved from 004); fuller roles and a review queue remain in feature 006. *(v1.3, OD-16)* Reading a source's fetch log, a monitoring run's per-source outcomes (run detail) and a candidate's validation results is also restricted to operators. Operator status is granted only by a command run on the server. *Delivered in 010 (2026-11-20); there is one operator, the owner.*
- **FR-DISC-9 (v1.1, OD-10)** Coverage shall extend to **national, regional/state and individual-university** scholarship sources in **any country**, for any user's profile, not a fixed country list; new sources still enter only as governed candidates (FR-DISC-5) *(BP §29, §22 roadmap, feature 006)*.

## 15. Matching Requirements  (`FR-MATCH`)

**Input:** profile + scholarship requirements. **Processing:** deterministic evaluation of hard constraints + reasoned evaluation of soft/fuzzy criteria. **Output:** explainable verdict. **Next action:** Q&A / plan *(BP §18, §7.5)*.

- **FR-MATCH-1** Matching shall evaluate **hard constraints, soft preferences, exclusions, and unknown/missing information**, plus structured eligibility and, where needed, fuzzy criteria *(BP §18)*.
- **FR-MATCH-2** Results shall be **explainable**, not an opaque percentage. The user shall see: what matches, what does not, what is unknown, *why*, and the supporting evidence *(BP §18)*.
- **FR-MATCH-3** A **hard-constraint failure** shall be treated differently from a soft-preference mismatch (hard fail → not a match; soft miss → lowers strength/rank) *(BP §18)*.
- **FR-MATCH-4** Output shall use a fixed, structured verdict object: eligibility verdict (Eligible / Likely / Possibly / Not / Unknown-requires-verification) + match-strength (Strong / Possible / Not) + hard/soft/exclusion breakdown + missing information + evidence *(BP §18)*.
- **FR-MATCH-6 (OD-3, approved)** Matching shall be **intelligent** (retain reasoning over soft/fuzzy criteria — do not reduce to rules-only) and shall report **criterion-level outcomes**: **Pass / Fail / Unknown–Needs Verification / Inferred** (Inferred used where a value was reasoned rather than verified). Categories: **hard constraints** (nationality, degree level, GPA, mandatory requirements, deadlines, explicit eligibility), **exclusions** (attributes that disqualify), **soft/fuzzy criteria** (work-experience relevance, academic-field alignment, nuanced preference fit). **Product rule:** a hard eligibility failure must never be overridden merely because other factors are strong *(BP §18, §7.5)*.
- **FR-MATCH-5** *(Product-behavior constraint)* Eligibility "facts" (hard constraints) shall be decided deterministically and shall not be overridable by model judgment *(BP §7.5 guardrails; architecture in Blueprint)*.
- **FR-MATCH-7 (v1.1)** Country and nationality matching shall recognise **names and aliases** (e.g. "USA" / "US" / "United States", local-language names, demonyms such as "Pakistani"), deterministically and the same way for user input and stored records *(BP §30.3, features 004/005)*.

## 16. Scholarship-URL Matching Requirements  (`FR-URL`)

- **Input:** scholarship URL + user profile.
- **Processing:** fetch official page → extract requirements → verify → compare against profile *(BP §3.2, §5.1)*.
- **Output:** match verdict · matched criteria · failed criteria · missing information · evidence · official source.
- **Next action:** ask a question · create application plan · start document preparation.
- **FR-URL-1** The user shall be able to match a **specific known scholarship by URL** without going through full discovery *(BP §5.1)*.

## 17. Q&A Requirements  (`FR-QA`)

- **Input:** question + scholarship/source context. **Output:** structured, evidence-based answer + official source + last-verified + confidence. **Next action:** follow-up / match / plan *(BP §5.1, §34)*.
- **FR-QA-1** The user shall be able to ask about eligibility, funding, stipend, accommodation, visa, spouse/dependents, required tests, GPA, documents, deadline, application process, conditions/exceptions *(BP §34)*.
- **FR-QA-2** Answers shall be **grounded in verified scholarship information**, structured, and controlled — not unrestricted generic LLM output *(BP §32, §34)*.
- **FR-QA-3** When information cannot be verified, the answer shall state **could-not-confirm / Unknown** rather than guess *(BP §32)*.
  - *Amended 2026-12-07 (v1.5, OD-18 / D-2):* answers about a discovered scholarship come only from **its own confirmed official page**; until that page is found the answer is Unknown, never text from a listing page or from another scholarship.

## 18. Document & Application Requirements  (`FR-DOC`, `FR-GEN`)

- **FR-DOC-1** The system shall request missing documents, accept uploads, parse/extract information, associate them to the profile/application, compare against the specific scholarship's requirements, detect missing info and inconsistencies where possible, track readiness, and tell the user exactly what remains *(BP §16)*.
- **FR-GEN-1** CV/SOP and other written materials shall be **requirement-aware** — following a university's specified CV format (e.g., Europass) or specified SOP/motivation questions where applicable *(BP §16)*.
- **FR-GEN-2** Generated materials shall be grounded in the user profile, user-provided documents, and verified scholarship/university/program requirements; the system shall **never fabricate** achievements, experience, publications, employment, grades, or certificates *(BP §16)*.
- **FR-DOC-2** Supported materials (only where the specific scholarship requires them): transcript, degree certificate, passport/ID info, CV, Europass CV, SOP, motivation letter, personal statement, study plan, research proposal/plan, recommendation-letter guidance + recommender info, certificates, language-test docs, GRE/GMAT docs, portfolio, publications, work-experience docs, character certificate, financial docs, scholarship/university-specific forms, other written materials *(BP §17.2)*.
- **FR-DOC-3** Requirements shall be **derived dynamically** from the specific scholarship/university/program — not assumed uniform *(BP §17.2)*.

## 19. Application Planning Requirements  (`FR-PLAN`)

- **FR-PLAN-1** A user shall be able to generate a **structured application plan** for a selected scholarship **without** using the other capabilities *(BP §17, §5.1)*.
- **FR-PLAN-2** The plan shall turn verified requirements into a labeled checklist: `Complete / Missing / User-must-obtain / AI-can-generate / Needs-human-review / Needs-official-verification` *(BP §17)*.

**Application Assistant (`FR-APP`) — Post-MVP** *(BP §36, Phase 4)*:
- **FR-APP-1** Support the journey: scholarship selected → understand requirements → plan → identify materials → request missing docs → identify gaps → prepare/review CV, SOP, other materials → readiness check → user approval → (future) submission *(BP §17.1)*.
- **FR-APP-2** The assistant shall be available as a **step-by-step guided mode** and as **individual deterministic buttons** producing the same result *(BP §17, §5.1)*.
- **FR-APP-3 (OD-2, approved) — Future live submission behavior:** for the future assisted-submission capability, the product shall: retry only **safe/idempotent** operations where appropriate; **never blindly repeat** dangerous or irreversible actions; **clearly communicate submission status** to the user; **record/make failures visible**; require **explicit human approval** for final submission; and provide a **final user review opportunity immediately before** any irreversible submission action *(BP §37)*. *(Future capability — not MVP.)*

## 20. Application Tracking / Readiness  (`FR-TRACK`)

- **FR-TRACK-1** The product shall track saved scholarships, applications, deadlines, missing documents, tasks, and status; and provide a **readiness assessment** using the labels in FR-PLAN-2 *(BP §17)*.
- **FR-TRACK-2** Interview stage and results tracking are **future** *(BP §17)*.

## 21. Authentication & Account Requirements  (`FR-AUTH`)

- **FR-AUTH-1** The product shall provide **Sign up, Login, Logout**, and session/account management *(BP §19, §20)*.
- **FR-AUTH-2** User data shall be **isolated per user** from the MVP, enabling later multi-user SaaS without redesign *(BP §19)*.

## 22. Source / Verification Requirements  (`FR-VERIFY`, `FR-COV`)

- **FR-VERIFY-1** The philosophy shall be: **human-defined trusted-source boundaries → controlled runtime access → extraction → normalization → deduplication → verification → structured intelligence → matching/Q&A/application assistance** *(BP §29, §31)*. **(OD-5, approved)** The governed source ecosystem includes, where applicable: government scholarship portals, official university websites, university department/program pages, official country education portals, providers/foundations, international organizations, research/fellowship sources, and approved scholarship APIs/connectors. The **initial seed source list is not enumerated in this PRD** (no invented list of sites) and is set operationally under governance.
- **FR-VERIFY-2** The LLM shall **not** freely decide which websites are authoritative; source authority is governed *(BP §29)*.
- **FR-VERIFY-3** Third-party APIs/aggregators may be **discovery signals**; the **official source is the preferred final authority** for factual verification *(BP §32)*.
- **FR-VERIFY-4** Each record shall carry: source, source type, official/non-official status, retrieved_at, last_verified_at, current status, deadline, verification status, evidence/provenance *(BP §32)*.
- **FR-VERIFY-5** The product shall distinguish record lifecycle states: newly discovered, verified, unverified, updated, expired, closed, reopened, stale, source-unavailable *(BP §32)*.
- **FR-VERIFY-6** A **failed source retrieval shall not** be interpreted as "no scholarship exists"; failures are logged and retried per policy *(BP §33)*.
- **FR-VERIFY-7** When sources conflict, a defined **conflict-resolution rule** shall prefer the current official source (then more-recent, then higher-reliability); unresolved conflicts are surfaced, not silently chosen *(BP §32)*.
- **FR-VERIFY-8 (v1.1, OD-11)** A record shall be labelled **`verified`** only when confirmed on the scholarship's **own official page** with a **deadline and eligibility** present. A record seen only on a listing page shall carry the weaker status **`listed`** and be shown as such; the lifecycle states in FR-VERIFY-5 remain *(BP §32, ADR-0013, feature 004)*.
  - *Delivered 2026-12-07 (v1.5, OD-18):* "confirmed on its own official page" means the page was found from an approved source's listing by a link naming the scholarship, inside that source's approved domain; it was fetched; and the deadline (a date, or a stated rolling / not-applicable state) and at least one eligibility requirement were each supported by a quote found word for word on that page. The AI's own confidence never counts. A record whose page cannot be found this way, or is on another domain, stays `listed`. Every stored fact keeps its supporting quote. A past deadline marks the record expired, a closing statement on its page marks it closed, and a failed fetch or AI failure changes no record.
- **FR-VERIFY-9 (v1.1, OD-9)** A failure of the **AI/LLM provider** (quota exhausted, outage, unparseable response) shall be recorded distinctly, shall **not** mark the source as failing or change existing records, and shall **not** be shown as "no scholarship found" (extends FR-VERIFY-6) *(BP §33, ADR-0014)*. *Delivered in 003 (v1.4): every LLM-backed route answers any provider failure with a 503 and a retry time, never a 500 (widened by 003 D-2).*
- **FR-COV-1** The product shall expose **measurable coverage**: registered/active/checked/failed sources, last-checked, countries/universities/providers covered, new candidates, verified opportunities, and coverage gaps *(BP §30.4)*.

## 23. Structured Output Requirements  (`FR-OUT`)

- **FR-OUT-1** Responses shall be **structured and controlled**, using intent-specific schemas (eligibility, funding, spouse/dependent, application, matching) — not a single universal template and not unrestricted conversational output *(BP §34)*.
- **FR-OUT-2** Every factual response shall include, where applicable: evidence/source reference, verification status, last-verified date, and next action *(BP §34)*.
- **FR-OUT-3** The product shall avoid: unsupported claims presented as fact, opaque matching scores, and unverified information stated as fact *(BP §18, §32, §34)*.

## 24. Agentic AI Product Requirements  (`FR-AGENTIC`)

- **FR-AGENTIC-1** The product shall demonstrate genuine Agentic AI: autonomous reasoning/planning/orchestration is used **only where required**; deterministic processes use workflows; reusable logic uses services; external access uses tools/connectors *(BP §7–§9)*.
- **FR-AGENTIC-2** Sub-agents shall be introduced only when a single agent genuinely cannot handle a responsibility; unnecessary sub-agents are prohibited *(BP §8)*.
- **FR-AGENTIC-3** *(Behavioral)* Agents that underpin facts (matching, verification) shall be **guardrailed** so model judgment cannot override deterministic facts *(BP §7.5, §32)*.
- *Note:* the specific agent set and boundaries are an **architecture concern** (Blueprint §7–§9), not prescribed here.

## 25. Non-Functional Requirements  (`NFR`)

- **NFR-1 Explainability:** matching and answers must be explainable with evidence *(BP §18, §34)*.
- **NFR-2 Groundedness:** no fabricated scholarship facts or user facts *(BP §16, §32)*.
- **NFR-3 Modularity/evolvability:** MVP → Production → SaaS without rewrite *(BP §2, §26)*.
- **NFR-4 Context efficiency (dev):** the product shall be buildable in independently executable units with artifact-based handoff *(BP §39–§42)* — mechanism owned by Blueprint/process docs.
- **NFR-5 Usability:** dedicated entry points per major intent; long operations must not block the UI *(BP §5, §5.1)*.

## 26. Security & Privacy Requirements  (`NFR-SEC`)

- **NFR-SEC-1** Authentication, authorization, and **per-user data isolation** *(BP §19)*.
- **NFR-SEC-2** Secure handling of sensitive academic/personal documents; secrets/API keys via env/secret management; input validation; access control; logging *(BP §19)*.
- **NFR-SEC-3** One user's information shall never be accessible to another (isolation enforced at the data layer) *(BP §19)*.
- **NFR-SEC-4 (v1.2, OD-13)** When the product fetches a URL supplied by a user or found on a third-party page, it shall not reach private, loopback, link-local, reserved or cloud-metadata addresses, including through redirects: every redirect hop is checked before a request is sent to it *(BP §19 input validation; ADR-0010; amended v1.3, OD-16, ADR-0016)*. Delivered in 010.
- **NFR-SEC-5 (v1.2, OD-13)** The running application shall use database credentials with only the privileges it needs; schema changes (migrations) use separate owner credentials *(BP §19 least-privilege DB)*. *Delivered in 010 (v1.3).*
- **NFR-SEC-6 (v1.2, OD-13)** Credentials and uploads shall be validated: a minimum password strength, a minimum strength for the secret that signs sessions, and size/type limits on uploaded files *(BP §19 secure file handling, input validation)*. *Delivered in 010 (v1.3):* passwords 8 characters to 72 bytes with no composition rules (a password outside the range is refused, never cut); e-mail compared case-insensitively; a session secret of at least 32 characters; uploads up to 10 MiB, PDF recognised by content.
- **NFR-SEC-7 (v1.2, OD-13)** Security-relevant actions (sign-up, source approval/rejection, manually started monitoring runs, submission approvals, granting operator status, **setting a source's extraction rules or check interval** *(v1.4, OD-17)*) shall be recorded in an audit log *(BP §14 `audit_log`, §19 logging; amended v1.3, OD-16; amended v1.4, OD-17)*. Records are written only for actions that succeeded, cannot be changed or deleted by the product, and are readable only by the operator. Delivered in 010; the rules-setting action delivered in 003.

## 27. Reliability / Freshness Requirements  (`NFR-REL`)

- **NFR-REL-1** Freshness is first-class: records carry retrieved_at / last_verified_at / status; stale records are flagged. **Freshness windows are configurable per source characteristics** rather than one universal period (OD-4) *(BP §32)*.
- **NFR-REL-2** Failure/retry handling for sources, APIs, extraction, and verification; failures surface as coverage gaps *(BP §33)*.
- **NFR-REL-3 (Future)** Continuous monitoring of approved sources for new/changed scholarships, deadline changes, open/closed status, updated requirements *(BP §35, Phase 5)*. **(OD-8, approved)** Future monitoring shall support **in-app** and **email** notifications, and shall remain **extensible** to additional channels later — without expanding MVP scope to every possible channel now. *Amended 2026-11-21 (v1.3, OD-16):* e-mail notifications are **live**, sent through the owner's Gmail account; an alert always appears in the app even when e-mail sending fails, and the user sees only a short reason, never server text *(BP A25)*.
- **NFR-REL-4 (v1.1, OD-9)** AI usage shall be **budgeted**: the product shall operate within the available LLM allowance, keep a share reserved for user-facing requests, defer background work instead of failing it, and when the allowance is spent shall tell the user **"temporarily unavailable, try again after <time>"** — never a server error, an empty answer, or a misleading "unknown"/"not eligible" result *(BP §21, §27 A16/A26, ADR-0014, feature 003)*. *Delivered in 003 (v1.4):* a configurable daily allowance per request type (default 20 for generation), an 8-request default reserve for user-facing work, and four priority classes; a refused one-off request (e.g. classification) is queued and drained later rather than dropped (FR-BUDGET-13 equivalent).
- **NFR-REL-5 (v1.1, OD-9)** Monitoring shall be **cost-aware**: an unchanged page shall not trigger a new AI extraction, each source shall be checked about as often as it actually changes, and a periodic full re-check shall prevent a wrong "unchanged" signal from hiding a change *(BP §35)*. *Delivered in 003 (v1.4):* a content fingerprint skips the LLM call on an unchanged page (forced full re-check at least every 7 days); per-source cadence derives from the source's declared update frequency. The 360-minute monitoring interval (NFR-REL stopgap since v1.7) is unchanged by this delivery; lowering it is a separate, owner-pending decision.
- **NFR-REL-6 (v1.1)** **Accuracy is not traded for cost**: saving quota shall never mean a lighter/less accurate model, skipped verification, or dropped findings *(BP §27 A14)*.

## 28. Success Metrics / KPIs

Derived from Blueprint-defined measurables. **(OD-4, approved)** The product goal is **maximum practical, measurable global coverage + freshness + official verification** — it shall **not** claim or promise discovery of 100% of scholarships worldwide. Exact numeric KPI targets are **not invented here**; they remain **future measurable targets / operational configuration**.
- **KPI-1 Source coverage:** active/checked sources; coverage-gap count *(BP §30.4)*.
- **KPI-2 Geographic/entity coverage:** country/region coverage; university/provider coverage *(BP §30.4)*.
- **KPI-3 Extraction success rate:** % of attempted extractions that succeed.
- **KPI-4 Verification rate:** % of presented facts with `verified` status + source.
- **KPI-5 Data freshness:** % records within their freshness window — **configurable per source characteristics**, not a single universal period.
- **KPI-6 Duplicate rate:** % duplicates after deduplication.
- **KPI-7 Matching quality/accuracy:** verdict-correctness matrix pass rate; **zero** hard-constraint guardrail violations (build-breaking) *(BP §25, §7.5)*.
- **KPI-8 Groundedness:** anti-hallucination pass rate; % answers with evidence; % unconfirmable correctly labeled Unknown *(BP §25, §34)*.
- **KPI-9 System failure/retry rate:** source/API/extraction/verification failure and retry counts *(BP §33)*.
- **KPI-10 AI quota use (v1.1):** LLM requests per day by priority class against the allowance; requests skipped as unchanged; requests deferred *(BP §35, feature 003)*. *Measurable since 003 (v1.4)* at the operator-only `GET /monitoring/budget` route.
- **KPI-11 Verified share (v1.1):** % of stored scholarships that are `verified` under FR-VERIFY-8, versus `listed` *(feature 004)*. *Measurable from 2026-12-07 (v1.5):* `GET /coverage` reports listed and verified counts separately (post-deploy check 17); at the 004 deploy every record was `listed` or `unverified` and none `verified`, and records are promoted as their own pages are confirmed.

## 29. Acceptance Criteria (product-level, from phase DoDs)

- **AC-1 (MVP core):** paste a real scholarship URL → explainable verdict + gaps; ask "does it require GRE?" → grounded answer with source + Verified/Inferred/Unknown label *(BP §22 Phase 1)*.
- **AC-2 (Discovery):** profile-driven discovery across ≥2 source types → ranked, verified, source-attributed results + coverage summary; a new source lands as candidate, not auto-authoritative *(BP §22 Phase 2)*.
- **AC-3 (Docs/Gen):** upload transcript → associated + satisfies a requirement; CV/SOP generated grounded only in real data *(BP §22 Phase 3)*.
- **AC-4 (Planning/Assistant):** "create the application plan" → labeled checklist + readiness; assistant requests missing items and obtains approvals; button-vs-agent parity *(BP §22 Phase 4)*.
- **AC-5 (Integrity):** matching verdict-correctness matrix passes and hard-constraint lock is never overridden (build-breaking) *(BP §25)*.
- **AC-6 (Reachability) (v1.2, OD-15):** every user-facing capability is reachable from an entry point (an API route, the scheduler, or an operator command) and is proven by a test that starts from that entry point; a capability that exists only as internal code does not count as delivered *(BP §23, amended v1.8)*.

## 30. Out of Scope (for MVP)

- Live external application submission *(future — BP §37, Phase 6)*.
- Scheduled monitoring + notifications, coverage analytics dashboards, semi-automated source validation *(Production — Phase 5)*.
- SaaS multi-tenancy, billing, quotas *(Future — Phase 6)*.
- Advisor/agency/multi-role personas *(not defined)*.

## 31. Dependencies & Constraints

- **Constraint C-1:** Discovery depends on a governed Source Registry with an initial curated source set *(BP §29)*.
- **Constraint C-2:** Verified facts depend on reachable official sources; unreachable → could-not-confirm, not fabricated *(BP §32, §33)*.
- **Constraint C-3:** Human approval is mandatory before any future live submission *(BP §17, §37)*.
- **Constraint C-4 (architecture, not a PRD requirement):** agents/workflows/services/tools split, PostgreSQL/Qdrant/file-storage boundaries, MCP/API connectors, LangGraph/LangChain/OpenAI Agents SDK — defined in the Blueprint *(BP §6–§15)*.
- **Dependency D-1 (dev process):** Workstream-based, artifact-handoff development *(BP §39–§42)*.
- **Constraint C-5 (v1.1, OD-9):** the AI provider runs on a **free tier** (observed about 20 generation requests/day per project); the paid-tier decision is deferred to feature 006 *(BP §21, ADR-0012)*.

## 32. Resolved Decisions (formerly Open) — all approved

All 8 decisions are **approved and incorporated**. None remain open at the product level for MVP.

| ID | Decision (approved) | Incorporated in |
|---|---|---|
| OD-1 | On uncertain intent: don't guess, request clarification; may sequence multi-capability requests | §11.1 FR-ROUTE-1..3 |
| OD-2 | Future submission: idempotent-only retry, no blind repeat of irreversible actions, status visible, failures recorded, explicit human approval + final review | §19 FR-APP-3 |
| OD-3 | Intelligent matching; hard/exclusion/soft categories; criterion outcomes Pass/Fail/Unknown/Inferred; hard fail never overridden | §15 FR-MATCH-6 |
| OD-4 | Max practical measurable coverage (no 100% claim); tracked KPIs; freshness configurable per source; numeric targets deferred as operational config | §28 KPIs, §27 NFR-REL-1 |
| OD-5 | Governed source ecosystem; official verification priority; new source not auto-trusted; seed list not invented | §22 FR-VERIFY-1..7 |
| OD-6 | Funding classification (Fully/Substantially/Partially/Tuition-only/Stipend-only/Other/Unknown); no universal % threshold | §12 FR-INTEL-5 |
| OD-7 | Primary MVP persona = individual applicant; consultants/agencies/institutions = Future, not silently in MVP | §5 |
| OD-8 | Future monitoring notifications: in-app + email, extensible; no MVP over-expansion | §27 NFR-REL-3 |
| OD-9 *(v1.1, 2026-10-25)* | Stay on the free AI tier until feature 006; govern AI usage with a central budget, a user-facing reserve, unchanged-page skip and cost-aware monitoring; provider failures are not source failures; accuracy is never traded for cost | §27 NFR-REL-4..6, §22 FR-VERIFY-9, §31 C-5 *(ADR-0012, ADR-0014)* |
| OD-10 *(v1.1, 2026-10-25)* | Large-scale coverage (national, regional, university, any country) pulled forward from Phase 6; build order 003 → 004 → 006 → 005 → 007 → 008/009 | §9, §14 FR-DISC-9, §34 *(ADR-0012)* |
| OD-11 *(v1.1, 2026-10-25)* | "Verified" = confirmed on the scholarship's own official page with deadline and eligibility; listing-only = `listed` | §22 FR-VERIFY-8, KPI-11 *(ADR-0013)* |
| OD-12 *(v1.1, 2026-10-25)* | Source approval restricted to operators | §14 FR-DISC-8 *(ADR-0012)* |
| OD-13 *(v1.2, 2026-10-27)* | Security gaps found by the full-project audit are closed first (feature 010, before 003); the minimal operator restriction moves from 004 to 010 | §9, §14 FR-DISC-8, §26 NFR-SEC-4…7, §35 *(ADR-0015)* |
| OD-14 *(v1.2, 2026-10-27)* | The agent behaviour required by FR-ROUTE, FR-AGENTIC and FR-APP is re-implemented as genuine agents in feature 011, after 005 (framework per Blueprint §21) | §9, §35 *(ADR-0015)* |
| OD-15 *(v1.2, 2026-10-27)* | A capability counts as delivered only when it is reachable from an entry point and tested from it | §29 AC-6 |
| OD-16 *(v1.3, 2026-10-29)* | Security hardening scope fixed by the owner: redirect-aware address check including candidate validation; operator-only reads of fetch logs, monitoring run detail and candidate validations; operator grants audited; Gmail (App Password) as the mail provider | §9, §14 FR-DISC-8, §26 NFR-SEC-4, NFR-SEC-7 (ADR-0016) |
| OD-17 *(v1.4, manager decisions during 003 specification)* | Quota-governance scope fixed: the `source_rules set` operator command is an audited action; the temporary-unavailable answer (HTTP 503 + retry time) covers any provider failure on a user-facing route, not only an exhausted allowance | §22 FR-VERIFY-9, §26 NFR-SEC-7, §27 NFR-REL-4 (ADR-0014 amendments D-1, D-2) |
| OD-18 *(v1.5, manager decisions 2026-12-04 under the owner's "best option, no compromise" delegation)* | Trustworthy-records scope fixed: `country` is the host / study country and legacy values are kept unmapped (R-4); a discovered record is indexed for Q&A only when its own page is confirmed (D-2); embeddings provider unchanged (R-1); DAAD, Stipendium Hungaricum and KAUST stay discovery-off until 006 (R-2); one-command deploy (R-3); the EACEA zero-candidate item was already resolved by 002 (D-1) | §12 FR-INTEL-1, §14 FR-DISC-4, §17 FR-QA-3, §22 FR-VERIFY-8, §28 KPI-11 (ADR-0013, ADR-0017) |

**Remaining operational (non-blocking) configuration** — not product Open Decisions: exact numeric KPI targets and per-source freshness windows (set during operations, per OD-4); the concrete initial seed source list (set under governance, per OD-5). These are intentionally deferred and do **not** block PRD lock.

## 33. Traceability to Existing Blueprint Requirements

| PRD area | Blueprint source |
|---|---|
| Vision, scope, MVP/future | §1, §2, §36 |
| Auth & isolation | §19, §20 |
| Living, constraint-typed profile | §14 |
| Scholarship intelligence + value-status | §14 |
| Governed multi-source discovery | §29, §30 |
| Data-quality pipeline | §31 |
| Verification, provenance, conflict, freshness | §32 |
| Failure/retry, coverage | §33, §30.4 |
| Matching (explainable, hard/soft/exclusion) | §18, §7.5 |
| URL matching | §3.2, §5.1 |
| Q&A grounded + schemas | §7.2, §34 |
| Capability entry points (I/O/O/Next) | §5, §5.1 |
| Application planning | §17 |
| Document intelligence, CV/SOP | §16, §17 |
| Application assistant | §7.4, §17.1–§17.2 |
| Tracking/readiness | §17 |
| Future submission | §37, §7.4 |
| Continuous monitoring | §35 |
| Agentic principle | §7–§9 |
| Structured output | §34 |
| Security/privacy | §19 |
| Phases / acceptance | §22, §25 |
| Dev continuity (dependency) | §39–§42 |
| AI quota governance, cost-aware monitoring *(v1.1)* | §21, §27 A14/A16, §33, §35; ADR-0014; feature 003 |
| Verified vs listed *(v1.1)* | §14, §32, §27 A15; ADR-0013; feature 004 |
| Operator-only source approval; coverage at every level *(v1.1)* | §29, §27 A17/A18, §22 roadmap; ADR-0012; features 004/006 |
| Country names and aliases *(v1.1)* | §30.3; features 004/005 |
| Post-Phase-5 roadmap 003–009 *(v1.1)* | §22 (roadmap table), §46 |
| Security hardening; NFR-SEC-4…7 *(v1.2)* | §19, §14 `audit_log`; ADR-0010, ADR-0015; feature 010 |
| Agent layer re-implementation *(v1.2)* | §7, §7.0, §10, §15, §21, Part B; ADR-0015; feature 011 |
| Reachability acceptance AC-6 *(v1.2)* | §23 (amended v1.8) |
| Amended roadmap 010 → … → 008/009 *(v1.2)* | §22 (amended build order), §47 |
| 010 delivered; OD-16 *(v1.3)* | §14, §19, §20, §22 status update, §27 A22–A25, §48; ADR-0016 |
| 003 delivered; OD-17 *(v1.4)* | §14, §21, §22 status update, §27 A26, §33, §35, §36, §49; ADR-0014 |
| 004 delivered; OD-18 *(v1.5)* | §14, §21, §22 status update, §27 A27–A30, §30.3, §31, §32, §36, §50; ADR-0013, ADR-0017, ADR-0009 (amended) |

## 34. Amendments — v1.1 *(2026-10-25)*

v1.0 was locked on 2026-09-05. After Phase 5 shipped, a gap analysis (`docs/blueprint-gap-analysis.md`) compared this PRD and the Blueprint with the built system. Four product decisions followed (OD-9…OD-12). They are added here without changing or deleting any v1.0 requirement; existing IDs are unchanged and new IDs continue each series.

| # | Change | Section | Decision | Why (one line) |
|---|---|---|---|---|
| 1 | Version, status, date, source of truth → Blueprint v1.7 | header | — | Records the amendment |
| 2 | Large-scale expansion pulled forward | §9 | OD-10 | Product goal needs broad coverage before SaaS |
| 3 | FR-DISC-8 operator-only approval; FR-DISC-9 coverage at every level, any country | §14 | OD-12, OD-10 | Any user could approve sources; coverage was 5 sources |
| 4 | FR-MATCH-7 country names and aliases | §15 | — (gap analysis) | Exact-string matching missed common names |
| 5 | FR-VERIFY-8 verified vs listed; FR-VERIFY-9 provider failures | §22 | OD-11, OD-9 | "Verified" overstated; a quota error looked like a site failure |
| 6 | NFR-REL-4..6 AI budget, cost-aware monitoring, accuracy not traded for cost | §27 | OD-9 | Monitoring alone exceeded the free quota |
| 7 | KPI-10 AI quota use; KPI-11 verified share | §28 | OD-9, OD-11 | Both must be measurable |
| 8 | Constraint C-5 free tier | §31 | OD-9 | The constraint was not written down |
| 9 | OD-9…OD-12 | §32 | — | Decision record |
| 10 | Traceability rows | §33 | — | Each new item traces to the Blueprint |

**Roadmap after Phase 5 (product view):** 003 AI quota governance → 004 trustworthy records → 006 coverage at scale → 005 matching for any profile → 007 application assistance → 008 frontend / 009 evals & KPIs *(BP §22 roadmap table)*.

**v1.1 consistency audit:** no MVP requirement was removed or weakened; governance (FR-DISC-3/5, FR-VERIFY-2) is narrowed, not loosened; groundedness is stricter (FR-VERIFY-8); the no-100%-coverage rule (FR-DISC-7, OD-4) still holds alongside FR-DISC-9; the free-tier constraint does not override accuracy (NFR-REL-6). No contradiction found.

## 35. Amendments — v1.2 *(2026-10-27)*

A full-project audit (`docs/full-project-audit.md`, merged 2026-10-26) compared every requirement in this PRD with the code: of 92 IDs judged, **26 met, 50 partly met, 16 not met**. Three product decisions followed (OD-13…OD-15). They are added without changing or deleting any v1.0 or v1.1 requirement; existing IDs are unchanged and new IDs continue each series.

| # | Change | Section | Decision | Why (one line) |
|---|---|---|---|---|
| 1 | Version, status, date, source of truth → Blueprint v1.8 | header | — | Records the amendment |
| 2 | Features 010 and 011; amended build order | §9 | OD-13, OD-14 | Security first; genuine agents after correct tools |
| 3 | FR-DISC-8 delivered in 010 | §14 | OD-13 | Any signed-up user can still approve sources |
| 4 | NFR-SEC-4…7 | §26 | OD-13 | Make the Blueprint §19 controls testable product requirements |
| 5 | AC-6 reachability | §29 | OD-15 | A capability passed its tests while no route reached it |
| 6 | OD-13…OD-15 | §32 | — | Decision record |
| 7 | Traceability rows | §33 | — | Each new item traces to the Blueprint |

**Roadmap after the audit (product view):** 010 security hardening → 003 AI quota governance → 004 trustworthy records → 006 coverage at scale → 005 matching for any profile → 011 agent layer → 007 application assistance → 008 frontend / 009 evals & KPIs *(BP §22 amended build order)*.

**v1.2 consistency audit:** no requirement was removed or weakened; NFR-SEC-4…7 make the intent of NFR-SEC-2 explicit and testable; FR-ROUTE, FR-AGENTIC and FR-APP are unchanged — feature 011 is how they get met; the free-tier constraint (C-5) still holds until 006, which runs before 011; architecture choices (C-4) stay in the Blueprint. No contradiction found.

## 36. Amendments — v1.3 *(2026-11-21)*

Feature **010 security hardening** shipped: merged on 2026-11-02, deployed on 2026-11-20, all post-deploy checks passed on 2026-11-21. While specifying it, the owner fixed its scope in one product decision, OD-16, covering 010 spec D-1…D-4 (approved 2026-10-29 under the owner's "best option, no compromise" delegation). It is added here without changing or deleting any earlier requirement; existing IDs are unchanged. (010's fifth deviation, D-5 — how the database password is set on Neon — is operational and recorded only in the Blueprint.)

| # | Change | Section | Decision | Why (one line) |
|---|---|---|---|---|
| 1 | Version, status, date, source of truth → Blueprint v1.9 | header | — | Records the amendment |
| 2 | 010 delivered | §9 | — | Roadmap state |
| 3 | FR-DISC-8: six operator-only capabilities; owner is the only operator; set only on the server | §14 | OD-16 (D-2) | Reading run details and fetch logs also exposes operator data |
| 4 | NFR-SEC-4: "reach" includes redirects | §26 | OD-16 (D-1) | A redirect could otherwise lead to an internal address |
| 5 | NFR-SEC-5, NFR-SEC-6: delivered, with the concrete limits | §26 | — | The rules are now measurable |
| 6 | NFR-SEC-7: operator grant audited | §26 | OD-16 (D-3) | Who holds operator rights must be traceable |
| 7 | NFR-REL-3: e-mail notifications live via the owner's Gmail | §27 | OD-16 (D-4) | E-mail alerts had never been sent |
| 8 | OD-16 | §32 | — | Decision record |
| 9 | Traceability row | §33 | — | Each new item traces to the Blueprint |

**Roadmap (product view):** ~~010~~ delivered → 003 AI quota governance → 004 trustworthy records → 006 coverage at scale → 005 matching for any profile → 011 agent layer → 007 application assistance → 008 frontend / 009 evals & KPIs.

**v1.3 consistency audit:** no requirement was removed or weakened; NFR-SEC-4 and NFR-SEC-7 became stricter (redirects, operator grant); FR-DISC-8 is narrowed further, never loosened; student-facing capabilities are unchanged; architecture details (the database role, the hosting) stay in the Blueprint (C-4). No contradiction found.

## 37. Amendments — v1.4 *(2026-11-30)*

Feature **003 LLM quota governance and cheap monitoring** shipped: merged on 2026-11-28, deployed on 2026-11-29, 11 of 13 post-deploy checks passed (2 MANUAL, confirmed by hand). While specifying it, the manager recorded two dated deviations as one product decision, OD-17, covering 003 spec D-1 and D-2. It is added here without changing or deleting any earlier requirement; existing IDs are unchanged.

| # | Change | Section | Decision | Why (one line) |
|---|---|---|---|---|
| 1 | Version, status, date, source of truth → Blueprint v1.10 | header | — | Records the amendment |
| 2 | 003 delivered | §9-equivalent roadmap note | — | Roadmap state |
| 3 | FR-VERIFY-9: delivered — every LLM route answers a provider failure with 503, never 500 | §22 | OD-17 (D-2) | A quota error must never look like a server error |
| 4 | NFR-SEC-7: extended to the `source_rules set` operator command | §26 | OD-17 (D-1) | Who changes a source's extraction rules or interval must be traceable |
| 5 | NFR-REL-4, NFR-REL-5: delivered, with the concrete numbers | §27 | — | The budget and cadence mechanisms are now measurable, not only designed |
| 6 | KPI-10: measurable at `GET /monitoring/budget` | §28 | — | The route operators use is now built |
| 7 | OD-17 | §32 | — | Decision record |
| 8 | Traceability row | §33 | — | Each new item traces to the Blueprint |

**Roadmap (product view):** ~~010~~ delivered → ~~003~~ delivered → 004 trustworthy records → 006 coverage at scale → 005 matching for any profile → 011 agent layer → 007 application assistance → 008 frontend / 009 evals & KPIs.

**v1.4 consistency audit:** no requirement was removed or weakened; NFR-SEC-7 and FR-VERIFY-9 became stricter (one more audited action, one more failure kind answered safely); the free-tier constraint (C-5) is now an enforced gate, not only an assumption; student-facing capabilities (matching, Q&A, alerts) are unchanged; the deterministic extraction rules this feature built are shipped disabled, so no groundedness rule (NFR-2, NFR-REL-6) is weakened; architecture details (the budget gate's internals, the database tables) stay in the Blueprint (C-4). No contradiction found.

## 38. Amendments — v1.5 *(2026-12-07)*

Feature **004 trustworthy scholarship records** shipped: deployed on 2026-12-06, every automated post-deploy check passed (3 manual), and `main` was updated on 2026-12-07. The decisions taken while specifying and building it are recorded as one product decision, OD-18 (004 spec D-1, D-2 and the manager decisions R-1…R-4). It is added without changing or deleting any earlier requirement; existing IDs are unchanged. (R-1 embeddings, R-3 deploy automation and the deviations found in production are architecture or operations and are recorded only in the Blueprint, §50.)

| # | Change | Section | Decision | Why (one line) |
|---|---|---|---|---|
| 1 | Version, status, date, source of truth → Blueprint v1.11 | header | — | Records the amendment |
| 2 | 003 and 004 delivered | §9 | — | Roadmap state |
| 3 | FR-INTEL-1: country = host / study country | §12 | OD-18 (R-4) | Stored values mixed host country and eligible nationality |
| 4 | FR-DISC-4: one record per scholarship; similar records flagged, never merged by guess | §14 | OD-18 | Duplicates existed; merging by similarity would guess |
| 5 | FR-QA-3: answers only from the record's own confirmed page | §17 | OD-18 (D-2) | A listing page is not the record's page |
| 6 | FR-VERIFY-8: delivered, with what "confirmed" means | §22 | OD-18 | The rule is now enforced and testable |
| 7 | KPI-11: measurable | §28 | — | Listed and verified are counted separately |
| 8 | OD-18 | §32 | — | Decision record |
| 9 | Traceability row | §33 | — | Each new item traces to the Blueprint |

**Roadmap (product view):** ~~010~~ delivered → ~~003~~ delivered → ~~004~~ delivered → 006 coverage at scale → 005 matching for any profile → 011 agent layer → 007 application assistance → 008 frontend / 009 evals & KPIs.

**v1.5 consistency audit:** no requirement was removed or weakened; FR-VERIFY-8 and FR-QA-3 became stricter (own-page evidence; no answers from listing text); FR-INTEL-1 gains a definition, not a new field; the no-guess rules (FR-INTEL-3, FR-QA-3) are applied to legacy country values and to records whose page is not found; the EACEA item (D-1) needed no requirement; student-facing matching verdicts are unchanged. No contradiction found.

---

# PRD Validation Report (Stage 1 — Final)

**1. Requirements captured**
All product-level capabilities from the Blueprint plus the 8 approved decisions: auth; living constraint-typed profile; intent routing/clarification; governed multi-source discovery; comprehensive scholarship intelligence with value-status; **funding classification (OD-6)**; explainable **intelligent matching with criterion-level outcomes (OD-3)**; URL matching; grounded structured Q&A; dedicated capability entry points; application planning; document intelligence; requirement-aware CV/SOP generation; application assistant with **future-submission safety rules (OD-2)**; tracking/readiness; source verification/provenance/conflict/freshness/failure-retry; **measurable coverage & configurable freshness (OD-4)**; **governed source strategy (OD-5)**; structured output; agentic principle; security/isolation; **monitoring notifications (OD-8)**; MVP-vs-future labeling with **primary persona locked (OD-7)**; acceptance criteria.

**2. Requirements that were ambiguous — now resolved**
The three previously-ambiguous items (KPI targets, personas, funding classification) are resolved by OD-4, OD-7, and OD-6 respectively. Numeric KPI targets and per-source freshness windows are intentionally deferred as **operational configuration** (per OD-4), and the concrete seed source list as **governed operational setup** (per OD-5) — neither blocks lock.

**3. Open decisions**
**None remaining.** All 8 (OD-1…OD-8) are approved and incorporated (see §32 mapping). Deferred numeric targets / seed list are operational configuration, not product Open Decisions.

**4. Conflicts discovered / consistency audit**
No contradictions. Audit checks performed and passed:
- Matching (§15) ↔ OD-3: consistent — intelligent reasoning retained; hard failure never overridden; criterion outcomes Pass/Fail/Unknown/Inferred added.
- Coverage (§14, §22, §28) ↔ "maximum practical coverage": consistent — no 100% claim anywhere.
- Funding terms (§12) ↔ OD-6: consistent — classification set replaces "funded/not funded"; no universal % threshold.
- Persona (§5, §30) ↔ OD-7: consistent — individual applicant primary; others explicitly Future.
- Notifications (§27) ↔ OD-8: consistent — in-app + email, extensible, MVP not over-expanded.
- Future submission (§19, §30) ↔ OD-2 & human approval: consistent — explicit approval + final review + idempotent-only retry; remains Future, not MVP.
- Source verification (§22) ↔ OD-5: consistent — governed, official-priority, no auto-trust of new sources.
- Routing/clarification (§11.1) ↔ OD-1: consistent — no guessing; clarify; may sequence multi-capability requests.
- MVP-vs-Future scope: intact — no future capability silently promoted to MVP.

**5. Readiness**
The PRD is internally consistent, standalone, and requires no chat history to understand. All approved decisions are incorporated with preserved requirement IDs and traceability.

**PRD STATUS: FINAL / LOCKED ✅** (Stage 1 complete — consistency audit passed.) **Amended to v1.1 on 2026-10-25** (OD-9…OD-12, §34; v1.1 consistency audit passed). **Amended to v1.2 on 2026-10-27** (OD-13…OD-15, §35; v1.2 consistency audit passed). **Amended to v1.3 on 2026-11-21** (OD-16, §36; v1.3 consistency audit passed). **Amended to v1.4 on 2026-11-30** (OD-17, §37; v1.4 consistency audit passed). **Amended to v1.5 on 2026-12-07** (OD-18, §38; v1.5 consistency audit passed).

*Scope note:* Excludes architecture, implementation specs, and code, per request. Ready to derive/confirm the Master Blueprint and subsequent Spec-Driven artifacts in a later stage.
