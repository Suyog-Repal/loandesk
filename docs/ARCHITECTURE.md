# LoanDesk architecture

Status: the calculations, policy rules, PDF reading, extraction with Groq or Gemini and note drafting are implemented and tested, along with the project scaffolds. The database, anonymous workspaces, background processing and REST API are implemented and tested. The interface is implemented, from the dashboard to the final decision. The API runs on Render, with the web app configured for Vercel. Gemini, accounts and Docker Compose are planned.

## Overview

```mermaid
flowchart LR
  B[Browser] --> V[Vercel: React app]
  V -->|/api proxy| F[Render: FastAPI]
  F --> N[(Neon Postgres)]
  F --> L[Groq or Gemini]
```

One frontend, one API and one database. There is no queue service, vector store or agent framework, because the flow is a fixed sequence over a few short documents.

| Choice | Reason |
| --- | --- |
| React, TypeScript, Vite, Tailwind | Requested. The few shared components are in `components/ui` and dialogs use the browser's own `<dialog>`, so no shadcn/ui component has been needed yet |
| FastAPI and Pydantic | Typed validation of requests and model output |
| Postgres, SQLAlchemy, Alembic | Decisions and history need transactions |
| PDFs stored in Postgres | Render's free disk is temporary. Suits a demo, not real volume |
| PyMuPDF | Gives text and positions for highlighting evidence. Its AGPL licence needs review before commercial use |
| Groq, with Gemini as fallback | Free tiers, behind one interface |

## Processing

| Step | Done by | Result |
| --- | --- | --- |
| 1. Parse | PyMuPDF | Text and word positions for each page |
| 2. Extract | LLM | Slip fields, and transactions labelled salary, EMI, bounce or other, each with a quote |
| 3. Verify | Code | Quotes and amounts found on the page, every row read, labels fit the wording, months complete, running balance adds up |
| 4. Calculate | Code | Income, EMIs, average balance, EMI, FOIR, eligible amount |
| 5. Apply policy | Code | Nine results and one recommendation |
| 6. Draft note | LLM | Prose from the results above, never from the documents |

**The model never calculates or decides.** It does not see policy limits during extraction, so it cannot steer a value towards a pass. Rules and formulas are in [LENDING_POLICY.md](LENDING_POLICY.md).

**Evidence.** A quote is matched to its page after normalising spaces. The value is parsed from the quote by code and must equal the extracted value. If a model quotes a figure without its label, code adds the words just before it on the line and repeats the same check. A failed match makes the fact unverified. This proves the text exists, not that the label is right, so the officer still reviews.

**Row checks.** The model sees one page at a time. Code then looks for lines with a date and two amounts that no extracted row covers, because a payment and its return cancel out and the running balance alone would not show that both were skipped. Debit or credit is taken from the change in the printed balance when that settles it. It also compares each label with the row's wording: a credit that says "return" or "insufficient" must be a bounce, and a debit that says "EMI" or "loan" must be an EMI. If a row is unconfirmed, skipped or doubtful, every figure from the statement becomes unavailable.

**Transaction patterns.** Code lists points for the officer: salary moved out within three days, a large credit that is not salary, identical transactions, a balance below zero, and a salary credit that names neither salary nor the employer. They are not policy rules and do not change the recommendation.

**Note check.** The model sees only the rule findings. Each figure it uses must come from a rule cited in the same sentence, with the same ₹ or % sign. Two figures compared in a sentence must really stand in that order. The note must state the same recommendation and no other, name each rule that did not pass, and not suggest wrongdoing. Code writes the outcome and the key figures. If not, a template note is used and labelled as such.

**Untrusted documents.** Text is sent as delimited data with no tools available to the model. Instruction-like text is detected by pattern and triggers R8. Detection misses most unfamiliar wording, as [EVALUATION.md](EVALUATION.md) shows. The main protection is that code, not the model, applies the policy.

## Provider interface

```python
class LLMProvider(Protocol):
    name: str
    model: str
    last: Call | None  # who gave the latest answer, seconds and tokens

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T: ...
```

