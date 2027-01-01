import { leave } from './leave'

export type Status = 'draft' | 'processing' | 'assessed' | 'failed' | 'decided'
export type Outcome = 'APPROVE' | 'REFER' | 'REJECT'
export type RuleResult = 'PASS' | 'NOT_EVALUATED' | 'REFER' | 'REJECT'
export type DocumentType = 'salary_slip' | 'bank_statement'

/** Amounts arrive as text, because JSON numbers lose precision. */
export interface ApplicationSummary {
  id: string
  name: string
  employer: string
  requested_amount: string
  tenure_months: number
  application_date: string
  status: Status
  recommendation: Outcome | null
  outcome: Outcome | null
  foir_percent: string | null
  open_rules: { rule_id: string; name: string; result: RuleResult }[]
  created_at: string
}
export interface ApplicationList { items: ApplicationSummary[]; counts: Partial<Record<Status, number>> }

export interface AuditItem {
  id: string
  actor: 'officer' | 'system'
  action: string
  details: Record<string, unknown>
  created_at: string
}
export interface ActivityItem extends AuditItem { application_id: string; applicant: string }
export interface Sample { id: string; name: string; employer: string; requested_amount: string; tenure_months: number; purpose: string }
/** Amounts and percentages are text. */
export interface Policy {
  version: string
  notice: string
  annual_rate_percent: string
  min_tenure_months: number
  max_tenure_months: number
  statement_months: number
  min_age: number
  max_age_at_maturity: number
  min_monthly_income: string
  max_foir_percent: string
  max_bounces: number
  reject_bounces: number
  min_balance_in_emis: string
  min_employment_months: number
  min_loan_amount: string
  max_loan_amount: string
  max_income_multiple: string
  max_salary_difference_percent: string
  loan_amount_step: string
  emi_match_tolerance: string
}
export interface DocumentItem { id: string; type: DocumentType; filename: string; size: number; page_count: number }

/** box is x0, y0, x1, y1 in PDF points. */
export interface Evidence { document: string; page: number; quote: string; box: [number, number, number, number] }
export type FactKey = 'net_monthly_income' | 'existing_emis' | 'average_balance' | 'bounce_count' | 'employment_months'
/** value is the one in use. extracted_value is what was read, and never changes. */
export interface Fact {
  key: FactKey
  value: string | null
  status: 'verified' | 'officer_confirmed' | 'unverified' | 'missing'
  extracted_value: string | null
  reason: string | null
  evidence: Evidence[]
  correction: { corrected_value: string; original_value: string | null; reason: string; created_at: string } | null
  differences: { message: string; settled: boolean }[]
  needs_confirmation: boolean
}
/** threshold and actual are null in results stored before they were added. */
export interface Rule { rule_id: string; name: string; result: RuleResult; threshold: string | null; actual: string | null; explanation: string }
export type Calculation = 'proposed_emi' | 'net_monthly_income' | 'foir_percent' | 'affordable_amount' | 'eligible_amount'
/** One answer from a model. seconds is for the provider that answered; fallback_reason says why the first one did not. */
export interface ModelCall { stage: 'salary_slip' | 'bank_statement' | 'note'; provider: string; model: string; seconds: number; prompt_tokens: number; completion_tokens: number; fallback_reason: string | null }
export interface Assessment {
  id: string
  is_current: boolean
  policy_version: string
  recommendation: Outcome
  calculations: Record<Calculation, string | null>
  rules: Rule[]
  observations: string[]
  problems: { document: string; message: string }[]
  instruction_evidence: Evidence[]
  draft_note: string
  note_source: 'model' | 'template'
  note_fallback_reason: string | null
  provider: string
  model: string
  model_calls: ModelCall[]
  created_at: string
}
export interface Applicant {
  name: string
  date_of_birth: string
  employer: string
  application_date: string
  requested_amount: string
  tenure_months: number
  declared_emis: string[] | null
}
export interface ApplicationDetail {
  application: Applicant & { id: string; status: Status; created_at: string }
  documents: DocumentItem[]
  run: { id: string; status: string; step: 'reading_documents' | 'drafting_note' | null; backup_model: string | null; attempt: number; error_message: string | null; created_at: string; finished_at: string | null } | null
  facts: Fact[]
  assessment: Assessment | null
  officer_note: { text: string; is_current: boolean } | null
  decision: { assessment_id: string; outcome: Outcome; final_note: string; override_reason: string | null; created_at: string } | null
}

/** google_client_id is null when sign-in is not set up. applications counts what the workspace held when the page loaded. */
export interface Session {
  created: boolean
  expires_after_days: number
  applications: number
  user: { name: string; email: string; created_at: string } | null
  google_client_id: string | null
}

export class ApiError extends Error {
  constructor(readonly code: string, message: string) { super(message) }
}

async function send(path: string, init?: RequestInit): Promise<unknown> {
  let response: Response
  try {
    response = await fetch('/api' + path, init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('offline', 'LoanDesk could not reach its server. Check your connection and try again.')
  }
  if (response.status === 204) return undefined
  const body = await response.json().catch(() => null)
  if (response.ok && body !== null) return body
  const detail = body?.error
  throw new ApiError(detail?.code ?? 'unavailable', detail?.message ?? 'The server is not responding. It may be starting up, which can take a minute.')
}

// One session request for the whole page, however many parts of it ask for data at once.
let session: Promise<Session> | null = null
export function getSession() {
  session ??= (send('/session', { method: 'POST' }) as Promise<Session>).catch(error => { session = null; throw error })
  return session
}

let ended = false
/** An officer whose sign-in ended must not carry on as a guest. Something being saved stays on screen, with the reason. */
function signedOut(init?: RequestInit): never {
  ended = true
  if (!init?.method) leave('/sign-in?ended')
  throw new ApiError('signed_out', 'Your sign-in has ended, so this was not saved. Copy anything you need, then reload the page and sign in again.')
}

/** Every call waits for the session. A guest whose workspace has expired gets a new one. */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (ended) signedOut(init)
  const used = getSession()
  let who: Session | undefined
  try {
    who = await used
    return await send(path, init) as T
  } catch (error) {
    const code = error instanceof ApiError && error.code
    if (code === 'signed_out' || (code === 'no_session' && who?.user)) signedOut(init)
    if (code !== 'no_session') throw error
    if (session === used) session = null
    await getSession()
    return await send(path, init) as T
  }
}

export function sendBody<T>(method: 'POST' | 'PUT' | 'PATCH', path: string, body?: unknown) {
  return api<T>(path, {
    method, ...(body instanceof FormData ? { body } : body !== undefined && { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
  })
}
export const post = <T>(path: string, body?: unknown) => sendBody<T>('POST', path, body)
