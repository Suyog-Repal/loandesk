import { Link } from 'react-router'
import type { ActivityItem } from '../lib/api'
import { describe, grouped } from '../lib/events'
import { timeAgo } from '../lib/format'
import { useApi } from '../lib/useApi'
import { ErrorState, Skeleton } from './ui/States'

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