Output from every provider is validated with the same Pydantic schema and the same checks. An invalid answer is asked for once more. If the page does not bear out an answer, the page is read once more and the same checks apply.

**Fallback.** `LLM_PROVIDER` is asked first. `LLM_FALLBACK` takes over when the first one is out of quota, answers HTTP 429 or 5xx, times out or refuses the key.

- With a fallback, each provider gets 30 seconds and one retry with a growing wait, and a limit is waited for only if it ends within 5 seconds. Without one there are more retries and longer waits.
- A provider that failed rests for as long as it asks, or for a minute, so the next call does not wait for it again. Then it is asked first again. This is kept in memory.
- If both are resting and one is back within 70 seconds, the run waits for it once. Otherwise it fails with the cause for each provider.
- A bad answer never causes a switch. Trying models until one passes the checks would weaken them.
- Finished answers are kept whichever model gave them, so a switch or a retry repeats nothing.

Each call is saved with the run: stage, provider, model, seconds, tokens and the reason for a switch. The API returns them as `model_calls`, the history names the models, and the page says when a backup is standing in. The time is that of the provider that answered, without the failed attempt before it.

## Retry-safe background processing

Work runs inside the API process, with its state in the database. A run can stop at any moment, because Render's free service restarts and sleeps.

- `processing_runs` records status, current step, attempt and lease expiry.
- `POST /process` returns the active run if one exists. A partial unique index allows one queued or running run per application, so a double click cannot start two.
- A worker claims a run with one atomic update. A heartbeat extends its 90-second lease every 30 seconds.
- Each model answer is saved as it arrives. Facts, assessment and status are saved together in one transaction at the end, so a repeat cannot create duplicates.
- On a normal shutdown the API returns its current run to the queue. After a crash, the lease has to expire first.
- An unfinished run is claimed again after an API restart, which keeps looking until none are left, or when its status is requested. It continues after the last saved model answer.
- A worker that has lost its lease cannot save, because each write checks the attempt number.
- After three attempts the run is marked failed, with a reason. Starting it again makes a new run.
- If the model provider is unavailable, the run fails with a clear reason instead of producing a Refer that looks like a finding.
- Saved answers are kept per application until a run succeeds, so a retry does not spend quota again.
- Each API process works on one file at a time, because the free model tier allows about one a minute.
- Officer corrections are stored apart from extracted values and survive a new run. If the extracted value has changed, or a new run finds a difference the officer had not seen, the correction needs confirming again.
- An officer's correction settles the differences about that one figure, so R2 or R3 may then reject. R8 lists them as settled and keeps every other difference open. Correcting a figure never settles a difference about a name, employer, account number, running balance or instruction-like text. The new assessment uses the template note, with no model call.

The open page polls for status, which also triggers recovery. If nobody has the page open and the service is asleep, recovery waits for the next request.

## Anonymous workspaces

There are no accounts in this phase. **Try Demo** on the landing page opens the dashboard directly.

1. On load, the app calls `POST /api/session`. If there is no valid cookie, the API creates a workspace and sets one.
2. The cookie holds a random 256-bit token and is `HttpOnly`, `Secure` and `SameSite=Lax`. Only its hash is stored.
3. One FastAPI dependency, `current_workspace`, turns the cookie into a workspace. Every data route needs it.
4. Every query filters by `workspace_id`. Another workspace's record returns 404, the same as one that does not exist.
5. Requests that change data also check the `Origin` header. `ALLOWED_ORIGINS` lists the web app's address.
6. When `PROXY_SECRET` is set, the API answers only requests that carry it, apart from its health checks. Vercel adds it.

Vercel proxies `/api`, so the cookie is first-party. Child tables carry `workspace_id` too, with composite foreign keys, so the database refuses a link across workspaces.

**Limits of this approach, stated in the app and README**

