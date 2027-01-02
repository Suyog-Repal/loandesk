# AI usage

Two different kinds of AI are involved: the assistant that helped build LoanDesk, and the models that run inside it.

## Building LoanDesk

| Tool | Used for |
| --- | --- |
| Claude Code (Anthropic) | Planning, most of the code, tests, synthetic data, PDF layouts, interface, deployment files, security checks, evaluation, documents and the presentation |

Claude Code wrote most of what is in this repository. The author chose the problem, set the requirements for each phase, decided what to include and leave out, created and configured the hosting, database, Google and model accounts, sent work back when it was not good enough, and made every commit.

Examples of the author's direction:

- calculations and policy decisions stay out of the language model;
- the first landing page was rejected and redesigned;
- a planned task that waited for Groq's daily quota was cancelled in favour of an automatic Gemini fallback;
- hold-out results must not be tuned against, and unfinished evaluations must be reported as unfinished.

**Checks on the assistant's work.** Code written by an assistant can look right and be wrong, and its tests can share its mistakes. So:

- expected answers were fixed before any model was run on a case;
- a throwaway script calculated each case separately, with exact fractions;
- `backend/tests/test_independent.py` repeats the arithmetic by other methods, without using the app's calculations;
- features were tried in a real browser and on the live site, not only in unit tests;
- prompts were evaluated with real model calls.

None of this is a review by an independent person.

## Running LoanDesk

| Model | Role |
| --- | --- |
| `openai/gpt-oss-120b` on Groq | Asked first |
| `gemini-3.5-flash-lite` from Google | Takes over when Groq is unavailable |
| `openai/gpt-oss-20b` on Groq | Evaluation only. Not used on the live site |

The models read fields and transactions from one page at a time, label transactions, and write a short explanation of the finished result. They do not calculate, apply policy or decide. Each run stores which model did each stage, and the page shows it.

No model was trained or fine-tuned. Improvements came from prompts and from the code that checks answers.

## What a reader should know about the results

- **The prompts and checks were tuned on the development cases.** Scores on those cases, including 11 of 11 for Gemini, are not independent.
- **One code change came from a Gemini mistake on a development case.** Gemini left out the label beside a figure, so code now looks for the label on the same line. The published development score is from after this change.
- **The hold-out answers were not secret.** The author and the assistant wrote both sets, and the table of hold-out outcomes was open during development. No prompt, rule or extraction check was changed because of a hold-out result.
- **One note check was tightened after reading hold-out notes.** It makes the check stricter and did not change a recommendation. The first score is kept.
- **H01 failed on all three models and was left as it is.** A salary credit that never says "salary" was not recognised, so a file that should be approved was referred.
- **gpt-oss-120b, the model asked first on the live site, did worst on the hold-out set.** It got 5 of 7 recommendations and 20 of 63 rules right, against 6 of 7 and 58 of 63 for each of the other two. On the development cases it got 10 of 11. It approved nothing wrongly, and no wrong fact was shown as verified. It was chosen before it was measured, and nothing was changed after seeing these results.

The figures are in [EVALUATION.md](EVALUATION.md).

## Data

Every applicant, employer, bank and lender was invented with the assistant's help. No real person's data was used in building or testing. Free model tiers may use what they are sent to improve their services, which is one more reason the app accepts synthetic documents only.
