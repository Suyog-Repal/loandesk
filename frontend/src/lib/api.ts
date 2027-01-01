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

export interface ActivityItem {
  id: string
  application_id: string
  applicant: string
  actor: 'officer' | 'system'
  action: string
  details: Record<string, unknown>
  created_at: string
}
export interface Sample { id: string; name: string; employer: string; requested_amount: string; tenure_months: number; purpose: string }
export interface Policy { version: string; max_foir_percent: string; min_tenure_months: number; max_tenure_months: number }
export interface DocumentItem { id: string; type: DocumentType; filename: string; size: number; page_count: number }

export interface ApplicationDetail {
  application: Omit<ApplicationSummary, 'recommendation' | 'outcome' | 'foir_percent' | 'open_rules'> & { date_of_birth: string; declared_emis: string[] | null }
  documents: DocumentItem[]
  run: { status: string; step: 'reading_documents' | 'drafting_note' | null; error_message: string | null } | null
  assessment: {
    is_current: boolean
    policy_version: string
    recommendation: Outcome
    calculations: Record<string, string | null>
    rules: { rule_id: string; name: string; result: RuleResult; explanation: string }[]
    draft_note: string
  } | null
  decision: { outcome: Outcome } | null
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

// One workspace request for the whole page, however many parts of it ask for data at once.
let session: Promise<unknown> | null = null
function startSession() {
  session ??= send('/session', { method: 'POST' }).catch(error => { session = null; throw error })
  return session
}

/** Every call waits for the anonymous workspace, and asks for a new one if it has expired. */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const used = startSession()
  await used
  try {
    return await send(path, init) as T
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== 'no_session') throw error
    if (session === used) session = null
    await startSession()
    return await send(path, init) as T
  }
}

export const post = <T>(path: string, body?: unknown) => api<T>(path, {
  method: 'POST', ...(body instanceof FormData ? { body } : body !== undefined && { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
})
