import type { Fact, FactKey } from './api'
import { inr, plural } from './format'

export const factNames: Record<FactKey, string> = {
  net_monthly_income: 'Monthly income', existing_emis: 'Existing EMIs', average_balance: 'Average balance',
  bounce_count: 'Bounced payments', employment_months: 'Time in current job',
}
/** How code arrives at each figure from the lines that were read. */
export const factBasis: Record<FactKey, string> = {
  net_monthly_income: 'The lower of two three-month averages: net pay on the slips, and salary credits at the bank.',
  existing_emis: 'EMIs paid in the last statement month, plus any declared EMI with no matching payment.',
  average_balance: 'The mean closing balance across every day of the three months.',
  bounce_count: 'Payments returned for insufficient funds. Each return counts once.',
  employment_months: 'Completed months from the joining date to the application date.',
}
export const isCount = (key: FactKey) => key === 'bounce_count' || key === 'employment_months'

export function factValue(key: FactKey, value: string | null) {
  if (value === null) return 'Not available' // never zero
  return key === 'employment_months' ? plural(Number(value), 'month') : isCount(key) ? String(Number(value)) : inr(value)
}
export const openDifferences = (facts: Fact[]) => facts.flatMap(f => f.differences).filter(d => !d.settled).length
