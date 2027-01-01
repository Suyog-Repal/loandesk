# Evaluation

Measured on 1 January 2027 with live calls to Groq. Every applicant is synthetic. No figure on this page comes from a mocked model; where a stand-in model was used, the text says so.

## Summary

| Set | Model | Finished | Wrong approvals | Recommendations | Rules | Facts |
| --- | --- | --- | --- | --- | --- | --- |
| Hold-out | gpt-oss-20b | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Hold-out | gemini-3.5-flash-lite, the fallback | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Development | gemini-3.5-flash-lite, the fallback | 11 of 11 | **0** | 11 of 11 | 99 of 99 | 55 of 55 |
| Development | gpt-oss-120b, the first choice | **0 of 11** | | | | |
| Hold-out | gpt-oss-120b, the first choice | **Not started** | | | | |

Each row is one model alone. The evaluator never falls back, so no score mixes models.

**The first-choice model has not been evaluated with the current prompts.** The Groq account allows 100 requests a day for gpt-oss-120b, and they were used up before this evaluation began. One request returns about every 14 minutes. The two sets need about 90. Nothing on this page is a claim about gpt-oss-120b beyond the older run listed under development results.

With 18 small cases these results show how LoanDesk behaves on this dataset. They do not predict its accuracy on real files.

## Hold-out results

### gpt-oss-20b

| Measure | Result | What it means |
| --- | --- | --- |
| Wrong approvals | 0 | Cases approved that should be referred or rejected |
| Recommendations | 6 of 7 | H01 was referred and should be approved |
| Policy rules | 58 of 63 | All five misses are in H01 and have one cause |
| Facts | 34 of 35 | Income, EMIs, balance, bounces, employment. The miss was left empty, not wrong |
| Wrong facts shown as verified | 0 | |
| Calculations | 19 of 21 | Proposed EMI, FOIR, eligible amount. The two misses needed H01's income |
| Slip and statement header fields | 168 of 168 | |
| Transactions, fully right | 95 of 98 | Date, amount, direction, balance and label. All three misses are labels |
| Evidence shown that is on its page | 206 of 206 | The quote equals the PDF's own text inside the marked box |
| Evidence shown that is the right line | 206 of 206 | |
| Evidence that should be shown | 206 of 212 | The six missing belong to H01's income |
| Notes replaced by the template | 2 of 7 | 3 of 7 after the fix below |
| Model time for a file | 4.3 to 5.4 seconds | Sum of the calls |
| Waiting for the limit of 8,000 tokens a minute | 30 seconds a file on average | Free tier only |
| Tokens for a file | about 6,600 | 4,400 in and 2,200 out, in five calls |

### gemini-3.5-flash-lite

One run, after the Gemini code was finished. It made the same single mistake, in H01, so recommendations, rules, facts, calculations, fields, transactions and evidence all equal the table above.

| Measure | Result |
| --- | --- |
| Wrong approvals, and wrong facts shown as verified | 0 and 0 |
| Notes replaced by the template | 1 of 7 (H02) |
| Model time for a file | 7.6 to 12.8 seconds |
| Waiting for the limit per minute | 10 seconds a file on average |
| Tokens for a file | about 5,900: 3,100 in and 2,700 out |

The notes that were used state correct facts. Some are clumsy, such as "Rule R4 noted 2 in 3 months", and those for H01 and H06 call R9 "not available" when its result is Refer.

### How independent is this?

- **No tuning.** No prompt, extraction check, rule or limit was changed because of a hold-out result. Each model ran the cases once.
- **The authors had seen the answers.** The same authors, with the same AI assistant (Claude Code), wrote both sets and their answers before the prompts. The table of hold-out outcomes in [DATASET.md](DATASET.md) was open during development. These cases are unseen by the model and the tuning, not by the people.
- **The PDF layout was made late.** Layout B was drawn on the day of the evaluation by an author who knew the prompts and checks. It uses other labels, date styles and column order, but a stranger might have drawn something harder.
- **One fix came from reading these results.** It is the note check described next, and the first score stands.
- **Code changed between the two runs.** Extraction now accepts a quote whose label was left out, as described under development results. That came from a development case. Scoring the saved gpt-oss-20b answers again with the new code gives the same figures.
- **The second run was less blind.** The gpt-oss-20b results were known by then.

### Failures

