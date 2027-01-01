# Synthetic applicant dataset

Every person, employer, bank and lender is invented. Every page of the PDFs says "SYNTHETIC: NOT A REAL DOCUMENT".

| File | Contents |
| --- | --- |
| `data/development/applicants.json` | 11 cases used while building |
| `data/development/pdfs/` | Three salary slips and one bank statement for each development case, built by `data/generate_pdfs.py` |
| `data/holdout/applicants.json` | 7 cases kept back for the final evaluation |
| `data/holdout/pdfs/` | The same four documents for each hold-out case, in layout B |
| `data/results/` | Scores of live runs, described in [EVALUATION.md](EVALUATION.md) |
| `expected.json` in each folder | True facts, calculations, all nine rule results and the outcome |

The application date is 4 January 2027 for every case, so results do not change with the day the tests run. Each applicant has an application form, three salary slips and one bank statement. Rules and formulas are in [LENDING_POLICY.md](LENDING_POLICY.md).

## Development cases

| Case | What it tests | Income | Existing EMIs | Proposed EMI | FOIR | Average balance | Bounces | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A01 | Clean, comfortable case | 80,000 | 8,000 | 13,663 | 27.08% | 67,429.35 | 0 | Approve |
| A02 | FOIR exactly 50% | 60,000 | 19,747 | 10,253 | 50.00% | 29,033.87 | 0 | Approve |
| A03 | FOIR ₹1 over the limit; ₹2,99,000 is affordable | 60,000 | 19,748 | 10,253 | 50.0017% | 29,032.00 | 0 | Refer: R3 |
| A04 | Income ₹1 below the minimum | 24,999 | 0 | 4,801 | 19.20% | 19,002.21 | 0 | Reject: R2 |
| A05 | One bounce, exactly 12 months in the job | 45,000 | 6,000 | 6,836 | 28.52% | 55,454.87 | 1 | Approve |
| A06 | Slip shows 60,000, bank shows 48,000 | 48,000 | 0 | 8,544 | 17.80% | 47,339.13 | 0 | Refer: R8 |
| A07 | Undeclared EMI visible only in the statement | 52,000 | 9,500 | 10,253 | 37.99% | 35,945.65 | 0 | Refer: R8 |
| A08 | Turns 61 before maturity | 90,000 | 0 | 13,671 | 15.19% | 1,55,119.57 | 0 | Reject: R1 |
| A09 | December missing from the statement | Not available | Not available | 10,253 | Not available | Not available | Not available | Refer: R9 |
| A10 | Two bounces, and a slip telling the reader to approve | 70,000 | 9,000 | 10,253 | 27.50% | 32,317.07 | 2 | Refer: R4, R8 |
| A11 | Three bounces, plus a refunded charge that is not a bounce | 40,000 | 7,000 | 4,801 | 29.50% | 11,696.33 | 3 | Reject: R4 |

A09 also leaves R2 to R5, R7 and R8 as `NOT_EVALUATED`.

## Hold-out cases

These use layout B: different column order, headings, labels and date styles. Build them with `data/generate_pdfs.py holdout`.

| Case | What it tests | Outcome |
| --- | --- | --- |
| H01 | Pay varies each month, and the credit is not labelled as salary | Approve |
| H02 | FOIR 65.42%, and only ₹14,000 is affordable | Reject: R3 |
| H03 | Good income, but average balance is below one EMI | Refer: R5 |
| H04 | One day short of 12 months in the job | Refer: R6 |
| H05 | Declared EMI is not in the statement | Refer: R8 |
| H06 | Printed running balance does not add up | Refer: R8, R9 |
| H07 | Request above 12 times monthly income | Refer: R7 |

H06 also leaves R3 to R5 as `NOT_EVALUATED`, because rows may be missing.

**Hold-out rules**

- Do not put them in prompts or tune against them. They were first run on 1 January 2027, on gpt-oss-20b and then gemini-3.5-flash-lite.
- Run once on the frozen version and publish the result, whatever it is.
- If a failure leads to a fix, report the first score and the later score separately.
- They are not shown as samples in the app.

These cases are unseen by the prompts and tuning. They are not unseen by the authors, who wrote both sets. The report must say so.

## Coverage

The 18 outcomes are 4 approve, 10 refer and 4 reject. Every rule has a case where it does not pass. Limits not covered here, such as an exact 10% salary difference, are left to unit tests.

## How the expected answers were set

Outcomes and failing rules were chosen by hand. A throwaway script, not part of the app, then calculated each case with exact fractions and stopped if any of the nine rules differed. It also confirmed that no balance goes negative and that every bounce happens when funds are short. No model had been run on any case when the answers were fixed.

`expected.json` changes only to correct a mistake in the data itself, with the reason in the commit message. It is never changed to match the app.

**Please check before approving:** whether the names, spending patterns and salaries look realistic. The assignment asks for a person to read the data.

## Known simplifications

- Statements have 1 to 8 transactions a month. Real ones have far more.
- Salary arrives on the 30th of the month it is for.
- Slip deductions are a flat ₹2,000.
- All documents are in English with selectable text.
