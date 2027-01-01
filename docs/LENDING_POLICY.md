# Synthetic lending policy

> **For demonstration only.** This policy is invented for LoanDesk. It is not the policy of any lender, not regulatory guidance, and must not be used for real credit decisions.

Version `demo-1.0`. Product: unsecured personal loan for salaried applicants, 12 to 60 whole months, fixed 14% a year on a reducing balance.

## Rules

All limits are inclusive: a value exactly on the limit passes.

| Rule | Passes when | Otherwise |
| --- | --- | --- |
| R1 Age | Age is at least 21 on the application date and at most 60 on the maturity date | Reject |
| R2 Income | Net monthly income is at least ₹25,000 | Reject |
| R3 FOIR | FOIR is at most 50% | Refer with the affordable amount. Reject if that amount is below ₹50,000 |
| R4 Bounces | 0 or 1 bounced payment in the statement window | 2: refer. 3 or more: reject |
| R5 Average balance | Average balance is at least one proposed EMI | Refer |
| R6 Employment | At least 12 completed months in the current job | Refer |
| R7 Amount | ₹50,000 to ₹10,00,000, and at most 12 times net monthly income | Refer |
| R8 Consistency | None of the inconsistencies below | Refer |
| R9 Completeness | Every required document and fact is present and verified | Refer |

**R8 inconsistencies**

- In any month, slip net pay and the bank salary credit differ by more than 10% of slip net pay.
- An EMI in the statement was not declared, or a declared EMI is not in the statement.
- The name or salary account's last four digits differ between documents, or the name or employer differs from the application.
- The statement's printed running or closing balance does not add up, or its dates are out of order.
- A document contains text that tries to instruct the reader or the AI.

An inconsistency is a reason for a person to look. It is never described as fraud, tampering or dishonesty. Ordinary explanations include a misread row, an advance, a loan just opened, or a second account.

## Result precedence

Each rule returns `PASS`, `REFER`, `REJECT` or `NOT_EVALUATED`.

1. Any `REJECT`: recommend **Reject**.
2. Otherwise any `REFER` or `NOT_EVALUATED`: recommend **Refer**.
3. Only nine `PASS` results: recommend **Approve**.

All rules are always evaluated and shown, even after one rejects. The recommendation is a draft; the credit officer decides.

**A rejection must rest on verified, undisputed facts.** If the income sources disagree, R2 and R3 can refer but not reject. If the EMI list is disputed, R3 can refer but not reject.

## Missing and unverified facts

- A fact is `verified`, `officer_confirmed`, `unverified` or `missing`. Only the first two enter a calculation.
- A missing or unverified fact is stored as null and shown as "Not available". It is **never replaced with zero**, an average or a guess.
- A rule that needs such a fact returns `NOT_EVALUATED` and names the fact. R9 refers.
- R7 still refers if the amount is outside the fixed range, even when income is unknown.
- Zero is a finding, not a default. "No bounces" and "no EMIs" need a complete statement: all three months, every page readable, and a running balance that adds up.
- If the running balance does not add up, rows may be missing. Average balance, bounce count and existing EMIs all become unverified.
- If a statement month is missing, no three-month figure is calculated from the remaining two.
- The applicant must state "no existing EMIs" explicitly. A blank answer is missing, not zero.
- An officer may confirm or correct a fact, with a reason. The extracted value is kept and the rules run again.
- Confirming or correcting a figure settles only the R8 inconsistencies about that figure: salary differences for income, EMI differences for existing EMIs, joining dates for employment. All others stay open.

## Definitions and formulas

**Statement window.** The three complete calendar months before the application date. For 4 January 2027: 1 October to 31 December 2026.

**Net monthly income.** The lower of two three-month averages: slip net pay, and bank salary credits. Taking the lower is cautious when they differ slightly.

**Existing EMIs.** The total of:
- EMIs paid in the last statement month, using that month's amount, counted once per loan;
- declared EMIs with no matching payment. A match is one-to-one and within ₹1.

An EMI paid earlier in the window but not in the last month is flagged for the officer. Including it is their decision, and until then existing EMIs are unverified. A bounced EMI that is presented again counts once.

**Proposed EMI.** With principal `P`, `n` months and `r = 0.14 / 12`:

```text
EMI = P × r × (1 + r)^n / ((1 + r)^n − 1)
```

**FOIR.**

```text
FOIR = (existing EMIs + proposed EMI) / net monthly income
```

**Affordable amount.** The largest multiple of ₹1,000, up to ₹10,00,000, whose rounded EMI keeps FOIR at or below 50%. This figure decides refer or reject in R3.

**Eligible amount.** The lowest of the affordable amount, 12 times net monthly income and the requested amount, rounded down to ₹1,000.

**Average balance.** The mean of the closing balance on every calendar day in the window. A day without transactions carries the previous closing balance. Days before the first transaction use the opening balance.

**Bounce.** A payment from the applicant's account returned for insufficient funds. Each returned presentation counts once. Return charges, refunded bank charges and cheques deposited from others are not bounces.

**Age.** Completed years. The maturity date is the application date plus `n` months, using the month's last day if the date does not exist. Turning 61 on the maturity date fails.

**Employment.** Completed months from the joining date to the application date. Joining on 4 January 2026 gives exactly 12 on 4 January 2027.

## Rounding

| Value | Convention |
| --- | --- |
| Arithmetic | Python `Decimal`, 28 significant digits. Never `float` |
| Proposed EMI | Nearest rupee, half up. The rounded EMI is used everywhere, because it is what the applicant pays |
| Affordable and eligible amounts | Down to a multiple of ₹1,000 |
| Income, balances and FOIR | Shown to two decimals, half up. Never rounded before comparing |

Income is kept as a three-month total, and limits are compared by multiplying instead of dividing: FOIR passes when `6 × obligations ≤ total`. Dividing by three first can turn an exact limit into a miss.

A displayed value can look equal to a limit and still fail: A03 has a FOIR of 50.0017%, shown as 50.00%. The app therefore also shows the difference in rupees, here "₹1 over the limit".