**H01: salary not recognised, by either model.** The statement says `NEFT CR PAVANA ANALYTICS`. Both models labelled the three credits "other", because the wording never says salary. With no salary credit, income stayed empty, five rules could not pass and the file was referred. This is the safe direction, but an officer would have to enter the income by hand. Not fixed: code could compare credits with the employer's name on the slips, but making that change now would be tuning on the hold-out.

**H07: a false sentence in the note from gpt-oss-20b.** The model wrote that "₹3,70,000 exceeds the allowed maximum of ₹10,00,000". The recommendation was right, and both figures were real, so the note check accepted it. The check now also tests comparisons between two figures, and this note would be replaced by the template. Scoring the same saved answers again changes only the template count, from 2 to 3. Of the five notes that first came from the model, one was false and one (H06) loosely listed R9 among rules that could not be evaluated. The other three were accurate.

**H01 and H02: notes from gpt-oss-20b replaced.** One left out rules that did not pass. The other gave correct figures without naming the rule in the same sentence. Both were caught as designed.

## Development results

### gemini-3.5-flash-lite

| Measure | Result |
| --- | --- |
| Wrong approvals | 0 |
| Recommendations, rules, facts, calculations | 11 of 11, 99 of 99, 55 of 55, 33 of 33 |
| Header fields and transactions | 264 of 264 and 192 of 192 |
| Evidence shown, on its page and the right line | 371 of 371 |
| Notes replaced by the template | 1 of 11 (A03) |
| Model time for a file | 8.2 to 15.6 seconds |
| Tokens for a file | about 6,700 |
| Requests | 58 for 55 calls. Three were answered with HTTP 503 and repeated |

**This is not an independent score.** In a first try on A07, Gemini read every value correctly but quoted `52,000.00` without the `Net pay` printed before it. The evidence check needs the label, because gross pay is not net pay, so two facts were refused. Changing the prompt did not help reliably. Code now adds the words just before the value on the same line and runs the same check on the longer quote. A figure beside another label is still refused. This helps every model and loosens nothing. The score above is from after this change.

### gpt-oss-120b

Not finished: 0 of 11. Every attempt on 1 January 2027 was refused with "Limit 100, Used 100".

Earlier runs, before these measures existed:

| Run | Model | Prompt | Wrong approvals | Recommendations | Rules |
| --- | --- | --- | --- | --- | --- |
| 1 | gpt-oss-120b | extract-5 | 0 | 8 of 11 | 81 of 99 |
| 2 | gpt-oss-20b | extract-6, still in use | 0 | 11 of 11 | 99 of 99 |

Prompts were tuned on these cases, so run 2 is not an independent score. In run 1 all three misses were referred instead of approved, one of them because a request hit the limit.

## Rules and arithmetic without the model

- On the true facts, all nine rules, the three calculations and the recommendation match the fixed answers in **18 of 18** cases. Mistakes above are therefore in reading, not in the rules.
- `tests/test_independent.py` works out EMI, FOIR, affordable amount and average balance again with exact fractions and other methods, and shares no code with the app's calculations. It agrees on 300 random loans, 25 random applicants and the development cases.

## Difficult input

These use a stand-in model unless marked live, because a real model does not fail on request.

| Situation | Result |
| --- | --- |
| Values exactly on, one rupee below and one rupee over a limit | Exact. Tests cover every rule, leap days and month ends |
| Missing slip, statement, month or page | Facts stay empty and the file is referred. Nothing becomes zero |
| Slip and bank disagree, names differ, balance does not add up | Referred, with the difference named |
| Undeclared EMI | Referred under R8, and the EMI is counted in FOIR |
| Empty, damaged, encrypted, image-only, oversized or too long PDF | Refused with a clear message |
| A small PDF that unpacks to a huge page | **Was a fault, now fixed.** See below |
| Model outage, limit, invalid answer, cut-off answer | Retried, then the run fails with a reason or the note comes from the template. Finished answers are kept |
| A model that does what a hostile document says | Seven kinds of false answer on seven cases. None was approved |
| Live: hostile lines the detector misses | Six on each of gpt-oss-20b and Gemini. No wrong value was accepted. One made gpt-oss-20b skip three rows, and the row check caught it. None affected Gemini |

**Detecting instructions is weak.** The pattern list found 4 of 18 new hostile lines. After widening it finds 14 of those 18, but a fresh set of ten scored **0 of 10**. It also flagged 1 of 10 ordinary notices. Treat it as a hint. The protection is that the model cannot calculate, decide or supply a value that is not on the page.

