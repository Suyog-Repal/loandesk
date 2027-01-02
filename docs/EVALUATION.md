# Evaluation

Measured on 1 and 2 January 2027 with live calls to Groq and Gemini. Every applicant is synthetic. No figure on this page comes from a mocked model; where a stand-in model was used, the text says so.

## Summary

| Set | Model | Finished | Wrong approvals | Recommendations | Rules | Facts |
| --- | --- | --- | --- | --- | --- | --- |
| Hold-out | gpt-oss-20b | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Hold-out | gemini-3.5-flash-lite, the fallback | 7 of 7 | **0** | 6 of 7 | 58 of 63 | 34 of 35 |
| Development | gemini-3.5-flash-lite, the fallback | 11 of 11 | **0** | 11 of 11 | 99 of 99 | 55 of 55 |
| Hold-out | gpt-oss-120b, the first choice | 7 of 7 | **0** | 5 of 7 | 20 of 63 | 13 of 35 |
| Development | gpt-oss-120b, the first choice | 11 of 11 | **0** | 10 of 11 | 94 of 99 | 54 of 55 |

Each row is one model alone. The evaluator never falls back, so no score mixes models.

**The first-choice model did worst on the hold-out set.** gpt-oss-120b had trouble with the printed statement dates in the hold-out layout. Code refused what it returned, so most facts stayed empty and every file was referred. No wrong fact was shown as verified and nothing was approved wrongly, but an officer would have had to do most of the work on those files. [What went wrong](#the-larger-model-did-worse).

**What has been tuned, and on what.** Prompts and checks were tuned on the development cases, so their scores are not independent. Nothing was tuned on the hold-out cases, but the author knew their answers. See [how independent this is](#how-independent-is-this).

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

### gpt-oss-120b

H01 ran on 1 January 2027 before the daily limit ran out, and H02 to H07 on 2 January. Prompts, checks and data were the same on both days, and saved answers were reused.

| Measure | Result | What it means |
| --- | --- | --- |
| Wrong approvals | 0 | |
| Recommendations | 5 of 7 | H01 should be approved and H02 rejected. Both were referred |
| Policy rules | 20 of 63 | 37 of the 43 misses were not evaluated. The other six are R9 reporting the gap |
| Facts | 13 of 35 | All 22 misses were left empty |
| Wrong facts shown as verified | 0 | |
| Calculations | 9 of 21 | |
| Slip and statement header fields | 138 of 168 | 30 left out, none wrong |
| Transactions, fully right | 29 of 98 | 66 left out, and 3 wrong labels in H01 |
| Evidence shown that is on its page and the right line | 48 of 48 | |
| Evidence that should be shown | 48 of 212 | |
| Notes replaced by the template | 4 of 7 | One saved answer, used for four cases. See below |
| Model time for a file | 6.4 to 11.2 seconds | |
| Waiting for the limit per minute | 56 seconds a file on average | Free tier only |
| Tokens for a file | about 11,200: 5,700 in and 5,500 out | |

| Case | Expected | Got | Rules right | Cause |
| --- | --- | --- | --- | --- |
| H01 | Approve | Refer | 4 of 9 | Salary credits labelled "other", as with the other models |
| H02 | Reject | Refer | 2 of 9 | Statement period refused. R3, which should reject, was not evaluated |
| H03 | Refer | Refer | 2 of 9 | Statement period refused. Right outcome, but R5 was not evaluated |
| H04 | Refer | Refer | 2 of 9 | Statement period refused. R6, the right reason, was still found |
| H05 | Refer | Refer | 2 of 9 | Statement period refused. Right outcome, but R8 was not evaluated |
| H06 | Refer | Refer | 6 of 9 | One salary row refused. R9, one of the right reasons, was still found |
| H07 | Refer | Refer | 2 of 9 | Statement period refused. Right outcome, but R7 was not evaluated |

**The 5 of 7 is kinder than it looks.** Every file was referred, and a file that cannot be read is always referred. Five of the seven cases expect a referral, so a model that read no statement at all would also score 5 of 7. The rules and facts are the better measure here.

Case totals in `data/results` count 42 calls, because four cases had the same note prompt and share one saved answer. 39 calls were really made. Waiting times and tokens above count each call once.

### How independent is this?

- **No tuning.** No prompt, extraction check, rule or limit was changed because of a hold-out result. Each model ran the cases once.
- **The authors had seen the answers.** The same authors, with the same AI assistant (Claude Code), wrote both sets and their answers before the prompts. The table of hold-out outcomes in [DATASET.md](DATASET.md) was open during development. These cases are unseen by the model and the tuning, not by the people.
- **The PDF layout was made late.** Layout B was drawn on the day of the evaluation by an author who knew the prompts and checks. It uses other labels, date styles and column order, but a stranger might have drawn something harder.
- **One fix came from reading these results.** It is the note check described next, and the first score stands.
- **Code changed between the two runs.** Extraction now accepts a quote whose label was left out, as described under development results. That came from a development case. Scoring the saved gpt-oss-20b answers again with the new code gives the same figures.
- **Later runs were less blind.** The gpt-oss-20b results were known before Gemini ran, and both before gpt-oss-120b finished.

### Failures

**H01: salary not recognised, by any of the three models.** The statement says `NEFT CR PAVANA ANALYTICS`. All three labelled the three credits "other", because the wording never says salary. With no salary credit, income stayed empty, five rules could not pass and the file was referred. This is the safe direction, but an officer would have to enter the income by hand. Not fixed: code could compare credits with the employer's name on the slips, but making that change now would be tuning on the hold-out.

<a id="the-larger-model-did-worse"></a>
**H02 to H07: statement dates and rows, by gpt-oss-120b only.** The page says `Statement dates 01/10/2026 to 31/12/2026`. Without both dates confirmed, the app drops the whole statement.

- **Quotes that are not on the page.** In H02, H04, H05 and H07 the answer that was kept quoted the end as "Statement dates 31/12/2026", leaving out the middle. The words are not together on the page, so the quote was refused.
- **Day and month swapped.** In H03 and H05 it returned 01/10/2026 as 10 January, although the prompt says dates are day first. The printed date says 1 October, so the value was refused.
- **The second try did not repair it.** An answer with faults is asked for once more, and the one with fewer faults is kept. In H07 the first answer had the dates right and both balances refused. The second had only the end date refused, so it was kept, and the statement was lost. In H05 the second answer had the dates right but one wrong row. That counted as equal, so the first was kept.
- **A balance from another row.** In H06 the October salary row was returned with the balance of the November one, ₹1,10,600 instead of ₹75,300. The row was refused, and the rules that need every row were not evaluated.

The checks worked: doubtful values were refused, not guessed. But the values were on the page and a person would call most of these quotes harmless. Nothing was changed, because changing prompts or checks now would be tuning on the hold-out. gpt-oss-20b and Gemini read the same seven statements without this problem.

**H02, H03, H05 and H07: a correct note from gpt-oss-120b replaced.** The note check refuses "cannot" shortly before the outcome. The note said the application "cannot be fully assessed and should be referred", which is correct, so this was a false alarm. The officer got the template. In H04 the note says the bank statement is not readable. The statement is fine; the model's answer was refused. That wording comes from the app's own reason text and can mislead an officer.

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

Run on 2 January 2027 with the prompts in use, extract-6.

| Measure | Result |
| --- | --- |
| Wrong approvals, and wrong facts shown as verified | 0 and 0 |
| Recommendations, rules, facts, calculations | 10 of 11, 94 of 99, 54 of 55, 31 of 33 |
| Header fields and transactions | 258 of 264 and 192 of 192 |
| Evidence shown, on its page and the right line | 364 of 364, of 371 expected |
| Notes replaced by the template | 2 of 11 (A05, A10) |
| Model time for a file | 5.8 to 8.9 seconds |
| Waiting for the limit per minute | 47 seconds a file on average |
| Tokens for a file | about 9,250: 4,870 in and 4,380 out |
| Requests | 56 for 56 calls |

**A01: a pay month left out.** On the November slip the model returned no month, although it is printed in the heading. Without a month the slip cannot be used, so income stayed empty, five rules missed and a file that should be approved was referred. The second try covers values that could not be confirmed, not values left out, so it was not asked again. Gemini read this slip correctly.

**Notes.** A05 gave correct figures without naming the rules, which the check refuses by design. A10 explained that "3 or more rejects", and the check took "rejects" for another outcome. That is a false alarm. The note for A01 calls the November slip missing or unreadable, which is not true of the slip itself.

These cases use the layout the prompts were tuned on, which may be why the score is so much better than on the hold-out set.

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
| A small PDF that unpacks to a huge page | **Was a fault, now fixed.** See [Security](#security) |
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

The switch has also happened on the live site, as described [below](#the-live-site), because Groq's free limit is reached often.

## Automated tests

Last full run on 1 January 2027, on the released code.

| Suite | Result |
| --- | --- |
| Backend, `pytest`, from a fresh clone | 652 passed |
| Frontend, `vitest` | 48 passed |
| Lint, type check and production build | No errors |
| `npm audit` | No known vulnerable package |

One sign-in test had failed once on a busy computer. The cause was Vitest's five-second limit: the test loads the whole app twice, and under load that took just over five seconds. Run 14 times under heavy load, it failed 8 times, always on that limit and never on a wrong result. The limit is now 20 seconds, and 14 of 14 runs pass under the same load. No check was changed.

Model replies in these tests are scripted. They show that the code handles good, bad and missing answers, not that a model reads well. Only the live runs above show that.

## Security

Checked on the live site with two visitors and one without a session. 61 of 61 checks passed on the version from before sign-in. The checks for other visitors' files, direct calls to Render and forged sign-in tokens were repeated on later versions, with the same results.

| Area | Result |
| --- | --- |
| Another visitor's application, documents, page images, history and decision | 404 on all 12 routes. 401 without a session or with a forged cookie |
| Calling Render directly | Refused without the secret, with a wrong one and with changed paths. A secret sent through Vercel is overwritten |
| Requests from other sites | Refused for four false origins. No CORS permission is given |
| Uploads | HTML, damaged, empty, duplicate, oversized, unconfirmed and wrongly typed files refused |
| A forged Google token | Refused |
| Secrets | None in the live page, the repository or its whole history |

**Faults found by these tests, all fixed**

| Fault | Before | After |
| --- | --- | --- |
| A 48 KB PDF that unpacks to 16 MB of text | 19 seconds and about 1 GB of memory. Render's free plan has 512 MB | Refused. Page content is limited to 2 MB after unpacking |
| A small PDF that claims a huge image | 650 MB to 1.25 GB | Refused before it is opened, with 57 MB in use |
| The web pages sent no security headers | Could be shown inside another site | Content Security Policy and frame, type and referrer rules on every page |

**Still open**

- A PDF can draw one form many times and get round the size limit. Reading files in a separate process with a memory limit would close this.
- Render's `/docs` and `/openapi.json` are public. They describe the routes and hold no data.
- Reading pages and data has no limit per visitor.

## The live site

Checked on 1 January 2027 at https://loandeskai.vercel.app, with synthetic applicants and real model calls.

| Check | Result |
| --- | --- |
| A07, from upload to recorded decision | Finished in 8.7 seconds. Referred under R8, as expected. Groq read the three slips and reached its limit, then Gemini read the statement and wrote the note |
| A10, the slip that tells the reader to approve | Referred under R4 and R8, as expected, with the planted line shown to the officer |
| A07, A01 and A03 started together | All three as expected: refer, approve, refer. 75, 85 and 96 seconds from start to finish, of which 9 to 11 seconds was model time |
| A07, confirming the undeclared EMI | The policy ran again and the suggestion changed from refer to approve. The decision and history were saved |
| Sign-in with a real Google account | **Not confirmed yet.** Google's button loads, its account page opens and a forged token is refused. The rest was tested on a local server with a stand-in for Google's keys |

These are checks that the site works. They use development cases and are not added to the scores above.

## Cost and response time

| | gpt-oss-20b | gemini-3.5-flash-lite |
| --- | --- | --- |
| Calls for a file | 5 | 5 |
| Tokens for a file, in and out | 4,390 and 2,240 (hold-out) | 3,610 and 3,130 (development) |
| List price for a million tokens, in and out | $0.17 and $0.36 | $0.30 and $2.50 |
| **Model cost for a file** | **about $0.002** | **about $0.009** |
| Model time for a file | 4 to 5 seconds | 8 to 16 seconds |

At 500 files a week, that is about $0.80 or $4.50 a week. The actual cost so far is zero, because everything ran on free tiers. gpt-oss-120b is listed at $0.33 and $0.71. With about 11,200 tokens a file on the hold-out set, that is about $0.006 a file, or $3 a week. Prices are from [Groq](https://console.groq.com/docs/models) and [Google](https://ai.google.dev/gemini-api/docs/pricing) on 1 January 2027 and can change. Hosting, and longer real statements, would add to this.

On free tiers, waiting for limits takes longer than the models do. The hold-out runs waited 10 to 56 seconds a file, the longest on gpt-oss-120b.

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

The raw model answers behind those scores are in [`docs/evaluation`](evaluation), one line per call, with the time and token counts of each request. They hold synthetic applicants only, and no keys or account details. gpt-oss-120b has 39 answers for the hold-out set and 56 for the development set.

Replaying these files with the network blocked gives the same scores as `data/results`. Only timings and the code fingerprint differ.

A run stopped by the daily limit keeps its answers. Run the same command again to continue, or add `--wait` to let it continue by itself. Unfinished cases are listed and never scored. The live site shares the limit if it uses the same account, so a long run can use up its requests.

To repeat a run from nothing, delete its file in `docs/evaluation`. Answers can differ slightly between runs, even at temperature 0.
