# LoanDesk requirements

## Problem

A credit officer at a mid-sized NBFC spends about 40 minutes on each personal-loan file: reading the salary slips and bank statement, working out income and existing EMIs, checking policy and writing a note. Tired officers make mistakes.

LoanDesk reads the documents, shows where each figure came from, checks the policy in code and drafts the note. The officer reviews it and decides.

**User:** a credit officer handling many files a day, mostly on a desktop, sometimes on a tablet or phone.

**Good result:** the officer can trust or correct every figure quickly, and nothing uncertain is presented as fact.

## Core requirements

| ID | Requirement | Assignment |
| --- | --- | --- |
| C1 | Read text-based PDF salary slips and bank statements | Core 1 |
| C2 | Extract monthly income, existing EMIs, average balance and bounced payments | Core 1 |
| C3 | Calculate EMI, FOIR and eligibility in Python, never with the model | Core 2 |
| C4 | Check nine policy rules and name the rule behind each finding | Core 3 |
| C5 | Draft a note recommending approve, reject or refer, with reasons | Core 4 |
| C6 | The officer edits the note and records the final decision. Differing from the recommendation needs a reason | Core 4 |

## Trust and safety

| ID | Requirement |
| --- | --- |
| T1 | Every extracted fact has a document, page and exact quote. Code confirms that the quote is on that page |
| T2 | Missing or unverified facts stay empty and lead to Refer. They never become zero |
| T3 | Inconsistencies are worded as reasons for review, never as fraud |
| T4 | Figures in the drafted note must match calculated values. Otherwise a plain template is used |
| T5 | Document text cannot instruct the system. Instruction-like text leads to Refer |
| T6 | Corrections keep the original value and reason, and create a new assessment |
| T7 | Decisions and corrections are recorded in an audit history |
| T8 | The policy is labelled synthetic wherever it appears |

## Access

| ID | Requirement |
| --- | --- |
| A1 | Public access without an account. The dashboard is the first page |
| A2 | Each browser gets an isolated anonymous workspace. No one can read or change another workspace's data |
| A3 | A permanent notice, and a confirmation at upload, say that only synthetic documents are allowed |
| A4 | Limits on uploads and model use protect the free tiers from abuse |
| A5 | Accounts and roles can be added later without changing application, assessment or decision code |

Google Sign-In, registration, login pages, email allowlists and a demo login are **out of scope in this phase**.

## Quality

| ID | Requirement |
| --- | --- |
| Q1 | Works on mobile, tablet and desktop from the first screen built, not as a later pass |
| Q2 | Keyboard use, visible focus, labelled controls, sufficient contrast and reduced motion (WCAG 2.2 AA as the target) |
| Q3 | Every view has loading, empty and error states |
| Q4 | ClauseGuardAI's colours, type and restrained enterprise style |
| Q5 | Interrupted processing recovers without duplicate results or lost corrections |
| Q6 | Secrets stay out of the repository. `.env.example` lists what is needed |
| Q7 | Groq is the primary provider and Gemini the alternative, behind one interface |
| Q8 | Runs at no cost on free tiers |

## Evaluation rubric

| Criterion | Weight | How LoanDesk answers it | Evidence |
| --- | --- | --- | --- |
| It works | 30% | Upload to recorded decision, locally with one command and on a live link | `docker compose up`, live URL |
| AI and engineering quality | 25% | AI reads and drafts; code calculates; failures are visible | Tests, `ARCHITECTURE.md` |
| Evaluation and honesty | 20% | Answers fixed in advance; separate hold-out set; failures explained | `EVALUATION.md` |
| Product and business thinking | 15% | Built around the officer's file review; cost and risk per file stated | README, demo |
| Communication | 10% | A manager can follow it in ten minutes | README, video |

## Submission checklist

- [ ] Working code with one command, and a live link
- [ ] Synthetic documents and test cases
- [ ] README: the problem, a diagram, key decisions and why, what does not work, what comes next
- [ ] Results: the score and examples of failures
- [ ] Demo video of 3 to 5 minutes, including one decision you are proud of
- [ ] AI-use note naming every AI tool used, including Claude Code. The assignment says hiding this is not acceptable
- [ ] Steady commit history
- [ ] Optional: running cost and response time

## Not planned

OCR, Hindi or Marathi documents, other loan products, credit bureau data, note export and analytics. The assignment gives extra credit for further ideas only when the core is solid. Two are part of the core design: showing where numbers came from, and spotting inconsistencies.

## Open

The submission deadline is to be confirmed.
