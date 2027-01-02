# LoanDesk architecture

How LoanDesk is built, and why. Everything here is implemented and running at https://loandeskai.vercel.app, unless it is listed under [known limits](#trade-offs-scale-and-known-limits).

**Contents:** [Overview](#overview) · [Components](#components) · [Processing](#processing) · [Provider interface](#provider-interface) · [Background processing](#retry-safe-background-processing) · [Calculations and policy](#calculations-and-policy) · [Review and decision](#review-corrections-and-the-final-decision) · [Workspaces and accounts](#workspaces-and-accounts) · [Security](#security-boundaries) · [Database](#database) · [API](#api) · [Frontend](#frontend) · [Deployment and recovery](#deployment-and-failure-recovery) · [Trade-offs](#trade-offs-scale-and-known-limits)

## Overview

```mermaid
flowchart LR
  B[Browser] -->|HTTPS, one address| V[Vercel<br/>static React app<br/>security headers]
  V -->|/api, adds X-Proxy-Secret| F
  subgraph R[Render, one process]
    F[FastAPI routes] --> Q[In-process queue]
    Q --> W[Worker thread]
  end
  F --> N[(Neon Postgres)]
  W --> N
  W --> G[Groq]
  W -.->|fallback| M[Gemini]
  F -->|public keys, to check a sign-in| S[Google]
  B -.->|sign-in page only| S
```

One frontend, one API and one database. There is no queue service, vector store or agent framework, because the flow is a fixed sequence over a few short documents.

| Choice | Reason |
| --- | --- |
| React, TypeScript, Vite, Tailwind | A typed interface with few packages. The shared components are in `components/ui` and dialogs use the browser's own `<dialog>`, so no component library was needed |
| FastAPI and Pydantic | Typed validation of requests and model output |
| Postgres, SQLAlchemy, Alembic | Decisions and history need transactions |
| PDFs stored in Postgres | Render's free disk is temporary. Suits a demo, not real volume |
| PyMuPDF | Gives text and positions for highlighting evidence. Its AGPL licence needs review before commercial use |
| Groq, with Gemini as fallback | Free tiers, behind one interface |

## Components

```mermaid
flowchart TB
  subgraph FE[Frontend, React]
    P[pages<br/>Landing, SignIn, Dashboard, Applications,<br/>NewApplication, ApplicationFile, LendingPolicy] --> C[components<br/>Shell, workspace sections, landing, ui]
    P --> L[lib<br/>API client, account, formatting]
    C --> L
  end
  L -->|JSON over /api| API
  subgraph BE[Backend, Python]
    API[api, schemas, errors<br/>routes and validation] --> WS[workspace, auth<br/>who is asking]
    API --> RV[review<br/>corrections, assessments, history]
    API --> PR[processing<br/>runs, leases, saved answers]
    PR --> PL[pipeline<br/>the fixed sequence]
    PL --> DO[documents<br/>PDF parsing and limits]
    PL --> EX[extraction<br/>prompts and quote checks]
    PL --> NO[notes<br/>draft and checks]
    EX --> LM[llm<br/>Groq, Gemini, fallback]
    NO --> LM
    PL --> UW
    RV --> UW[underwriting<br/>calculations, facts, policy, patterns]
  end
  RV --> DB[(tables, db)]
  PR --> DB
  WS --> DB
```

`underwriting` is pure Python. It knows nothing about the web, the database or a language model, so the money logic can be tested alone, and the same code runs for a new file, a correction and the evaluation.

## Processing

```mermaid
sequenceDiagram
  actor O as Officer
  participant A as API
  participant D as Postgres
  participant W as Worker
  participant L as Model provider
  O->>A: Upload PDFs
  A->>A: Check type, size, pages, unpacked size
  A->>D: Save files and history
  O->>A: Process
  A->>D: Create run (one active run per application)
  A-->>O: 202 Accepted
  W->>D: Claim run, 90-second lease
  loop Each page, slips first
    W->>D: Is there a saved answer?
    opt Not saved
      W->>L: Page text, prompt and schema
      L-->>W: Fields or rows, with quotes
      W->>D: Save answer, provider, seconds and tokens
    end
    W->>W: Find each quote on the page and parse its value
  end
  W->>W: Derive facts, calculate, apply nine rules
  W->>L: Rule findings only
  L-->>W: Draft note
  W->>W: Check the note, or use the template
  W->>D: Save facts, assessment and status in one transaction
  loop Every few seconds while the page is open
    O->>A: Status
    A-->>O: Progress, then results
  end
```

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

`GroqProvider` and `GeminiProvider` only translate requests and replies. Retries, limits and validation are shared in `HttpProvider`, and `FallbackProvider` wraps two of them while looking like one.

Output from every provider is validated with the same Pydantic schema and the same checks. An invalid answer is asked for once more. If the page does not bear out an answer, the page is read once more and the same checks apply.

```mermaid
sequenceDiagram
  participant W as Worker
  participant F as FallbackProvider
  participant G as Groq
  participant M as Gemini
  participant D as Postgres
  W->>F: complete(prompt, page, schema)
  F->>G: Request
  G-->>F: 429, retry after 420 seconds
  Note over F: Longer than 5 seconds, so do not wait.<br/>Groq rests for 420 seconds
  F->>D: Show "backup model" on the page
  F->>M: Same prompt, page and schema
  M-->>F: JSON answer
  F->>F: Validate against the schema
  F-->>W: Answer, with fallback reason "usage limit reached"
  W->>D: Save the answer and who gave it
  W->>F: Next page
  Note over F: Groq is still resting, so skip it
  F->>M: Request
```

**Fallback.** `LLM_PROVIDER` is asked first. `LLM_FALLBACK` takes over when the first one is out of quota, answers HTTP 429 or 5xx, times out or refuses the key.

- With a fallback, each provider gets 30 seconds and one retry with a growing wait, and a limit is waited for only if it ends within 5 seconds. Without one there are more retries and longer waits.
- A provider that failed rests for as long as it asks, or for a minute, so the next call does not wait for it again. Then it is asked first again. This is kept in memory.
- If both are resting and one is back within 70 seconds, the run waits for it once. Otherwise it fails with the cause for each provider.
- A bad answer never causes a switch. Trying models until one passes the checks would weaken them.
- Finished answers are kept whichever model gave them, so a switch or a retry repeats nothing.

Each call is saved with the run: stage, provider, model, seconds, tokens and the reason for a switch. The API returns them as `model_calls`, the history names the models, and the page says when a backup is standing in. The time is that of the provider that answered, without the failed attempt before it.

## Retry-safe background processing

Work runs inside the API process, with its state in the database. A run can stop at any moment, because Render's free service restarts and sleeps.

```mermaid
stateDiagram-v2
  [*] --> queued: Process
  queued --> running: A worker claims it
  running --> running: Heartbeat every 30 seconds
  running --> queued: Normal shutdown
  running --> running: Lease ended, next attempt (up to 3)
  running --> succeeded: Results saved together
  running --> failed: No provider, or 3 attempts used
  succeeded --> [*]
  failed --> [*]: Trying again makes a new run
```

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

## Calculations and policy

```mermaid
flowchart LR
  S[Confirmed slips] --> I[Income<br/>lower of slip average<br/>and bank credit average]
  T[Confirmed statement rows] --> I
  T --> E[Existing EMIs<br/>last month, plus declared<br/>EMIs not seen]
  A[Application form] --> E
  T --> B[Average daily balance<br/>and bounces]
  A --> P[Proposed EMI<br/>14% reducing balance]
  I --> F[FOIR]
  E --> F
  P --> F
  F --> L[Affordable and eligible amount]
  F --> R{Nine rules}
  I --> R
  B --> R
  P --> R
  L --> R
  R -->|any reject| X[Reject]
  R -->|else any refer or not evaluated| Y[Refer]
  R -->|nine passes| Z[Approve]
```

- Money is `Decimal` from the page to the database, and text in JSON. Floats are never used.
- A limit is tested on the exact figure by multiplying, not on a rounded percentage. A03 has a FOIR of 50.0017%, shown as 50.00%, and it fails.
- The affordable amount is found by trying each ₹1,000 step down from the maximum, at most 1,000 steps, with the same rounded EMI the applicant would pay. An inverse formula would need a correction for that rounding.
- A fact that could not be confirmed is `null`. A rule that needs it returns `NOT_EVALUATED`, which can never lead to Approve.
- A rejection cannot rest on a disputed figure.

Rules and formulas are in [LENDING_POLICY.md](LENDING_POLICY.md). Limits are in `backend/policy/demo-1.0.json` and wording and precedence in `policy.py`.

## Review, corrections and the final decision

```mermaid
sequenceDiagram
  actor O as Officer
  participant A as API
  participant D as Postgres
  O->>A: Confirm or correct a fact, with a reason
  A->>D: Keep the original, add a correction
  A->>A: Run the nine rules again, no model call
  A->>D: Add a new assessment and a history event
  A-->>O: New suggestion
  O->>A: Save an edited note for this assessment
  O->>A: Decide on this assessment
  alt A newer assessment, changed details or a new policy version
    A-->>O: 409, review the latest one first
  else Differs from the suggestion without a reason
    A-->>O: 422, give a reason
  else
    A->>D: Save the decision, final note and history event
    A-->>O: Final. The file can only be viewed or deleted
  end
```

Extracted values, corrections, assessments and decisions are separate rows, so it is always possible to see what the AI read, what the officer changed and what the policy said at each point. The history is append-only through the API. It is not protected against someone with direct database access.

## Workspaces and accounts

Every application belongs to one workspace. A workspace belongs either to a guest or to an account, and the database enforces that it is exactly one of the two. **Try Demo** opens the dashboard as a guest, with no sign-in.

1. On load, the app calls `POST /api/session`. It resumes the signed-in session, or the guest workspace, or creates a new guest workspace.
2. Both cookies hold a random 256-bit token and are `HttpOnly`, `Secure` and `SameSite=Lax`. Only the hash of a token is stored.
3. One FastAPI dependency, `current_workspace`, turns the cookie into a workspace. Every data route needs it.
4. Every query filters by `workspace_id`. Another workspace's record returns 404, the same as one that does not exist.
5. Requests that change data also check the `Origin` header. `ALLOWED_ORIGINS` lists the web app's address.
6. When `PROXY_SECRET` is set, the API answers only requests that carry it, apart from its health checks. Vercel adds it.

Vercel proxies `/api`, so the cookies are first-party. Child tables carry `workspace_id` too, with composite foreign keys, so the database refuses a link across workspaces.

**Signing in**

```mermaid
sequenceDiagram
  actor B as Browser
  participant A as API
  participant G as Google
  participant D as Postgres
  B->>A: Ask for a nonce
  A-->>B: HttpOnly cookie with a secret, and its hash
  B->>G: Google button, with the hash
  G-->>B: Signed ID token containing the hash
  B->>A: Token, and whether to bring guest work
  A->>A: Check signature, audience, issuer, expiry and nonce
  A->>D: Find or create the user by Google's permanent ID
  opt Bring guest work
    A->>D: Move applications, all or nothing
  end
  A->>D: Save the hash of a new session, 14 days
  A-->>B: Session cookie. Guest cookie removed
```

1. The sign-in page asks for a nonce. The API puts a secret in an `HttpOnly` cookie and returns only its hash.
2. Google's button returns an ID token that Google has signed, with that hash inside.
3. `app/auth.py` checks the token with Google's `google-auth` library: signature, audience, issuer and expiry. Then it compares the nonce with the cookie, so a stolen token, or one planted to sign somebody in to another person's account, is useless in any other browser.
4. The account is found by Google's permanent ID (`sub`), never by email address, because an address can change hands.
5. The browser gets a new LoanDesk session for 14 days. Google's token is not stored or used again. Signing out deletes the session, so a copied cookie stops working too.

No other page loads anything from Google. Without `GOOGLE_CLIENT_ID`, sign-in is off and guests are not affected.

**Bringing guest work along.** The sign-in page offers it when the browser has guest applications, and the officer can untick it. It needs the guest cookie and a valid sign-in in the same request. A new account takes over the whole workspace. An account that already has one gets the applications added: the foreign keys use `ON UPDATE CASCADE`, so changing `workspace_id` on an application moves its documents, facts, decisions and history in the same transaction. The guest cookie then stops working. A file being processed carries on. If everything together would pass the limit of 25, nothing changes and the officer is told. The history notes the move.

**When a sign-in ends** the API answers `signed_out`, never with a guest workspace, so an officer does not carry on in the wrong place unawares. Signing in or out reloads other open tabs.

**Limits, stated in the app where they matter**

- Whoever holds the guest cookie holds the guest workspace. Clearing cookies loses it. It is deleted after 30 days without use. Account workspaces are kept.
- One account is one officer. There are no teams, roles or shared workspaces, and the history says "Officer", not a name.
- There is no button yet to delete an account or to sign out everywhere.
- The app cannot tell whether a document is synthetic. It relies on the notice and the confirmation at upload.

## Security boundaries

```mermaid
flowchart LR
  subgraph U[Not trusted]
    B[Browser input]
    P[PDF content]
    L[Model answers]
  end
  B -->|Origin check, schema, workspace filter, limits| C[Application code]
  P -->|type, size, pages, unpacked size, image size| C
  L -->|schema, quote on the page, value in the quote, row checks| C
  C --> D[(Postgres<br/>composite keys per workspace)]
```

The model is treated as an untrusted source, like the document it read. It holds no keys, tools or database access.


- PDF only, checked by content as well as name. Up to 5 MB and 20 pages each, and 8 files per application. Page content may unpack to at most 2 MB, so a small file cannot use up the server's memory.
- Up to 25 applications per workspace.
- **Uploads.** Before MuPDF opens a file, code adds up what it would unpack to and the size every image claims. A 2 KB PDF can otherwise take over a gigabyte of memory. Images over 16 million pixels, and the JPEG 2000 and JBIG2 formats, are refused. The same check runs before a page is drawn.
- **Storage.** One address may upload 30 MB a day, and uploads stop at 300 MB in all, because the free database holds 500 MB.
- **Browser rules.** `vercel.json` sends a Content Security Policy with every page. It allows scripts only from LoanDesk and Google's sign-in, and no other site may show LoanDesk in a frame.
- Processing limits per workspace, per IP address and per day overall. Sign-in attempts are limited per address too, and failed ones count. Counts are kept in Postgres so restarts do not reset them. The overall limit is 60 files, more than Groq alone could serve, so that it does not stop the fallback. Trying again after both providers failed does not count towards it, but does count for the workspace and address.
- Encrypted, damaged or image-only PDFs get a clear message.
- Logs contain IDs, steps and timings. They never contain document text, names or model prompts.
- Free model tiers may use submitted text to improve their services, which is another reason for synthetic data only.

## Database

**Connection.** `app/db.py` reads `DATABASE_URL`. Connections to any host other than a local one use SSL. Neon suspends when idle, so the pool tests each connection before use and renews it after five minutes. Server-side prepared statements are off, because Neon's pooled address does not support them reliably. Errors shown or returned never include the address or credentials. Alembic uses `DIRECT_DATABASE_URL` when it is set, because migrations need a connection that is not pooled.

**Entities**

```mermaid
erDiagram
  users ||--o{ user_sessions : "signs in with"
  users |o--o| workspaces : owns
  workspaces ||--o{ applications : holds
  applications ||--o{ documents : has
  applications ||--o{ processing_runs : "is read by"
  applications ||--o{ model_answers : "keeps until a run succeeds"
  applications ||--o{ fact_corrections : "is corrected by"
  applications ||--o{ audit_events : logs
  applications ||--o| decisions : "ends with"
  processing_runs ||--o{ facts : finds
  processing_runs ||--o{ assessments : leads_to
  assessments ||--o| decisions : "is decided on"
  users {
    uuid id PK
    text google_sub UK
    text email
  }
  user_sessions {
    uuid user_id FK
    text token_hash UK
    timestamptz expires_at
  }
  workspaces {
    uuid id PK
    uuid user_id FK "or token_hash, never both"
    text token_hash UK
  }
  applications {
    uuid id PK
    uuid workspace_id FK
    numeric requested_amount
    int tenure_months
    jsonb declared_emis "null means not answered"
    text status
  }
  documents {
    uuid application_id FK
    text type
    text sha256 "unique in an application"
    bytea content
  }
  processing_runs {
    uuid application_id FK
    text status "one active per application"
    int attempt
    timestamptz lease_expires_at
    jsonb result
  }
  model_answers {
    uuid application_id FK
    text key UK "hash of prompt and page"
    jsonb answer
  }
  facts {
    uuid run_id FK
    text key
    numeric value "set only when verified"
    text status
    jsonb evidence "page, quote, box"
  }
  fact_corrections {
    uuid application_id FK
    text key
    numeric original_value
    numeric corrected_value
    text reason
  }
  assessments {
    uuid run_id FK
    text policy_version
    jsonb rule_results
    text recommendation
    text draft_note
  }
  decisions {
    uuid assessment_id FK
    text outcome
    text final_note
    text override_reason
  }
  audit_events {
    uuid application_id FK
    text actor
    text action
    jsonb details
  }
```

`usage_counters` (scope, day, count) stands alone. Every table below `applications` also carries `workspace_id`.

**Tables**

All tables except `usage_counters` have a UUID key and a creation time. Money is `NUMERIC(14,2)`.

| Table | Main columns |
| --- | --- |
| `users` | google_sub (unique), email, name, last_sign_in_at |
| `user_sessions` | user_id, token_hash (unique), expires_at |
| `workspaces` | user_id or token_hash (each unique, exactly one set), last_seen_at |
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
| `POST /session` | Resume the signed-in session, or create or resume a guest workspace. Says who is signed in |
| `POST /auth/nonce` | Prepare this browser for Google sign-in |
| `POST /auth/google` | Sign in with a Google ID token, and bring guest work along if asked |
| `POST /auth/logout` | Sign out of this browser |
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
| `/applications/:id` | Workspace with an information button beside the file's actions, which opens "AI processing details" (provider, model, time, tokens and fallback reason per stage, from the stored run), and six sections: documents, extracted facts beside their source page, financial assessment, policy checks, decision note and audit history. The decision note section also holds the editor and the final decision |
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
backend/app/                main, api, schemas, workspace, auth, errors; processing, review; tables, db; documents (PDF), llm, extraction, notes, pipeline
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

## Deployment and failure recovery

Vercel serves the web app, Render runs the API and Neon holds the data. The steps are in [DEPLOYMENT.md](DEPLOYMENT.md). Alembic migrations run before the API starts. Locally, two commands start the API and the web app, as the [README](../README.md#run-it-locally) shows.

| What fails | What happens |
| --- | --- |
| Groq is out of quota, slow or down | Gemini takes over for that page. The page and the history say so |
| Both providers are unavailable | The run stops with the cause for each. Finished answers are kept for the next try |
| A model answer is invalid or not on the page | Asked once more. Then the fact stays empty and the file is referred |
| The note fails its checks, or no model can write it | A plain template is used and labelled |
| The API restarts normally | The current run goes back to the queue |
| The API crashes | The next process claims the run when its 90-second lease ends, up to three attempts |
| An old worker wakes up late | Its writes are refused, because the attempt number has moved on |
| The database is asleep or drops a connection | Connections are tested before use. If it cannot be reached, the API answers with a plain error |
| Render is asleep | The app says it is starting up, and waits |
| Two tabs or a double click | One active run per application and one decision, enforced by the database |

## Trade-offs, scale and known limits

| Decision | What it costs | When to change it |
| --- | --- | --- |
| Worker inside the API process | One file at a time, and it competes with requests for memory | With paid model limits: a separate worker service claiming from the same table. The lease already allows several |
| PDFs in Postgres | Fills a 500 MB free database | At real volume: object storage, with only a key in the table |
| One page per model call | More calls and some repeated prompt tokens | Not soon. Short pages make quotes easier to check and a failure cheaper to repeat |
| Strict quote checks | Some right answers are refused, and the file is referred | Measure on real files first. A false referral costs minutes, a false approval costs money |
| Provider rest times in memory | After a restart, one call is wasted to learn them again. Two processes would not share them | When there is more than one process |
| Cookie sessions through one address | The web app and API must sit behind one proxy | If a partner needs the API: separate keys for machines |
| Free tiers | Daily limits, sleep, and providers that may use submitted data | Before any real document: paid plans with a data agreement |

**How far it scales.** The assignment speaks of hundreds of files a week. By model time alone, one worker would take roughly 10 to 15 seconds a file, so the volume is small. The limits today are the free model quotas, the 300 MB of stored files and the daily caps, not the design. This is an estimate from single runs. No load test has been done.

**Known limits**

- Scanned pages are refused. There is no OCR, and only English was tried.
- An undeclared EMI whose wording says neither "EMI" nor "loan", labelled "other" by the model, would go unnoticed.
- Detecting instructions in documents is weak. The protection is that the model cannot calculate or decide.
- PDFs are read in the API process. A file that draws one form many times can still take more time and memory than its size suggests. A separate process with a memory limit would close this.
- No roles, second approver, account deletion or sign-out everywhere.
- Render's `/docs` and `/openapi.json` are public. They describe the routes and hold no data.
- Opening pages and reading data have no limit per visitor.
- gpt-oss-120b, the first-choice model, read the hold-out layout worse than both other models: 20 of 63 rules against 58. A refused answer does not cause a switch to the fallback, so such a file is referred. See [EVALUATION.md](EVALUATION.md#the-larger-model-did-worse).
