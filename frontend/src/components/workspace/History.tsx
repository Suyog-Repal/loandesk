import type { AuditItem, FactKey } from '../../lib/api'
import { describe, grouped } from '../../lib/events'
import { factValue } from '../../lib/facts'
import { time } from '../../lib/format'
import { useApi } from '../../lib/useApi'
import { ErrorState, Skeleton } from '../ui/States'
import { SectionHead } from './Origin'

const text = (value: unknown) => typeof value === 'string' ? value : null
const fields: Record<string, string> = { name: 'name', date_of_birth: 'date of birth', employer: 'employer', application_date: 'application date', requested_amount: 'amount', tenure_months: 'tenure', declared_emis: 'existing EMIs' }

function detail({ action, details: d }: AuditItem) {
  if (action === 'fact_corrected') return `${factValue(d.key as FactKey, text(d.original))} changed to ${factValue(d.key as FactKey, text(d.value))}. Reason: ${d.reason}`
  if (action === 'fact_confirmed') return `${factValue(d.key as FactKey, text(d.value))}. Reason: ${d.reason}`
  if (action === 'application_updated' && Array.isArray(d.fields)) return `Changed: ${d.fields.map(f => fields[f] ?? f).join(', ')}.`
  if (action === 'application_created' && d.sample) return `From sample ${d.sample}.`
  if (action === 'processing_completed' && d.model) return `Documents read by ${d.model}.`
  if (action === 'processing_failed') return `Cause: ${String(d.code).replaceAll('_', ' ')}.`
  return text(d.override_reason)
}

/** version changes whenever the file does, which brings the history up to date. */
export function History({ id, version }: { id: string; version: string }) {
  const { data, error, reload } = useApi<AuditItem[]>(`/applications/${id}/audit?v=${version}`)
  return <section><SectionHead title="Audit history">Newest first. Entries cannot be edited. There are no accounts yet, so an officer is whoever holds this workspace.</SectionHead>
    {error && !data ? <ErrorState onRetry={reload}>{error}</ErrorState> : !data ? <Skeleton rows={5} label="Loading the history" />
      : <ol className="divide-y divide-line border-y border-line text-sm">{grouped([...data].reverse()).map(({ item, count }) => { const more = detail(item)
        return <li key={item.id} className="grid gap-x-6 gap-y-0.5 py-3 sm:grid-cols-[9.5rem_minmax(0,1fr)_auto]"><time dateTime={item.created_at} className="text-soft">{time(item.created_at)}</time>
          <div><p className="font-semibold">{describe(item, count)}</p>{more && <p className="wrap-anywhere text-soft">{more}</p>}</div><span className="text-soft">{item.actor === 'system' ? 'System' : 'Officer'}</span></li> })}</ol>}
  </section>
}
