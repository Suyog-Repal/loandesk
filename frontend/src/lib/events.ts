import type { AuditItem, FactKey } from './api'
import { factNames } from './facts'
import { plural } from './format'

export const word: Record<string, string> = { APPROVE: 'approval', REFER: 'referral', REJECT: 'rejection' }
const done: Record<string, string> = { APPROVE: 'Approved', REFER: 'Referred', REJECT: 'Rejected' }

export function describe({ action, details }: AuditItem, count: number) {
  const fact = (factNames[details.key as FactKey] ?? 'fact').toLowerCase().replace('emis', 'EMIs')
  switch (action) {
    case 'application_created': return 'Application created'
    case 'application_updated': return 'Applicant details changed'
    case 'moved_to_account': return 'Moved into an account'
    case 'document_added': return plural(count, 'document') + ' added'
    case 'document_removed': return plural(count, 'document') + ' removed'
    case 'processing_started': return 'Processing started'
    case 'processing_completed': return `Policy suggests ${word[String(details.recommendation)] ?? 'a review'}`
    case 'processing_failed': return 'Processing failed'
    case 'fact_corrected': return `Corrected ${fact}`
    case 'fact_confirmed': return `Confirmed ${fact}`
    case 'note_saved': return 'Note saved'
    case 'decision_recorded': return `${done[String(details.outcome)] ?? 'Decided'} by the officer`
    default: return action.replaceAll('_', ' ')
  }
}

/** Repeats of one action on one application become a single line. */
export function grouped<T extends AuditItem & { application_id?: string }>(items: T[]) {
  const groups: { item: T; count: number }[] = []
  for (const item of items) {
    const last = groups.at(-1)
    if (last && last.item.action === item.action && last.item.application_id === item.application_id && item.action.startsWith('document_')) last.count++
    else groups.push({ item, count: 1 })
  }
  return groups
}
