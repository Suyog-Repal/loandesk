import type { ApplicationSummary } from './api'
import { stageNames, stageOf, stages, type Stage } from './stages'

/** The dashboard's stages, and the three kinds of file that are pending. */
type Waiting = 'draft' | 'assessed' | 'failed'
export type Filter = Stage | Waiting
const waiting: Record<Waiting, string> = { draft: 'Not processed', assessed: 'Ready to decide', failed: 'Processing failed' }

export const filters: { value: Filter; label: string }[] = stageNames.flatMap<{ value: Filter; label: string }>(s => s === 'pending'
  ? [{ value: s, label: 'All pending' }, ...(Object.keys(waiting) as Waiting[]).map(w => ({ value: w, label: waiting[w] }))]
  : [{ value: s, label: stages[s].label }])
export const isFilter = (value: string | null): value is Filter => filters.some(f => f.value === value)
export const matches = (a: ApplicationSummary, filter: Filter | null) => !filter || (filter in waiting ? a.status === filter : stageOf(a) === filter)

const number = (value: string | null) => value === null ? null : Number(value)
/** Files without the figure go last, whichever way the list runs. */
const by = (figure: (a: ApplicationSummary) => number | null) => (a: ApplicationSummary, b: ApplicationSummary) => {
  const x = figure(a), y = figure(b)
  return x === null || y === null ? Number(x === null) - Number(y === null) : y - x
}
export const sorts = {
  newest: { label: 'Newest first', compare: (a, b) => b.created_at.localeCompare(a.created_at) },
  oldest: { label: 'Oldest first', compare: (a, b) => a.created_at.localeCompare(b.created_at) },
  name: { label: 'Applicant, A to Z', compare: (a, b) => a.name.localeCompare(b.name) },
  amount: { label: 'Largest amount', compare: by(a => number(a.requested_amount)) },
  foir: { label: 'Highest FOIR', compare: by(a => number(a.foir_percent)) },
} satisfies Record<string, { label: string; compare: (a: ApplicationSummary, b: ApplicationSummary) => number }>
export type Sort = keyof typeof sorts
export const isSort = (value: string | null): value is Sort => value !== null && Object.hasOwn(sorts, value)

export function arrange(items: ApplicationSummary[], search: string, filter: Filter | null, sort: Sort) {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean)
  return items.filter(a => matches(a, filter) && words.every(w => `${a.name} ${a.employer}`.toLowerCase().includes(w))).sort(sorts[sort].compare)
}
