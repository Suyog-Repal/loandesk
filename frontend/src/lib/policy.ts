import type { Policy } from './api'
import { inr } from './format'

const n = (value: string) => String(Number(value))
export interface PolicyRule { id: string; name: string; asks: string; threshold: string; otherwise: string; result: 'REFER' | 'REJECT' | 'BOTH' }

/** The rules in words. Every limit comes from the API, so this page cannot disagree with the checks. */
export const policyRules = (p: Policy): PolicyRule[] => [
  { id: 'R1', name: 'Age', asks: 'Is the applicant old enough now, and not too old when the loan ends?', threshold: `At least ${p.min_age} on the application date, at most ${p.max_age_at_maturity} at maturity`, otherwise: 'Reject', result: 'REJECT' },
  { id: 'R2', name: 'Income', asks: 'Is net monthly income high enough?', threshold: `At least ${inr(p.min_monthly_income)}`, otherwise: 'Reject, or refer while the income sources disagree', result: 'REJECT' },
  { id: 'R3', name: 'FOIR', asks: 'How much of income would go to EMIs, with this loan included?', threshold: `At most ${n(p.max_foir_percent)}%`, otherwise: `Refer with an affordable amount. Reject if that is below ${inr(p.min_loan_amount)}`, result: 'BOTH' },
  { id: 'R4', name: 'Bounced payments', asks: `How many payments were returned for insufficient funds in ${p.statement_months} months?`, threshold: `At most ${p.max_bounces}`, otherwise: `Refer below ${p.reject_bounces}. Reject at ${p.reject_bounces} or more`, result: 'BOTH' },
  { id: 'R5', name: 'Average balance', asks: 'Does the account usually hold enough to pay the new EMI?', threshold: `At least ${n(p.min_balance_in_emis)} proposed EMI${Number(p.min_balance_in_emis) === 1 ? '' : 's'}`, otherwise: 'Refer', result: 'REFER' },
  { id: 'R6', name: 'Employment', asks: 'How long has the applicant been in the current job?', threshold: `At least ${p.min_employment_months} completed months`, otherwise: 'Refer', result: 'REFER' },
  { id: 'R7', name: 'Loan amount', asks: 'Is the requested amount one the policy covers?', threshold: `${inr(p.min_loan_amount)} to ${inr(p.max_loan_amount)}, and at most ${n(p.max_income_multiple)} times monthly income`, otherwise: 'Refer', result: 'REFER' },
  { id: 'R8', name: 'Consistency', asks: 'Do the documents agree with each other and with the application?', threshold: `No open differences. Slip and bank salary may differ by up to ${n(p.max_salary_difference_percent)}%, and EMIs by ${inr(p.emi_match_tolerance)}`, otherwise: 'Refer', result: 'REFER' },
  { id: 'R9', name: 'Completeness', asks: 'Is every required document and figure available?', threshold: 'Nothing missing', otherwise: 'Refer', result: 'REFER' },
]