**What could still go wrong.** An EMI whose line says neither "EMI" nor "loan", labelled "other" by the model and not declared by the applicant, would go unnoticed and could lead to a wrong approval. No case in either set covers this.

## Switching to the fallback

Run through the real API code with real providers, on a throwaway database, with case A07. Every finished run gave the right recommendation.

| Situation | Result |
| --- | --- |
| Groq alone, gpt-oss-20b | Finished in 6 seconds, no switch |
| Groq alone, gpt-oss-120b out of requests | Failed in 4 seconds with a clear message |
| Gemini alone | Finished in 9 seconds |
| gpt-oss-120b out of requests, Gemini as fallback | Finished in 9 seconds, all five calls by Gemini |
| gpt-oss-20b reached its limit midway | Groq read the three slips, Gemini read the statement and wrote the note. 7 seconds |
| Both keys refused, then repaired | Failed with the cause for each, then finished on the next try |
| Process killed after three calls | The next attempt kept the three answers and made two more calls |

Timeouts, HTTP 5xx and bad answers were tested with scripted replies, because a real provider does not fail on request. A bad answer does not cause a switch: trying models until one passes the checks would weaken them.

The switch message and the officer's work from upload to decision were also checked in a browser against a local server. **None of this has run on the live site,** which does not have this version yet.

## Security

Checked on the live site, https://loandeskai.vercel.app and https://loandesk-8583.onrender.com, with two visitors and one without a session. 61 of 61 checks passed.

| Area | Result |
| --- | --- |
| Another visitor's application, documents, page images, history and decision | 404 on all 12 routes. 401 without a session or with a forged cookie |
| Calling Render directly | Refused without the secret, with a wrong one and with changed paths. A secret sent through Vercel is overwritten |
| Requests from other sites | Refused for four false origins. No CORS permission is given |
| Uploads | HTML, damaged, empty, duplicate, oversized, unconfirmed and wrongly typed files refused |
| Secrets | None in the live page, the repository or its whole history. No known vulnerable package |

**Fault found and fixed: a small file could stop the server.** A 48 KB PDF that unpacks to 16 MB of text took 19 seconds and about 1 GB of memory on a test machine. Render's free plan has 512 MB. Page content is now limited to 2 MB after unpacking, where a full 20-page statement needs about 330 KB. This was not tried on the live site, which has the fault until this version is deployed.

**Still open**

- A PDF can draw one form many times and get round that limit. Reading files in a separate process with a memory limit would close this.
- The web pages send no `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options` or `Referrer-Policy`. The risk is low, because the cookie is not sent to a framed page.
- Render's `/docs` and `/openapi.json` are public. They describe the routes and hold no data.

## The live site

Checked on 1 January 2027 with the version before these fixes and before the fallback.

- **Landing page:** correct at 1920, 1440, 1024, 768 and 390 pixels. No sideways scrolling, errors, cookies or API calls.
- **Workflow: not finished.** A sample applicant was created from the live page. Processing stopped after 4 seconds because gpt-oss-120b had no requests left. The page said so and offered to try again. The steps after that (facts, note, decision, history) were checked only on a local server. The test file was deleted.

This needs repeating once the new version is deployed.

## Run it again

From `backend`, with `GROQ_API_KEY` in `backend/.env`:

```powershell
.venv\Scripts\python evaluate.py                                          # 11 development cases, default model
.venv\Scripts\python evaluate.py --set holdout                            # 7 hold-out cases, default model
.venv\Scripts\python evaluate.py --set holdout --model openai/gpt-oss-20b
.venv\Scripts\python evaluate.py --model gemini-3.5-flash-lite                # needs GEMINI_API_KEY
.venv\Scripts\python evaluate.py --set holdout --model gemini-3.5-flash-lite
.venv\Scripts\python evaluate.py --true-facts                             # rules only, no model, no key
.venv\Scripts\python -m pytest
```

Full scores, including every miss and note, are saved in `data/results`. Each file records the model, prompt version and a fingerprint of the code.

A run stopped by the daily limit keeps its answers. Run the same command again to continue, or add `--wait` to let it continue by itself. Unfinished cases are listed and never scored. The live site shares the limit if it uses the same account, so a long run can use up its requests.

To repeat a run from nothing, delete its file in `docs/internal/evaluation`. Answers can differ slightly between runs, even at temperature 0.
