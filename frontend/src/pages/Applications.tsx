import { useState } from 'react'
import { Search } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { ApplicationRows } from '../components/ApplicationRows'
import { DeleteApplication } from '../components/DeleteApplication'
import { Button } from '../components/ui/Button'
import { control, Select } from '../components/ui/Field'
import { ErrorState, EmptyState, Skeleton } from '../components/ui/States'
import type { ApplicationList, ApplicationSummary, Policy } from '../lib/api'
import { plural } from '../lib/format'
import { arrange, filters, isFilter, isSort, matches, sorts } from '../lib/queue'
import { whileProcessing } from '../lib/stages'
import { useApi, useTitle } from '../lib/useApi'

export function Applications() {
  useTitle('Applications')
  // The view is kept in the address, so that going back from a file returns to the same list.
  const [params, setParams] = useSearchParams(), search = params.get('q') ?? '', stage = params.get('stage'), order = params.get('sort')
  const filter = isFilter(stage) ? stage : null, sort = isSort(order) ? order : 'newest'
  const { data, error, reload } = useApi<ApplicationList>('/applications', whileProcessing)
  const policy = useApi<Policy>('/policy').data
  const [deleting, setDeleting] = useState<ApplicationSummary>()
  const set = (key: string, value: string) => setParams(old => { if (value) old.set(key, value); else old.delete(key); return old }, { replace: true })
  const items = data && arrange(data.items, search, filter, sort)

  return <>
    <h1 className="text-3xl font-semibold tracking-tight">Applications</h1>
    <div className="mt-6 mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_14rem_12rem]">
      <div className="sm:max-lg:col-span-2"><label htmlFor="search" className="mb-1.5 block text-sm font-semibold">Search</label>
        <div className="relative"><Search size={16} className="pointer-events-none absolute top-3.5 left-3 text-soft" aria-hidden />
          <input id="search" type="search" value={search} onChange={e => set('q', e.target.value)} placeholder="Applicant or employer" className={control + 'h-11 pl-9!'} /></div></div>
      <Select label="Status" value={filter ?? ''} onChange={e => set('stage', e.target.value)}>
        <option value="">All{data && ` (${data.items.length})`}</option>
        {filters.map(f => <option key={f.value} value={f.value}>{f.label}{data && ` (${data.items.filter(a => matches(a, f.value)).length})`}</option>)}</Select>
      <Select label="Sort by" value={sort} onChange={e => set('sort', e.target.value === 'newest' ? '' : e.target.value)}>
        {Object.entries(sorts).map(([value, { label }]) => <option key={value} value={value}>{label}</option>)}</Select>
    </div>
    {error && <div className="mb-5"><ErrorState onRetry={reload}>{error}</ErrorState></div>}
    {items ? <>
      <p role="status" className="mb-4 text-sm text-soft">{data.items.length > 0 && (items.length === data.items.length ? plural(items.length, 'application') : `${items.length} of ${plural(data.items.length, 'application')}`)}</p>
      {items.length ? <ApplicationRows items={items} limit={policy && String(Number(policy.max_foir_percent))} onDelete={setDeleting} />
        : data.items.length ? <EmptyState title="No applications match"><Button variant="outline" className="mt-3" onClick={() => setParams({}, { replace: true })}>Clear search and filter</Button></EmptyState>
          : <EmptyState title="No applications yet">Start a new application, or try a sample applicant from the top of the page.</EmptyState>}
    </> : !error && <Skeleton rows={6} label="Loading applications" />}
    {deleting && <DeleteApplication id={deleting.id} name={deleting.name} onClose={() => setDeleting(undefined)} onDeleted={() => { setDeleting(undefined); reload() }} />}
  </>
}
