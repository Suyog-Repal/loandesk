import { Link } from 'react-router'
import type { ActivityItem } from '../lib/api'
import { plural, timeAgo } from '../lib/format'
import { useApi } from '../lib/useApi'
import { ErrorState, Skeleton } from './ui/States'

const word: Record<string, string> = { APPROVE: 'approval', REFER: 'referral', REJECT: 'rejection' }
const done: Record<string, string> = { APPROVE: 'Approved', REFER: 'Referred', REJECT: 'Rejected' }

function describe({ action, details }: ActivityItem, count: number) {
  const fact = String(details.key ?? 'fact').replaceAll('_', ' ')
  switch (action) {
    case 'application_created': return 'Application created'
    case 'application_updated': return 'Applicant details changed'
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
export function grouped(items: ActivityItem[]) {
  const groups: { item: ActivityItem; count: number }[] = []
  for (const item of items) {
    const last = groups.at(-1)
    if (last && last.item.action === item.action && last.item.application_id === item.application_id && item.action.startsWith('document_')) last.count++
    else groups.push({ item, count: 1 })
  }
  return groups
}

/** version changes when the applications do, which brings the feed up to date. */
export function ActivityFeed({ version }: { version: string }) {
  const { data, error, reload } = useApi<{ items: ActivityItem[] }>(`/activity?limit=50&v=${version}`)
  if (error && !data) return <ErrorState onRetry={reload}>{error}</ErrorState>
  if (!data) return <Skeleton rows={4} label="Loading activity" />
  return <ul className="divide-y divide-line border-y border-line">{grouped(data.items).slice(0, 7).map(({ item, count }) => <li key={item.id}>
    <Link to={`/applications/${item.application_id}`} className="group flex items-baseline justify-between gap-4 py-3 text-sm">
      <span className="min-w-0"><span className="block font-semibold group-hover:text-plum">{describe(item, count)}</span><span className="block truncate text-soft">{item.applicant}</span></span>
      <time dateTime={item.created_at} className="shrink-0 text-soft">{timeAgo(item.created_at)}</time></Link></li>)}</ul>
}
