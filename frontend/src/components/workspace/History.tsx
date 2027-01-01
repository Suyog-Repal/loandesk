import { ArrowRight, CircleAlert, FileMinus, FilePlus, FilePen, Gavel, LogIn, NotebookPen, PencilLine, Play, Scale, UserPen } from 'lucide-react'
import type { AuditItem, FactKey, Outcome } from '../../lib/api'
import { describe, grouped } from '../../lib/events'
import { factValue } from '../../lib/facts'
import { clockTime, date } from '../../lib/format'
import { useApi } from '../../lib/useApi'
import { DecisionMark, RecommendationMark } from '../ui/Marks'
import { ErrorState, Skeleton } from '../ui/States'
import { SectionHead } from './Origin'

const text = (value: unknown) => typeof value === 'string' ? value : null
const outcome = (value: unknown) => value === 'APPROVE' || value === 'REFER' || value === 'REJECT' ? value as Outcome : null
const fields: Record<string, string> = { name: 'name', date_of_birth: 'date of birth', employer: 'employer', application_date: 'application date', requested_amount: 'amount', tenure_months: 'tenure', declared_emis: 'existing EMIs' }
const icons: Record<string, typeof Play> = {
  application_created: FilePen, application_updated: UserPen, document_added: FilePlus, document_removed: FileMinus, processing_started: Play, processing_completed: Scale,
  processing_failed: CircleAlert, fact_corrected: PencilLine, fact_confirmed: PencilLine, note_saved: NotebookPen, moved_to_account: LogIn, decision_recorded: Gavel,
}

/** previous is what the policy suggested before this event, so a reassessment can show what it changed. */
function Detail({ item: { action, details: d }, previous }: { item: AuditItem; previous: Outcome | null }) {
  const now = outcome(d.recommendation)
  if (action === 'fact_corrected' || action === 'fact_confirmed') {
    const value = (v: unknown) => factValue(d.key as FactKey, text(v))
    return <><p>{action === 'fact_corrected' ? <><span className="line-through decoration-soft/60">{value(d.original)}</span><span className="sr-only"> changed to </span><ArrowRight size={14} className="mx-1.5 inline" aria-hidden /><strong className="font-semibold text-ink">{value(d.value)}</strong></> : value(d.value)}</p>
      <p>Reason: {text(d.reason)}</p>
      {now && <p className="mt-1 flex flex-wrap items-center gap-x-1.5">Policy checked again: {previous && previous !== now ? <><RecommendationMark value={previous} /><span className="sr-only">became</span><ArrowRight size={14} aria-hidden /><RecommendationMark value={now} /></> : <><span>still</span><RecommendationMark value={now} /></>}</p>}</>
  }
  if (action === 'decision_recorded') {
    const made = outcome(d.outcome)
    return <><p className="flex flex-wrap items-center gap-x-2">{made && <DecisionMark value={made} />}{now && <span className="inline-flex flex-wrap items-center gap-x-1.5">{made === now ? 'as the system suggested' : <>overriding the system, which suggested <RecommendationMark value={now} /></>}</span>}</p>
      {text(d.override_reason) && <p>Reason: {text(d.override_reason)}</p>}</>
  }
  const line = action === 'application_updated' && Array.isArray(d.fields) ? `Changed: ${d.fields.map(f => fields[f] ?? f).join(', ')}. Earlier results no longer apply.`
    : action === 'moved_to_account' ? 'Everything before this was done as a guest.'
    : action === 'document_removed' ? 'Earlier results no longer apply.' : action === 'application_created' && d.sample ? `From sample ${d.sample}.`
      : action === 'processing_completed' && d.model ? `Documents read by ${d.model}.${d.fallback_reason ? ` A backup model stepped in. Cause: ${d.fallback_reason}.` : ''}` : action === 'processing_failed' ? `Cause: ${String(d.code).replaceAll('_', ' ')}.` : null
  return line && <p>{line}</p>
}

/** version changes whenever the file does, which brings the history up to date. */
export function History({ id, version }: { id: string; version: string }) {
  const { data, error, reload } = useApi<AuditItem[]>(`/applications/${id}/audit?v=${version}`)
  // Oldest first here, to know what the policy suggested before each event.
  const before = new Map<string, Outcome | null>()
  let last: Outcome | null = null
  for (const item of data ?? []) { before.set(item.id, last); last = outcome(item.details.recommendation) ?? last }
  const days: { day: string; entries: ReturnType<typeof grouped<AuditItem>> }[] = []
  for (const entry of grouped([...data ?? []].reverse())) {
    const day = date(entry.item.created_at)
    if (days.at(-1)?.day === day) days.at(-1)!.entries.push(entry); else days.push({ day, entries: [entry] })
  }
  return <section><SectionHead title="Audit history">Newest first. Entries cannot be edited. The officer is the owner of the account, or whoever used this browser as a guest.</SectionHead>
    {error && !data ? <ErrorState onRetry={reload}>{error}</ErrorState> : !data ? <Skeleton rows={5} label="Loading the history" />
      : days.map(({ day, entries }) => <section key={day} aria-label={day} className="mb-8"><h3 className="mb-2 text-sm font-semibold">{day}</h3>
        <ol className="divide-y divide-line border-y border-line text-sm">{entries.map(({ item, count }) => { const Icon = icons[item.action] ?? FilePen, final = item.action === 'decision_recorded'
          return <li key={item.id} className={'grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-4 gap-y-0.5 py-3.5 sm:grid-cols-[1.25rem_minmax(0,1fr)_5rem_7rem] ' + (final ? '-mx-3 bg-tint/60 px-3' : '')}>
            <Icon size={18} className={final || item.action.startsWith('fact_') ? 'text-plum' : item.action === 'processing_failed' ? 'text-reject' : 'text-soft'} aria-hidden />
            <div className="wrap-anywhere text-soft"><h4 className="font-semibold text-ink">{final ? 'Final decision' : describe(item, count)}</h4><Detail item={item} previous={before.get(item.id) ?? null} /></div>
            <span className="text-soft max-sm:col-start-2">{item.actor === 'system' ? 'System' : 'Officer'}</span><time dateTime={item.created_at} className="text-soft tabular-nums max-sm:col-start-2 sm:text-right">{clockTime(item.created_at)}</time></li> })}</ol></section>)}
  </section>
}