- Whoever holds the cookie holds the workspace. Clearing cookies loses access, and there is no recovery.
- The history can say what was decided and when, but not who decided. It shows "Anonymous officer".
- Workspaces are deleted after 30 days without use. The period is configurable.
- The app cannot tell whether a document is synthetic. It relies on the notice and the confirmation at upload.

**Adding accounts later.** Add a `users` table and a nullable `user_id` on `workspaces`, and change how `current_workspace` finds the workspace. Routes and services keep receiving a workspace. Roles would be another dependency. None of this is built now.

## Public access protection

- PDF only, checked by content as well as name. Up to 5 MB and 20 pages each, and 8 files per application. Page content may unpack to at most 2 MB, so a small file cannot use up the server's memory.
- Up to 25 applications per workspace.
- Processing limits per workspace, per IP address and per day overall. Counts are kept in Postgres so restarts do not reset them. The overall limit is 60 files, more than Groq alone could serve, so that it does not stop the fallback. Trying again after both providers failed does not count towards it, but does count for the workspace and address.
- Encrypted, damaged or image-only PDFs get a clear message.
- Logs contain IDs, steps and timings. They never contain document text, names or model prompts.
- Free model tiers may use submitted text to improve their services, which is another reason for synthetic data only.

## Database

**Connection.** `app/db.py` reads `DATABASE_URL`. Connections to any host other than a local one use SSL. Neon suspends when idle, so the pool tests each connection before use and renews it after five minutes. Server-side prepared statements are off, because Neon's pooled address does not support them reliably. Errors shown or returned never include the address or credentials. Alembic uses `DIRECT_DATABASE_URL` when it is set, because migrations need a connection that is not pooled.

**Tables**

All tables have a UUID key and a creation time. Money is `NUMERIC(14,2)`.

| Table | Main columns |
| --- | --- |
| `workspaces` | token_hash (unique), last_seen_at |
| `applications` | workspace_id, applicant details, declared_emis (null means not answered), requested_amount, tenure_months, application_date, status, officer_note |
| `documents` | workspace_id, application_id, type, filename, sha256, content, page_count |
| `processing_runs` | workspace_id, application_id, status, step, attempt, lease_expires_at, result, error_code, error_message |
| `model_answers` | workspace_id, application_id, key, answer. Emptied when a run succeeds |
| `facts` | workspace_id, application_id, run_id, key, value (nullable), status, reason, evidence (document, page, quote, position) |
| `fact_corrections` | workspace_id, application_id, key, original_value, corrected_value, reason |
| `assessments` | workspace_id, application_id, run_id, policy_version, inputs, calculations, rule_results, recommendation, draft_note, note_source |
| `decisions` | workspace_id, assessment_id, outcome, final_note, override_reason |
| `audit_events` | workspace_id, application_id, actor, action, details |
| `usage_counters` | scope, day, count |

Assessments, decisions and audit events are only ever added. A change creates a new assessment. A decision names its assessment, and the API refuses it with 409 if a newer one exists, if the details or documents have changed, or if the lending policy has a new version. Deleting a workspace removes everything in it.

## API

All routes are under `/api`. Errors use one shape: `{"error": {"code", "message"}}`.

| Route | Purpose |
| --- | --- |
| `POST /session` | Create or resume the anonymous workspace |
| `GET /applications` | Queue with status filter, and for each current assessment its FOIR and the rules that did not pass |
| `GET /activity` | Recent events across the workspace |
| `GET /samples` | The eleven development applicants. Needs no session |
| `POST /applications` | Create an application |
| `POST /applications/from-sample/{id}` | Create one from a development sample, with its PDFs. Processing is a separate step. Hold-out cases are never offered |
| `GET /applications/{id}` | Application, run status, facts, latest assessment and decision |
| `PATCH /applications/{id}` | Change the applicant's details. Needs processing again |
| `DELETE /applications/{id}` | Delete an application and its documents |
| `POST /applications/{id}/documents` | Upload. Requires the synthetic-data confirmation |
| `DELETE /documents/{id}` | Remove a document before a decision |
| `GET /documents/{id}/file` | View a PDF |
| `GET /documents/{id}/pages/{n}` | One page as an image, at two pixels per PDF point, so evidence boxes can be drawn on it |
| `POST /applications/{id}/process` | Start or resume processing |
| `PUT /applications/{id}/facts/{key}` | Confirm or correct a fact, and assess again |
| `PUT /applications/{id}/note` | Save the officer's note |
| `POST /applications/{id}/decision` | Record the final decision |
| `GET /applications/{id}/audit` | History |
| `GET /policy` | Policy and its synthetic label |
| `GET /health` | API and database status |

