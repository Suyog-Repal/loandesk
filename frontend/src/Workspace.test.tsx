import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { routes } from './App'
import { problems, type Values } from './components/ApplicationForm'
import type { ApplicationDetail, Fact, ModelCall } from './lib/api'
import { policyRules } from './lib/policy'
import { documentWindow } from './lib/requirements'

const fact = (values: Partial<Fact>): Fact => ({ key: 'bounce_count', value: '2', status: 'verified', extracted_value: '2', reason: null, evidence: [], correction: null, differences: [], needs_confirmation: false, ...values })
const salary = 'Salary slip and bank credit differ by more than 10% in Dec 2026.'
const file = (): ApplicationDetail => ({
  application: { id: 'a1', name: 'Kavita Nair', date_of_birth: '1990-01-01', employer: 'Pench Textiles', application_date: '2027-01-04', requested_amount: '250000.00', tenure_months: 36, declared_emis: [], status: 'assessed', created_at: '2027-01-04T05:00:00Z' },
  documents: [{ id: 'd1', type: 'bank_statement', filename: 'statement.pdf', size: 20000, page_count: 2 }],
  run: { id: 'r1', status: 'succeeded', step: null, backup_model: null, attempt: 1, error_message: null, created_at: '2027-01-04T05:00:00Z', finished_at: '2027-01-04T05:01:12Z' },
  facts: [
    fact({ key: 'net_monthly_income', value: '40000.00', extracted_value: '40000.00', differences: [{ message: salary, settled: false }], evidence: [{ document: 'd1', page: 2, quote: '30-12-2026 SALARY 40,000.00', box: [59.5, 84.2, 119, 168.4] }] }),
    fact({ key: 'average_balance', value: null, extracted_value: null, status: 'missing', reason: 'bank statement is missing or unreadable' }), fact({}),
  ],
  assessment: {
    id: 's1', is_current: true, policy_version: 'demo-1.0', recommendation: 'REFER', observations: [], problems: [], instruction_evidence: [],
    calculations: { proposed_emi: '8544.00', net_monthly_income: '40000.00', foir_percent: null, affordable_amount: null, eligible_amount: null },
    rules: [{ rule_id: 'R4', name: 'Bounced payments', result: 'REFER', threshold: 'At most 1', actual: '2', explanation: '2 in 3 months.' }, { rule_id: 'R5', name: 'Average balance', result: 'NOT_EVALUATED', threshold: 'At least ₹8,544', actual: null, explanation: 'Could not be checked.' }],
    draft_note: 'Draft recommendation: Refer', note_source: 'model', note_fallback_reason: null, provider: 'groq and gemini', model: 'm', model_calls: [], created_at: '2027-01-04T05:00:00Z',
  },
  officer_note: null, decision: null,
})

