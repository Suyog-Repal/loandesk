import { Trash2 } from 'lucide-react'
import { Link } from 'react-router'
import type { ApplicationSummary } from '../lib/api'
import { inr, plural } from '../lib/format'
import { FoirTrack } from './ui/FoirTrack'
import { RecommendationMark, StatusMark } from './ui/Marks'

// Columns follow the width of the list itself, so it also fits beside another column.
const columns = '@2xl:grid-cols-[minmax(0,1.2fr)_6.5rem_6.5rem_minmax(0,1.5fr)] @2xl:items-center @2xl:gap-x-6'

function Suggestion({ item }: { item: ApplicationSummary }) {
  if (!item.recommendation || item.status !== 'assessed') return null
  const open = item.open_rules
  return <span className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-sm text-soft">
    <span>Suggests</span><RecommendationMark value={item.recommendation} />
    {open[0] && <span>{open.length > 1 ? plural(open.length, 'open rule') : open[0].name}</span>}
  </span>
}

export function ApplicationRows({ items, limit, onDelete }: { items: ApplicationSummary[]; limit?: string; onDelete?: (item: ApplicationSummary) => void }) {
  return <div className="@container">
    <div aria-hidden className={'hidden border-b border-line pb-2 text-[0.8125rem] font-medium text-soft @2xl:grid ' + columns + (onDelete ? ' pr-13' : '')}>
      <span>Applicant</span><span className="text-right">Requested</span><span>FOIR</span><span>Status</span></div>
    <ul className="divide-y divide-line border-b border-line @max-2xl:border-t">{items.map(a => <li key={a.id} className="flex items-center gap-3">
      <Link to={`/applications/${a.id}`} className={'-mx-3 grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2.5 rounded-md px-3 py-3.5 transition-colors hover:bg-paper ' + columns}>
        <span className="min-w-0"><span className="block truncate font-semibold">{a.name}</span><span className="block truncate text-sm text-soft">{a.employer}</span></span>
        <span className="text-right tabular-nums"><span className="block font-semibold">{inr(a.requested_amount)}</span><span className="block text-sm text-soft">{a.tenure_months} months</span></span>
        <span className="order-last w-24 @2xl:order-none @2xl:w-auto">{a.foir_percent !== null || a.recommendation ? <><span className="block text-sm text-soft @2xl:sr-only">FOIR </span>
          <FoirTrack value={a.foir_percent} limit={limit} over={a.open_rules.some(r => r.rule_id === 'R3')} /></> : <span aria-hidden className="text-sm text-soft @max-2xl:hidden">Not yet</span>}</span>
        <span className="min-w-0 text-sm"><StatusMark status={a.status} outcome={a.outcome} /><Suggestion item={a} /></span>
      </Link>
      {onDelete && <button type="button" aria-label={`Delete ${a.name}`} onClick={() => onDelete(a)} className="grid size-10 shrink-0 place-items-center rounded-md text-soft transition-colors hover:bg-ink/5 hover:text-reject"><Trash2 size={16} aria-hidden /></button>}</li>)}</ul>
  </div>
}