## Frontend

| Page | Contents |
| --- | --- |
| `/` | Public landing page. It makes no API request, so a visitor gets a workspace only on opening the app |
| `/dashboard` | Dashboard: counts by stage, recent applications and activity, underwriting figures, sample applicants |
| `/applications` | The whole queue, with search, status filter, sorting and deletion. The view is kept in the address |
| `/applications/new` | Applicant details, then documents |
| `/applications/:id` | Workspace with six sections: documents, extracted facts beside their source page, financial assessment, policy checks, decision note and audit history. The decision note section also holds the editor and the final decision |
| `/policy` | The nine rules, their limits from the API, precedence and formulas |

Each application is in one stage: approved, referred or rejected once the officer has decided, processing while a run is active, and otherwise pending. Pending therefore includes files that failed or are ready to decide.

| Width | Layout |
| --- | --- |
| Under 768px | Navigation drawer. Queue as a list. The source page opens over the facts |
| 768 to 1279px | Icon sidebar. One main column, and the source page opens over it |
| 1280px and over | Collapsible sidebar. Source page beside the facts |

**Recommendation and decision.** The system "suggests" and the officer "decides", in those words throughout. No choice is preselected. A decision that differs needs a reason, every decision needs a confirmation, and unsaved note changes must be saved or discarded first. A note written for an earlier result is offered to the officer but never used by itself.

**Motion.** Short fades and transforms that answer an action. All of it is off when the system asks for reduced motion.

**Where a figure came from.** Each section says whether its content was read by AI, calculated by code or set by the officer. Quoted lines are what the AI read. Figures are always worked out by code from those lines.

A slim banner on every page says: "Demonstration only. Upload synthetic documents, never real ones."

**Design.** From ClauseGuardAI's `frontend/src/styles.css`:

| Use | Value |
| --- | --- |
| Page, cards | `#f1ece8`, `#fffdfb` |
| Text, secondary text | `#281f25`, `#655a60` |
| Primary, hover, sidebar | `#6d3a5d`, `#542947`, `#35202f` |
| Reject | `#a02b28` on `#f9e8e4` |
| Refer | `#7d5000` on `#f8edd5` |
| Approve | `#2b6348` |
| Interface type | Instrument Sans, with tabular figures for amounts |
| Quoted document text | Source Serif 4 |

Outcomes always have a word as well as a colour. The layout uses lines and spacing rather than gradients, glow or stacked cards.

## Repository

```text
backend/app/underwriting/   calculations, facts, policy, patterns, models (no web, database or LLM code)
backend/app/                main, api, schemas, workspace, errors; processing, review; tables, db; documents (PDF), llm, extraction, notes, pipeline
backend/policy/demo-1.0.json
backend/migrations/         Alembic
backend/evaluate.py         development and hold-out cases through the real model
backend/tests/
frontend/src/  pages, components, components/ui, lib
data/          generate_pdfs.py, development, holdout, results
docs/
render.yaml, frontend/vercel.json   deployment
```

Policy limits live only in `demo-1.0.json`. The API, policy page and tests read them from there.

## Deployment

- **Hosted:** Vercel, Render and Neon, described in [DEPLOYMENT.md](DEPLOYMENT.md). Alembic migrations run before the API starts.
- **Local:** see the README. Planned: `docker compose up` for the frontend, API and Postgres.
- Render's free service sleeps, so the app shows a "starting up" state on the first request.
