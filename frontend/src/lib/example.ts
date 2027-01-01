import type { RuleResult } from './api'

/** Sample applicant A07 as LoanDesk assesses it, shown on the landing page. A test compares it with the dataset. */
export const example = {
  name: 'Vikram Salunkhe', requested: '300000', tenure: 36,
  income: '52000', existingEmis: '9500', proposedEmi: '10253', foir: '37.99', limit: '50',
  /** From the bank statement. Money out is negative. */
  rows: [
    ['30-11-2026', 'SALARY BHIMA PHARMA', 52000, 77000],
    ['03-12-2026', 'UPI RENT', -11000, 66000],
    ['05-12-2026', 'NACH DR MANDOVI PERSONAL LOAN EMI', -9500, 56500],
    ['12-12-2026', 'UPI GROCERIES', -6500, 50000],
    ['18-12-2026', 'BILLPAY ELECTRICITY', -1500, 48500],
  ] as [string, string, number, number][],
  rules: [
    ['Age', 'PASS'], ['Income', 'PASS'], ['FOIR', 'PASS'], ['Bounced payments', 'PASS'], ['Average balance', 'PASS'],
    ['Employment', 'PASS'], ['Loan amount', 'PASS'], ['Consistency', 'REFER'], ['Completeness', 'PASS'],
  ] as [string, RuleResult][],
  finding: 'The statement shows an EMI that was not declared.',
}
