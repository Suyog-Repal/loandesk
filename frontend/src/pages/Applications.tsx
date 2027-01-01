import { useSearchParams } from 'react-router'
import { ApplicationRows } from '../components/ApplicationRows'
import { ErrorState, EmptyState, Skeleton } from '../components/ui/States'
import type { ApplicationList, Policy } from '../lib/api'
import { isStage, stageNames, stageOf, stages, whileProcessing } from '../lib/stages'
import { useApi, useTitle } from '../lib/useApi'

export function Applications() {
  useTitle('Applications')
  const [params, setParams] = useSearchParams(), asked = params.get('stage'), stage = isStage(asked) ? asked : null
  const { data, error, reload } = useApi<ApplicationList>('/applications', whileProcessing)
  const policy = useApi<Policy>('/policy').data
  const count = (s: typeof stage) => data?.items.filter(a => !s || stageOf(a) === s).length
  const items = data?.items.filter(a => !stage || stageOf(a) === stage)
  return <>
    <h1 className="text-3xl font-semibold tracking-tight">Applications</h1>
    <div role="group" aria-label="Filter by stage" className="-mx-4 mt-6 mb-6 flex gap-1 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0">{[null, ...stageNames].map(s =>
      <button key={s ?? 'all'} type="button" aria-pressed={stage === s} onClick={() => setParams(s ? { stage: s } : {}, { replace: true })}
        className={'-mb-px h-11 shrink-0 border-b-2 px-3 text-sm font-semibold transition-colors ' + (stage === s ? 'border-plum text-plum' : 'border-transparent text-soft hover:text-ink')}>
        {s ? stages[s].label : 'All'}{data && <span className="ml-1.5 font-normal tabular-nums">{count(s)}</span>}</button>)}</div>
    {error && <div className="mb-5"><ErrorState onRetry={reload}>{error}</ErrorState></div>}
    {items ? items.length ? <ApplicationRows items={items} limit={policy && String(Number(policy.max_foir_percent))} />
      : <EmptyState title={stage ? `No ${stages[stage].label.toLowerCase()} applications` : 'No applications yet'}>{!stage && 'Start a new application, or try a sample applicant from the top of the page.'}</EmptyState>
      : !error && <Skeleton rows={6} label="Loading applications" />}
  </>
}
