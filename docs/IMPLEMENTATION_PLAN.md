# LoanDesk implementation plan

The assignment's seven-day sequence is kept: data, core, honest testing, extras, packaging. Calendar dates will be added once the deadline is confirmed.

Each phase ends with a check and a suggested commit message. The project owner runs all Git commands.

## Day 1: Understand and prepare

- [x] Requirements, architecture and plan
- [x] Synthetic policy with formulas, rounding and missing-data handling
- [x] 11 development cases, 7 hold-out cases and their expected outcomes
- [ ] Owner reviews the documents and data
- [ ] PDF generator with layouts A and B, after approval

**Done when:** the owner approves, and the generated PDFs match the JSON.

```text
docs: define requirements, architecture and implementation plan
docs: add synthetic lending policy
data: add synthetic applicants with predetermined outcomes
feat: generate synthetic applicant PDFs
```

## Day 2: Calculations and policy

- Backend scaffold, settings and `.env.example`
- EMI, FOIR, eligibility, average balance, age and employment
- Nine rules, precedence and `NOT_EVALUATED`
- PDF parsing with page positions

**Done when:** true facts give all 11 development outcomes, and every limit is tested at, below and above. No model is involved.

```text
feat: add deterministic loan calculations
feat: add policy engine with rule-level results
feat: extract text and positions from PDFs
```

## Day 3: AI extraction and note

- Provider interface with Groq
- Extraction, quote checks, completeness and running-balance checks
- Draft note, number check and template fallback
- Command-line run from PDF to note

**Done when:** all development cases run from the command line, and failures leave facts empty.

```text
feat: add provider-independent LLM client with Groq
feat: extract facts with verified evidence
feat: draft decision notes from assessed results
```

## Day 4: End to end

- Database, migrations and anonymous workspaces
- API, upload checks, usage limits
- Retry-safe processing
- App shell, dashboard, new application and a plain workspace, responsive from the start
- `docker compose up`

**Done when:** a file goes from upload to recorded decision in the browser, one workspace cannot reach another, and a run survives a killed API process.

```text
feat: add persistence and isolated anonymous workspaces
feat: add recoverable background processing
feat: add application API and upload validation
feat: add dashboard and application workspace
build: run the full stack with Docker Compose
```

## Day 5: Test honestly

- Evaluation command, development results, study of failures, fixes
- Freeze prompts and code, then run the hold-out set once
- `docs/EVALUATION.md`

**Done when:** both scores are recorded with real examples of failures.

```text
test: add evaluation over synthetic applicants
fix: correct extraction errors found in evaluation
docs: publish development and hold-out results
```

## Day 6: Finish and deploy

- Evidence highlighting, corrections, history and policy page
- Accessibility check, and layout check at 375, 768, 1024 and 1440px
- Gemini provider
- Deploy to Neon, Render and Vercel
- If time remains: compare a small open model with a larger one

**Done when:** the full flow works on the live link, on a phone and on a desktop.

```text
feat: show source evidence and fact corrections
fix: improve responsive layout and accessibility
feat: add Gemini provider
chore: add production deployment configuration
```

## Day 7: Package

- README, AI-use note, cost and response time
- Run from a fresh clone
- Demo video, then submit

**Done when:** someone else can run it by following the README.

```text
docs: add README, results summary and AI-use note
```

If time runs short, drop in this order: model comparison, Gemini, policy page. Do not drop the evaluation, isolation or recovery.

## Testing

| Area | Checks |
| --- | --- |
| Calculations | Known EMIs, exact limits, month ends, leap days, rounding |
| Policy | Each rule at, below and above its limit. Precedence. Disputed facts cannot reject |
| Missing data | Each required fact removed in turn gives Refer and never a zero |
| Evidence | Wrong page, altered amount, invented quote |
| Isolation | Every route with another workspace's ID returns 404 |
| Recovery | Stop after each step, double start, expired lease, late write from an old worker |
| Model failures | Timeout, rate limit, invalid output, note with an unknown number |
| Frontend | Correction, override reason, upload confirmation, error states |

Automated tests use recorded or fake model responses. Real model runs belong to the evaluation.

## Evaluation

| Measure | Definition |
| --- | --- |
| Fact accuracy | Facts equal to `expected.json`, out of all facts, listed by type |
| Safe failure | Of the wrong or absent facts, how many were flagged instead of shown as verified |
| Rule accuracy | Rule results that match, out of nine per case |
| Outcome accuracy | Outcomes that match |
| **Wrong approvals** | Cases approved that should be refer or reject. Target: zero. Reported first |
| Time and cost | Seconds and tokens per file |

Development and hold-out results are reported separately. The rules also run on the true facts, which separates reading errors from rule errors. With 18 cases, results show behaviour on this dataset and do not predict performance on real files.

## Risks

| Risk | Response |
| --- | --- |
| Model mislabels a transaction | Quotes, balance check, declared EMI check, officer review |
| Free-tier limits are reached | Cache, bounded retries, daily cap, clear message, Gemini by configuration |
| Someone uploads real documents | Banner, confirmation, delete button, 30-day deletion. The risk cannot be removed |
| Anonymous access is abused | Limits on size, count and processing |
| Cookie is lost | Stated clearly. Accounts are a later phase |
| Synthetic PDFs are cleaner than real ones | Two layouts, and the limit is stated in the results |
| Service restarts or sleeps | Recoverable runs and a "starting up" state |
| Interface takes too much of the week | The core must work from the command line before interface work starts |

## Later

Google Sign-In and roles, OCR, Hindi and Marathi, note export, analytics, object storage for documents.
