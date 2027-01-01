import type { Outcome, RuleResult } from './api'

/** Sample applicant A07 as LoanDesk assesses it, shown on the landing page. A test compares it with the dataset. */
export const example = {
  name: 'Vikram Salunkhe', employer: 'Bhima Pharma', requested: '300000', tenure: 36,
  joined: '02-04-2018', account: '4923',
  income: '52000', balance: '35945.65', existingEmis: '9500', proposedEmi: '10253', foir: '37.99', limit: '50',
  /** From the bank statement. Money out is negative. */
  rows: [
    ['30-11-2026', 'SALARY BHIMA PHARMA', 52000],
    ['03-12-2026', 'UPI RENT', -11000],
    ['05-12-2026', 'NACH DR MANDOVI PERSONAL LOAN EMI', -9500],
    ['12-12-2026', 'UPI GROCERIES', -6500],
    ['18-12-2026', 'BILLPAY ELECTRICITY', -1500],
    ['24-12-2026', 'CARD PURCHASE', -4000],
  ] as [string, string, number][],
  rules: [
    ['Age', 'PASS'], ['Income', 'PASS'], ['FOIR', 'PASS'], ['Bounces', 'PASS'], ['Balance', 'PASS'],
    ['Employment', 'PASS'], ['Amount', 'PASS'], ['Consistency', 'REFER'], ['Completeness', 'PASS'],
  ] as [string, RuleResult][],
  finding: 'The statement shows an EMI that was not declared.',
}

/** Three of the sample applicants, with what the policy suggests for each. */
export const cases: { id: string; title: string; suggests: Outcome }[] = [
  { id: 'A01', title: 'A clean, comfortable case', suggests: 'APPROVE' },
  { id: 'A03', title: 'FOIR one rupee over the limit', suggests: 'REFER' },
  { id: 'A11', title: 'Three bounced payments', suggests: 'REJECT' },
]