let view: ApplicationDetail, sent: { key: string; body: unknown }[], answer: Record<string, () => { status?: number; body: unknown }>
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open') }
  view = file(); sent = []; answer = {}
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url.replace('/api', '').split('?')[0]}`
    sent.push({ key, body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body })
    const { status = 200, body } = answer[key]?.() ?? { body: key === 'GET /applications/a1' ? view : key.endsWith('/audit') ? [] : {} }
    return new Response(JSON.stringify(body), { status })
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })
const open = (section = '') => render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/applications/a1' + (section && '?section=' + section)] })} />)
const bodies = (key: string) => sent.filter(s => s.key === key).map(s => s.body)

test('a quoted line opens its page with a mark in the right place', async () => {
  open()
  fireEvent.click(await screen.findByRole('button', { name: /30-12-2026 SALARY/ }))
  const page = screen.getByRole('img', { name: 'Page 2 of statement.pdf' }) as HTMLImageElement
  expect(page.getAttribute('src')).toBe('/api/documents/d1/pages/2')
  Object.defineProperties(page, { naturalWidth: { value: 1190 }, naturalHeight: { value: 1684 } })
  fireEvent.load(page)
  const { left, top, width, height } = screen.getByTestId('mark').style
  expect([left, top, width, height].map(parseFloat)).toEqual([10, 10, 10, 10].map(n => expect.closeTo(n, 5)))
})

test('a correction keeps what was read, names what it settles and shows the new result', async () => {
  open('facts')
  const income = within(await screen.findByRole('article', { name: 'Monthly income' }))
  fireEvent.click(income.getByRole('button', { name: 'Correct monthly income' }))
  const form = within(income.getByRole('form'))
  expect(form.getByText(/This settles the difference listed above, and no others/)).toBeTruthy()
  expect(form.getByRole('button', { name: 'Confirm as read' })).toBeTruthy()
  fireEvent.change(form.getByLabelText(/Correct amount/), { target: { value: '₹38,000' } })
  fireEvent.click(form.getByRole('button', { name: 'Save correction' }))
  expect(form.getByText('Say why, in a few words.')).toBeTruthy()
  expect(bodies('PUT /applications/a1/facts/net_monthly_income')).toEqual([])

  const after = file()
  after.facts[0] = { ...after.facts[0]!, value: '38000.00', status: 'officer_confirmed', differences: [{ message: salary, settled: true }], correction: { corrected_value: '38000.00', original_value: '40000.00', reason: 'Payslip reissued', created_at: '2027-01-04T06:00:00Z' } }
  after.assessment!.recommendation = 'APPROVE'
  answer['PUT /applications/a1/facts/net_monthly_income'] = () => ({ body: after })
  fireEvent.change(form.getByLabelText('Reason'), { target: { value: 'Payslip reissued' } })
  fireEvent.click(form.getByRole('button', { name: 'Save correction' }))
  expect(await income.findByText('₹38,000')).toBeTruthy()
  expect(income.getByText('₹40,000')).toBeTruthy()
  expect(income.getByRole('button', { name: /30-12-2026 SALARY/ })).toBeTruthy()
  expect(screen.getByText('Approve')).toBeTruthy()
  expect(bodies('PUT /applications/a1/facts/net_monthly_income')).toEqual([{ value: '38000', reason: 'Payslip reissued' }])
})

test('confirming sends no value, so the exact figure is kept', async () => {
  open('facts')
  fireEvent.click(await screen.findByRole('button', { name: 'Correct bounced payments' }))
  fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Checked' } })
  answer['PUT /applications/a1/facts/bounce_count'] = () => ({ body: view })
  fireEvent.click(screen.getByRole('button', { name: 'Confirm as read' }))
  await waitFor(() => expect(bodies('PUT /applications/a1/facts/bounce_count')).toEqual([{ reason: 'Checked' }]))
})

test('a missing figure is never shown as zero', async () => {
  open('figures')
  const heading = await screen.findByRole('heading', { name: 'Financial assessment' })
  expect(within(heading.closest('section')!).getAllByText('Not available')).toHaveLength(4)
  expect(screen.queryByText('₹0')).toBeNull()
})

test('each rule shows its ID, requirement, actual value, result and reason', async () => {
  open('policy')
  const row = (await screen.findByText('R4')).closest('li')!
  expect(row.textContent).toBe('R4Bounced paymentsRequirement: At most 1Actual: 2Refer2 in 3 months.')
  expect(screen.getByText('R5').closest('li')!.textContent).toContain('Actual: Not available')
})

test('a template note says so, and why', async () => {
  Object.assign(view.assessment!, { note_source: 'template', note_fallback_reason: 'The model\'s usage limit is reached.' })
  open('note')
  expect(await screen.findByText('No AI draft was used, so this note comes from a fixed template. Reason: The model\'s usage limit is reached.')).toBeTruthy()
  expect(screen.queryByText('Written by AI')).toBeNull()
})

const decide = async () => within(await screen.findByRole('form', { name: 'Your decision' }))
const decisions = () => bodies('POST /applications/a1/decision')

test('the processing details show who answered in each stage, and why the backup did', async () => {
  const call = (stage: ModelCall['stage'], provider: string, seconds: number, fallback_reason: string | null = null): ModelCall => ({ stage, provider, model: provider + '-m', seconds, prompt_tokens: provider === 'groq' ? 600 : 0, completion_tokens: provider === 'groq' ? 200 : 0, fallback_reason })
  view.assessment!.model_calls = [call('salary_slip', 'groq', 1.25), call('salary_slip', 'groq', 2), call('bank_statement', 'groq', 3), call('bank_statement', 'gemini', 61, 'usage limit reached')]
  Object.assign(view.assessment!, { note_source: 'template', note_fallback_reason: 'No language model is available right now.' })
  open()
  const show = async () => { fireEvent.click(await screen.findByRole('button', { name: 'AI processing details' })); return screen.getByRole('dialog', { name: 'AI processing details' }) }
  await screen.findByRole('button', { name: 'AI processing details' })
  expect(document.body.textContent).not.toMatch(/groq-m|gemini-m|model answers/) // nothing about models until asked
  const details = await show()
  expect(details.textContent).toContain('4 model answers in 1 min 7 s, backup model used')
  const rows = within(details).getAllByRole('listitem').map(r => r.textContent)
  expect(rows).toEqual(['Salary slipsGroq groq-mAnswers: 2Time: 3.3 sTokens: 1,200 in, 400 outNot needed', 'Bank statementGroq groq-mAnswers: 1Time: 3.0 sTokens: 600 in, 200 outNot needed',
    'Bank statementGemini gemini-mAnswers: 1Time: 1 min 1 sTokens: Not reportedBackup used because: Usage limit reached', 'Decision noteNo model answered'])
  expect(details.textContent).toContain('Reason: No language model is available right now.')
  expect(details.textContent).toContain('The whole run took 1 min 12 s')
  fireEvent.click(within(details).getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  cleanup()
  view.assessment!.model_calls = [] // stored before each stage was recorded
  view.run = { ...view.run!, status: 'failed' }
  open()
  const old = (await show()).textContent
  expect(old).toContain('processed before LoanDesk recorded each stage')
  expect(old).not.toContain('whole run')
})

test('a decision needs a choice, a reason to override, and a confirmation', async () => {
  open('note')
  const form = await decide(), record = () => fireEvent.click(form.getByRole('button', { name: 'Record decision' }))
  expect(form.getAllByRole<HTMLInputElement>('radio').some(r => r.checked)).toBe(false) // the suggestion is never preselected
  record()
  expect(form.getByText('Choose a decision.')).toBeTruthy()
  fireEvent.click(form.getByRole('radio', { name: /Refer/ }))
  expect(form.queryByLabelText('Reason for overriding')).toBeNull()
  fireEvent.click(form.getByRole('radio', { name: 'Approve' }))
  fireEvent.change(form.getByLabelText('Reason for overriding'), { target: { value: '  ' } })
  record()
  expect(form.getByText('Give a reason, in a few words.')).toBeTruthy()
  expect(screen.queryByRole('dialog')).toBeNull()
  fireEvent.change(form.getByLabelText('Reason for overriding'), { target: { value: ' Long-standing customer ' } })
  record()
  expect(decisions()).toEqual([])
  answer['POST /applications/a1/decision'] = () => {
    view = { ...view, application: { ...view.application, status: 'decided' }, decision: { assessment_id: 's1', outcome: 'APPROVE', final_note: 'Draft recommendation: Refer', override_reason: 'Long-standing customer', created_at: '2027-01-04T07:00:00Z' } }
    return { status: 201, body: {} }
  }
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Record decision' }))
  const heading = await screen.findByRole('heading', { name: /Final decision.*Approved/ })
  expect(decisions()).toEqual([{ assessment_id: 's1', outcome: 'APPROVE', override_reason: 'Long-standing customer' }])
  expect(document.activeElement).toBe(heading)
  expect(screen.getByText('Overridden by the officer')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Save note|Record decision|Edit details|Process/ })).toBeNull()
})

test('the note is saved, restored and kept while looking at another section', async () => {
  open('note')
  const note = () => screen.getByLabelText<HTMLTextAreaElement>('Note')
  await screen.findByLabelText('Note')
  fireEvent.change(note(), { target: { value: 'My note' } })
  fireEvent.click(screen.getByRole('link', { name: /Policy checks/ }))
  fireEvent.click(await screen.findByRole('link', { name: /Decision note.*unsaved/ }))
  expect(note().value).toBe('My note')
  // Unsaved text would be left out of the decision, so it has to be settled first.
  expect((await decide()).getByRole<HTMLButtonElement>('button', { name: 'Record decision' }).disabled).toBe(true)
  answer['PUT /applications/a1/note'] = () => ({ body: { text: 'My note', is_current: true } })
  fireEvent.click(screen.getByRole('button', { name: 'Save note' }))
  expect(await screen.findByText('Your saved version')).toBeTruthy()
  expect(bodies('PUT /applications/a1/note')).toEqual([{ assessment_id: 's1', text: 'My note' }])
  fireEvent.click(screen.getByRole('button', { name: 'Restore draft' }))
  expect(note().value).toBe('Draft recommendation: Refer')
  fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
  expect(note().value).toBe('My note')
})

test('leaving with an unsaved note asks first', async () => {
  open('note')
  fireEvent.change(await screen.findByLabelText('Note'), { target: { value: 'My note' } })
  fireEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Lending policy' }))
  const dialog = await screen.findByRole('dialog', { name: 'Leave without saving the note?' })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Keep editing' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByLabelText<HTMLTextAreaElement>('Note').value).toBe('My note')
})

test('a note for an earlier result is offered, not used', async () => {
  view.officer_note = { text: 'Older note', is_current: false }
  open('note')
  expect((await screen.findByLabelText<HTMLTextAreaElement>('Note')).value).toBe('Draft recommendation: Refer')
  fireEvent.click(screen.getByRole('button', { name: 'Use my earlier note' }))
  expect(screen.getByLabelText<HTMLTextAreaElement>('Note').value).toBe('Older note')
})

test('an outdated result cannot be decided', async () => {
  view.assessment!.is_current = false; view.application.status = 'draft'
  open('note')
  expect(await screen.findByText(/out of date, so it cannot be edited or decided/)).toBeTruthy()
  expect(screen.queryByRole('form')).toBeNull()
})

test('a result replaced elsewhere is refused, reloaded and has to be chosen again', async () => {
  open('note')
  const form = await decide()
  fireEvent.click(form.getByRole('radio', { name: /Refer/ }))
  fireEvent.click(form.getByRole('button', { name: 'Record decision' }))
  answer['POST /applications/a1/decision'] = () => {
    view = { ...view, assessment: { ...view.assessment!, id: 's2', recommendation: 'REJECT' } }
    return { status: 409, body: { error: { code: 'newer_assessment', message: 'This is not the latest assessment. Review the latest one first.' } } }
  }
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Record decision' }))
  expect((await screen.findByRole('alert')).textContent).toContain('not the latest assessment')
  await waitFor(() => expect(screen.getByRole('radio', { name: /Reject.*As suggested/ })).toBeTruthy())
  expect(screen.getAllByRole<HTMLInputElement>('radio').some(r => r.checked)).toBe(false)
})

test('the history shows corrections, what each reassessment changed, and the decision', async () => {
  const event = (id: string, action: string, details: object) => ({ id, action, actor: 'officer', details, created_at: '2027-01-04T05:00:00Z' })
  answer['GET /applications/a1/audit'] = () => ({ body: [event('1', 'processing_completed', { recommendation: 'REFER' }), event('2', 'fact_corrected', { key: 'bounce_count', original: '2', value: '1', reason: 'Bank error', recommendation: 'APPROVE' }),
    event('3', 'decision_recorded', { outcome: 'REJECT', recommendation: 'APPROVE', override_reason: 'Employer closing' })] })
  open('history')
  const [decision, correction] = await screen.findAllByRole('listitem').then(all => all.filter(l => l.querySelector('time')))
  expect(decision!.textContent).toMatch(/Final decision.*Rejected.*overriding the system, which suggested Approve.*Employer closing/)
  expect(correction!.textContent).toMatch(/2 changed to 1Reason: Bank errorPolicy checked again: Refer.*became.*Approve/)
})

test('the policy page takes every limit from the API', async () => {
  const policy = { version: 'demo-9', notice: 'Synthetic.', annual_rate_percent: '14', min_tenure_months: 12, max_tenure_months: 60, statement_months: 3, min_age: 22, max_age_at_maturity: 61, min_monthly_income: '26000', max_foir_percent: '45', max_bounces: 2, reject_bounces: 5,
    min_balance_in_emis: '1', min_employment_months: 18, min_loan_amount: '60000', max_loan_amount: '900000', max_income_multiple: '11', max_salary_difference_percent: '9', loan_amount_step: '1000', emi_match_tolerance: '1' }
  expect(policyRules(policy).map(r => r.id)).toEqual(['R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8', 'R9'])
  answer['GET /policy'] = () => ({ body: policy })
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/policy'] })} />)
  const rules = (await screen.findByRole('heading', { name: 'The nine rules' })).closest('section')!.textContent
  for (const limit of ['22', '61', '₹26,000', '45%', 'At most 2', 'Reject at 5 or more', '18 completed months', '₹60,000 to ₹9,00,000', '11 times', '9%']) expect(rules).toContain(limit)
  expect(screen.getByText('demo-9')).toBeTruthy()
})

test('a failed run says why and can be tried again', async () => {
  view.application.status = 'failed'; view.assessment = null; view.facts = []
  view.run = { ...view.run!, status: 'failed', error_message: 'The model\'s usage limit is reached.' }
  open()
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('usage limit')
  view = { ...view, application: { ...view.application, status: 'processing' }, run: { ...view.run!, status: 'running', step: 'reading_documents' } }
  fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
  expect((await screen.findByText('Reading the documents')).closest('li')!.getAttribute('aria-current')).toBe('step')
  expect(bodies('POST /applications/a1/process')).toHaveLength(1)
})

test('a switch to the backup model is shown while it reads', async () => {
  view = { ...view, application: { ...view.application, status: 'processing' }, run: { ...view.run!, status: 'running', step: 'reading_documents', backup_model: 'gemini-m' } }
  open()
  expect((await screen.findByText(/so gemini-m is standing in/)).getAttribute('role')).toBe('status')
})

test('outdated results say so and cannot be corrected', async () => {
  view.assessment!.is_current = false; view.application.status = 'draft'
  open('facts')
  expect(await screen.findByText(/have changed since these results/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: /^Correct / })).toBeNull()
})

test('uploads need the synthetic confirmation, and a refusal names the file', async () => {
  answer['POST /applications/a1/documents'] = () => ({ status: 422, body: { error: { code: 'invalid_document', message: 'The PDF has no selectable text.' } } })
  open('documents')
  const input = await screen.findByLabelText('Add salary slips') as HTMLInputElement
  expect(input.disabled).toBe(true)
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.change(input, { target: { files: [new File(['x'], 'scan.pdf', { type: 'application/pdf' })] } })
  expect((await screen.findByRole('alert')).textContent).toContain('scan.pdf: The PDF has no selectable text.')
  expect((bodies('POST /applications/a1/documents')[0] as FormData).get('synthetic_confirmed')).toBe('true')
})

test('the form explains each problem', () => {
  const good: Values = { name: 'A', date_of_birth: '1990-01-01', employer: 'B', application_date: '2027-01-04', requested_amount: '3,00,000', tenure_months: '36', has_emis: 'none', emis: '' }
  const policy = { min_tenure_months: 12, max_tenure_months: 60 } as never
  expect(problems(good, policy)).toEqual({})
  const wrong: [Partial<Values>, keyof Values][] = [[{ name: ' ' }, 'name'], [{ date_of_birth: '2027-01-04' }, 'date_of_birth'], [{ requested_amount: '0' }, 'requested_amount'], [{ requested_amount: '1.234' }, 'requested_amount'],
    [{ tenure_months: '61' }, 'tenure_months'], [{ tenure_months: '12.5' }, 'tenure_months'], [{ has_emis: '' }, 'has_emis'], [{ has_emis: 'some' }, 'emis'], [{ has_emis: 'some', emis: '8000\nabc' }, 'emis']]
  for (const [change, key] of wrong) expect(Object.keys(problems({ ...good, ...change }, policy))).toEqual([key])
})

test('the document months are the complete ones before the application date', () => {
  expect(documentWindow('2027-01-04')).toEqual({ months: ['October 2026', 'November 2026', 'December 2026'], from: '1 Oct 2026', to: '31 Dec 2026' })
  expect(documentWindow('2028-03-31')?.to).toBe('29 Feb 2028')
  expect(documentWindow('')).toBeNull()
})
