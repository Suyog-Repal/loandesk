<img src="docs/images/logo.svg" alt="" width="52">

# LoanDesk

A loan underwriting copilot for credit officers at NBFCs. It reads an applicant's salary slips and bank statement, shows where every figure came from, checks a lending policy in code and drafts the decision note. The officer decides.

**Live application: https://loandeskai.vercel.app** (choose **Try Demo**, no account needed)

The API sleeps when nobody uses it, so the first request can take about a minute. Every applicant and the lending policy are synthetic. Do not upload real documents or use this for real credit decisions.

![The extracted facts beside the bank statement, with the undeclared EMI marked on the page](docs/images/evidence.png)

Built for Problem 1, Loan Desk Copilot, of the cs.ai Forward Deployed Engineer take-home assignment.

**Contents:** [Problem](#the-problem) · [Solution](#the-solution) · [Features](#features) · [How it works](#how-it-works) · [Policy](#lending-policy) · [Trust and security](#trust-and-security) · [Results](#evaluation-results) · [Limitations](#what-does-not-work-yet) · [Run it](#run-it-locally) · [Assignment coverage](#assignment-coverage)

## The problem

A mid-sized NBFC handles hundreds of personal-loan applications a week. For each one, a credit officer:

1. reads three salary slips and a bank statement,
2. works out income, existing EMIs, average balance and bounced payments,
3. calculates the new EMI and FOIR, the share of income that goes to EMIs,
4. checks the lending policy,
5. writes a decision note.

The assignment puts this at about 40 minutes a file, and tired officers make mistakes. The costly mistake is approving a loan on a wrong figure, such as an EMI nobody noticed.

## The solution

LoanDesk does the reading, arithmetic and first draft. It leaves the officer the part that needs judgement: looking at what does not add up, and deciding.

| For | What changes |
| --- | --- |
| The officer | Starts from a filled-in file with the open questions marked, instead of from four PDFs |
| The credit manager | Every recommendation names the rule behind it, and every override has a written reason |
| Audit and risk | The original figure, the correction, the reason, the policy version and the decision are all kept |
| The business | Model cost is under one US cent a file at list prices ([working](docs/EVALUATION.md#cost-and-response-time)) |

The time saved has not been measured. That needs real officers working on real files.

The design follows from one question: **what happens when the AI is wrong?** An uncertain figure stays empty and the file is referred to a person. It never becomes zero, and it never becomes an approval.

## Features

| Area | What works today |
| --- | --- |
| Applications | Dashboard, search, filters and sorting. New application form. Eleven synthetic sample applicants |
| Documents | PDF upload with clear refusals for damaged, scanned, encrypted or oversized files. Page viewer |
| Extraction | Income, existing EMIs, average balance, bounced payments and employment, each with its source lines |
| Evidence | Click a quoted line to see it marked on the page it came from |
| Assessment | EMI, FOIR, affordable and eligible amount, and nine policy rules with limit, actual value and explanation |
| Review | Confirm or correct a figure with a reason. The policy runs again at once |
| Decision | Editable note, final approve, refer or reject, and a required reason when it differs from the suggestion |
| History | Every step, correction and decision, newest first |
| AI transparency | Which provider and model did each stage, how long it took, how many tokens it used and why a backup was used |
| Accounts | Guest use, Google sign-in, and moving guest work into an account |

<table>
<tr>
<td width="50%"><img src="docs/images/dashboard.png" alt="Dashboard with counts by stage, recent applications and activity"><br>Dashboard</td>
<td width="50%"><img src="docs/images/policy.png" alt="Nine policy rules with the requirement, the actual value and the result"><br>Policy checks</td>
</tr>
<tr>
<td><img src="docs/images/note.png" alt="Editable decision note beside the officer's choice of approve, refer or reject"><br>Decision note and final decision</td>
<td><img src="docs/images/history.png" alt="Audit history showing a confirmed EMI that changed the suggestion from refer to approve"><br>Audit history</td>
</tr>
<tr>
<td><img src="docs/images/ai-details.png" alt="AI processing details listing provider, model, time, tokens and fallback reason for each stage"><br>AI processing details</td>
<td><img src="docs/images/landing.png" alt="Public landing page"><br>Landing page</td>
</tr>
</table>

Screenshots are from 1 January 2027, with synthetic applicants and real model calls. AI processing details is from a local run, the others from the live site.

## How it works

```mermaid
flowchart LR
  B[Officer's browser] --> V[Vercel<br/>React app and /api proxy]
  V -->|adds a shared secret| F[Render<br/>FastAPI and background worker]
  F --> N[(Neon Postgres<br/>files, facts, decisions, history)]
  F -->|one page of text at a time| G[Groq<br/>gpt-oss-120b]
  F -.->|when Groq is unavailable| M[Gemini<br/>3.5 Flash-Lite]
  B -.->|sign-in only| S[Google]
```

### Document pipeline

```mermaid
flowchart TD
  P[PDFs] --> A[Parse<br/>words and positions]
  A --> X[Extract<br/>fields and rows, with quotes]
  X --> C{Is the quote on the page,<br/>and does it hold the value?}
  C -->|yes| D[Derive facts<br/>income, EMIs, balance, bounces]
  C -->|no, after one more try| E[Leave the fact empty<br/>and refer the file]
  D --> K[Calculate<br/>EMI, FOIR, eligibility]
  E --> R
  K --> R[Apply nine rules]
  R --> W[Draft the note]
  W --> Q{Do its figures match<br/>the rules it cites?}
  Q -->|yes| O[Officer reviews]
  Q -->|no| T[Use a plain template] --> O
  classDef ai fill:#6d3a5d,color:#fffdfb,stroke:#35202f
  class X,W ai
```

The two plum steps use a language model. Everything else is plain code.

### What the AI does, and what it never does

| The model | Code |
| --- | --- |
| Copies fields and transactions from one page, with exact quotes | Confirms each quote is on the page and holds the value |
| Labels a transaction as salary, EMI, bounce or other | Checks the label against the wording, the running balance and skipped rows |
| Writes two to five sentences explaining the finished result | Checks every figure in them, and writes the outcome and key figures itself |
| **Never** sees the policy limits while reading | Calculates income, EMI, FOIR, average balance and eligibility with exact decimals |
| **Never** calculates or decides | Applies nine rules and sets the recommendation |

### When a provider is unavailable

```mermaid
flowchart TD
  S[A page needs reading] --> G{Is Groq resting?}
  G -->|no| A[Ask Groq<br/>30 seconds, one retry]
  A -->|answer| K[Check and save the answer]
  A -->|limit, outage, timeout or refused key| C[Rest Groq for as long as it asks,<br/>or for a minute]
  G -->|yes| B
  C --> B{Is Gemini resting?}
  B -->|no| M[Ask Gemini]
  M -->|answer| K
  M -->|unavailable| W
  B -->|yes| W{Is one back within 70 seconds?}
  W -->|yes| S2[Wait once, then ask again] --> G
  W -->|no| F[Stop with the cause for each.<br/>Finished answers are kept]
```

- Each answer is saved as it arrives, so a retry or a restarted server continues instead of starting over.
- An answer that fails the checks never causes a switch. Trying models until one passes would weaken the checks.

### The officer stays in charge

```mermaid
flowchart LR
  R[Suggested outcome<br/>with rules and sources] --> O{Officer reviews}
  O -->|a figure is wrong or in doubt| C[Confirm or correct it, with a reason]
  C --> N[New assessment<br/>the old one is kept] --> R
  O -->|edits the note| O
  O -->|agrees| D[Final decision]
  O -->|disagrees| Y[Written reason] --> D
  D --> H[(Audit history)]
```

## Technology and why

| Choice | Why |
| --- | --- |
| FastAPI, Pydantic | The same typed schemas check requests and model answers |
| PostgreSQL on Neon, SQLAlchemy, Alembic | Decisions, corrections and history need transactions and constraints |
| A worker inside the API, with state in Postgres | Survives restarts on a free host without a separate queue service |
| PyMuPDF | Gives the position of every word, which the evidence marks need |
| Groq first, Gemini as fallback | Both have free tiers, and one interface hides the difference |
| No agent framework or vector store | The steps are fixed and the documents are short. A loop that plans its own steps would add risk and no benefit |
| React, TypeScript, Vite, Tailwind | A typed interface with four runtime packages besides fonts |
| `decimal`, not floats | A FOIR of 50.0017% must fail a 50% limit |

More in [Architecture](docs/ARCHITECTURE.md), including what each choice costs.

## Lending policy

Synthetic policy `demo-1.0`: unsecured personal loan, 14% a year on a reducing balance, 12 to 60 months.

| Rule | Passes when | Otherwise |
| --- | --- | --- |
| R1 Age | 21 or over at application, 60 or under at maturity | Reject |
| R2 Income | At least ₹25,000 a month net | Reject |
| R3 FOIR | At most 50% | Refer with an affordable amount, or reject if that is under ₹50,000 |
| R4 Bounces | At most 1 in three months | 2 refer, 3 or more reject |
| R5 Average balance | At least one proposed EMI | Refer |
| R6 Employment | At least 12 months in the job | Refer |
| R7 Amount | ₹50,000 to ₹10,00,000, and at most 12 times income | Refer |
| R8 Consistency | Documents and application agree | Refer |
| R9 Completeness | Nothing missing or unverified | Refer |

Any reject means **Reject**. Otherwise any refer, or any rule that could not be checked, means **Refer**. Only nine passes mean **Approve**. A disputed figure can refer a file but never reject it. Limits live in one file, [`demo-1.0.json`](backend/policy/demo-1.0.json). Formulas and rounding are in [Lending policy](docs/LENDING_POLICY.md).

## Trust and security

- **Evidence.** A figure counts only if its quote is found word for word on the page and the value can be read from that quote by code.
- **Instructions hidden in documents.** Page text is sent as marked data, the model has no tools, and code applies the policy. In tests where a stand-in model obeyed hostile text, no file was approved. A separate detector flags such text for the officer, but it misses most unfamiliar wording, so it is only a hint.
- **Files.** PDFs only, checked by content, 5 MB and 20 pages at most. Unpacked size and image size are measured before a file is opened, because a 2 KB PDF can otherwise take over a gigabyte of memory.
- **Workspaces.** Every record carries its workspace, every query filters by it, and the database refuses links across workspaces. Another workspace's file returns 404.
- **Accounts.** Google's token is verified on the server and tied to the browser that asked for it. Sessions last 14 days and only their hash is stored. A guest's work moves into an account in one transaction.
- **Limits.** Uploads, processing, new workspaces and sign-ins are limited per address, and counts survive restarts.

## Evaluation results

18 synthetic applicants with answers fixed before any model was run: 11 for development and 7 held back, which use a different PDF layout. Each row is one model alone, with no fallback.

| Set | Model | Finished | Wrong approvals | Recommendations | Rules | Facts |
| --- | --- | --- | --- | --- | --- | --- |
| Hold-out | gpt-oss-20b | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Hold-out | gemini-3.5-flash-lite | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Development | gemini-3.5-flash-lite | 11 of 11 | **0** | 11 of 11 | 99 of 99 | 55 of 55 |
| Hold-out | gpt-oss-120b, the first choice on the live site | 7 of 7 | **0** | 5 of 7 | 20 of 63 | 13 of 35 |
| Development | gpt-oss-120b | 11 of 11 | **0** | 10 of 11 | 94 of 99 | 54 of 55 |

How to read this:

- **The model the live site asks first did worst on the hold-out set.** In 5 of 7 files, gpt-oss-120b shortened or misread the printed statement dates. Code refused the dates, which drops the whole statement, so the file is referred with most rules not evaluated.
- **Its 5 of 7 is kinder than it looks.** All seven files were referred, and five of them should be. In three of those five (H03, H05 and H07) the rule that should have caused the referral was never evaluated.
- **No model got a wrong fact shown as verified.** Every miss left a fact empty and sent the file to a person.
- **The development score is not independent.** Prompts and checks were tuned on those cases.
- **The hold-out set is unseen by the models and the tuning, not by the author,** who wrote both sets and knew the expected answers.
- **Eighteen small, clean cases do not predict accuracy on real files.**

On true facts, without a model, the rules and calculations match all 18 expected outcomes, so the errors above come from reading. Full measures, failures and method are in [Evaluation](docs/EVALUATION.md).

**The failure all three models share, H01.** The statement says `NEFT CR PAVANA ANALYTICS` and never says salary. All three models labelled the credits "other", so income stayed empty and a file that should be approved was referred. It failed in the safe direction. It is not fixed, because fixing it now would be tuning on the hold-out set.

## What does not work yet

- No scanned documents, photos or languages other than English.
- An EMI whose line says neither "EMI" nor "loan", which the applicant did not declare and the model mislabels, could go unnoticed. This is the most likely route to a wrong approval, and no test case covers it.
- The synthetic PDFs are cleaner than real bank statements. Only two layouts were tried.
- One account is one officer. There are no roles, teams or second approver.
- Free hosting: the API sleeps, one file is processed at a time, and daily limits apply. Three files started together on the live site took 75 to 96 seconds each, against about 9 seconds for one alone earlier that day.
- There is no button to delete an account or sign out everywhere.
- PyMuPDF's AGPL licence needs review before commercial use.

**What I would do next**

1. Get a fresh hold-out set from someone who has not seen the code, and use it to decide which model is asked first. On the results above, gpt-oss-120b should not be.
2. Match salary credits to the employer's name on the slips, and test that on the fresh set.
3. Ask about any unexplained repeating debit, which would close the gap described above for an EMI with no clear wording.
4. Sit with credit officers, measure time per file and count their corrections.
5. Add OCR, roles with a second approver, and paid model plans that do not train on submitted data.

## Run it locally

Needs Python 3.13, Node 24 and a PostgreSQL database, such as a free Neon project. The live link above needs none of this.

```powershell
git clone https://github.com/Suyog-Repal/loandesk.git
cd loandesk/backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt -c constraints.txt
copy .env.example .env          # then fill in DATABASE_URL and GROQ_API_KEY
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --reload
```

In a second terminal:

```powershell
cd loandesk/frontend
npm ci
npm run dev
```

Open http://localhost:5173, choose **Try Demo**, then a sample applicant. On macOS or Linux, use `.venv/bin/python` and `cp`.

| Variable in `backend/.env` | Needed | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Yes | Postgres address. Use the pooled one for Neon |
| `DIRECT_DATABASE_URL` | For Neon | Address without `-pooler`, for migrations |
| `GROQ_API_KEY` | Yes, or use Gemini first | Default model provider |
| `GEMINI_API_KEY` | No | Turns on the fallback |
| `LLM_PROVIDER`, `LLM_FALLBACK` | No | `groq` and `gemini` by default. `none` switches the fallback off |
| `GROQ_MODEL`, `GEMINI_MODEL` | No | Model names |
| `GOOGLE_CLIENT_ID` | No | Turns on sign-in. Without it everyone is a guest |
| `ALLOWED_ORIGINS`, `PROXY_SECRET` | Hosted only | Allowed web address, and the secret shared with Vercel |

To host your own copy on Vercel, Render and Neon, follow [Deployment](docs/DEPLOYMENT.md).

### Tests and evaluation

```powershell
cd backend
.venv\Scripts\python -m pytest                       # needs no keys or database. Starts its own temporary Postgres
.venv\Scripts\python evaluate.py --true-facts        # rules and calculations only, no model. Add --set holdout for the other 7
.venv\Scripts\python evaluate.py --model gemini-3.5-flash-lite
.venv\Scripts\python evaluate.py --set holdout --model openai/gpt-oss-20b
```

```powershell
cd frontend
npm run lint
npm test
npm run build
```

Scores are written to [`data/results`](data/results), with the model, prompt version and a fingerprint of the code. The raw model answers are kept in [`docs/evaluation`](docs/evaluation).

## Assignment coverage

| Asked for | Where |
| --- | --- |
| Read documents and pull out income, EMIs, average balance and bounces | `backend/app/extraction.py`, `underwriting/facts.py` |
| EMI, FOIR and eligibility in code, not by the model | `underwriting/calculations.py`, checked again by `tests/test_independent.py` |
| A policy of five or more rules, naming the rule behind each finding | Nine rules in `underwriting/policy.py` |
| A draft note with reasons, and a human final call | `notes.py`, and the decision step in the app |
| About 10 fake applicants, easy and tricky | 18 in [`data/`](data), described in [Dataset](docs/DATASET.md) |
| A live link, or one command | https://loandeskai.vercel.app |
| Results and examples of failures | [Evaluation](docs/EVALUATION.md) |
| AI-use note | [AI usage](docs/AI_USAGE.md) |
| Optional: cost and response time | [Evaluation](docs/EVALUATION.md#cost-and-response-time) |
| Going further: show where every number came from | Done |
| Going further: spot inconsistent documents | Done, as rule R8. It reports differences and never claims tampering |
| Going further: compare a small and a large open model | Done on the hold-out set: gpt-oss-20b read it better than gpt-oss-120b. See [Evaluation](docs/EVALUATION.md#the-larger-model-did-worse) |
| Going further: scanned images, Hindi or Marathi | Not done |

## AI use

LoanDesk was built with Claude Code, an AI coding assistant, which wrote most of the code, tests, data and documents under the author's direction. The running app uses Groq and Gemini models. Details are in [AI usage](docs/AI_USAGE.md).

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Lending policy](docs/LENDING_POLICY.md) · [Dataset](docs/DATASET.md) · [Deployment](docs/DEPLOYMENT.md) · [AI usage](docs/AI_USAGE.md) · [Presentation](docs/LoanDesk_Presentation.pptx)
