import { Link } from 'react-router'
import { ActivityFeed } from '../components/ActivityFeed'
import { ApplicationRows } from '../components/ApplicationRows'
import { Findings } from '../components/Findings'
import { Register } from '../components/Register'
import { SamplePicker } from '../components/Samples'
import { ErrorState, Skeleton, SkeletonFigures } from '../components/ui/States'
import { ButtonLink } from '../components/ui/Button'
import type { ApplicationList, Policy } from '../lib/api'
import { plural } from '../lib/format'
import { whileProcessing } from '../lib/stages'
import { useApi, useTitle } from '../lib/useApi'

function headline({ counts }: ApplicationList) {
  if (counts.assessed) return `${plural(counts.assessed, 'file is', 'files are')} ready to decide`
  if (counts.failed) return `${plural(counts.failed, 'file')} could not be processed`
  if (counts.processing) return `${plural(counts.processing, 'file is', 'files are')} being processed`
  if (counts.draft) return `${plural(counts.draft, 'file has', 'files have')} not been processed`
  return 'Every file has a decision'
}

function Welcome() {
  return <div className="grid gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.15fr]">
    <section><h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">No applications yet</h1>
      <p className="mt-3 max-w-prose text-soft">LoanDesk reads salary slips and a bank statement, checks them against a synthetic lending policy and drafts a decision note. You make the decision.</p>
      <p className="mt-3 max-w-prose text-soft">The quickest way to see it work is to open a sample applicant. To enter your own, start a new application.</p>
      <ButtonLink to="/applications/new" className="mt-6">New application</ButtonLink></section>
    <section aria-labelledby="samples"><h2 id="samples" className="mb-3 text-lg font-semibold">Sample applicants</h2><SamplePicker /></section>
  </div>
}

export function Dashboard() {
  useTitle('Dashboard')
  const { data, error, reload } = useApi<ApplicationList>('/applications', whileProcessing)
  const policy = useApi<Policy>('/policy').data
  const limit = policy && String(Number(policy.max_foir_percent))
  if (!data) return error ? <><h1 className="mb-5 text-3xl font-semibold tracking-tight">Dashboard</h1><ErrorState onRetry={reload}>{error}</ErrorState></>
    : <div className="space-y-12"><SkeletonFigures label="Loading applications" /><Skeleton rows={4} label="Loading recent applications" /></div>
  if (data.items.length === 0) return <Welcome />
  const next = (['assessed', 'failed', 'processing', 'draft'] as const).find(s => data.counts[s])
  return <div className="space-y-12">
    {error && <ErrorState onRetry={reload}>These figures may be out of date. {error}</ErrorState>}
    <div><div className="mb-8 flex flex-wrap items-end justify-between gap-x-8 gap-y-4"><div><h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">{headline(data)}</h1>
      <p className="mt-2 max-w-prose text-soft">Suggestions come from the <Link to="/policy" className="underline decoration-line underline-offset-4 hover:text-plum hover:decoration-plum">synthetic policy{policy && ` ${policy.version}`}</Link>. You make each decision.</p></div>
      {next && <ButtonLink to={`/applications?stage=${next}`} variant="outline">{next === 'assessed' ? 'Start reviewing' : 'Show files'}</ButtonLink>}</div>
      <Register items={data.items} /></div>
    <div className="grid gap-x-14 gap-y-12 xl:grid-cols-[minmax(0,2.1fr)_minmax(0,1fr)]">
      <section aria-labelledby="recent"><div className="mb-3 flex items-baseline justify-between gap-4"><h2 id="recent" className="text-lg font-semibold">Recent applications</h2>
        {data.items.length > 6 && <Link to="/applications" className="text-sm font-semibold text-plum underline-offset-4 hover:underline">View all {data.items.length}</Link>}</div>
        <ApplicationRows items={data.items.slice(0, 6)} limit={limit} /></section>
      <section aria-labelledby="activity"><h2 id="activity" className="mb-3 text-lg font-semibold">Recent activity</h2>
        <ActivityFeed version={data.items.map(a => a.status[0]).join('')} /></section>
    </div>
    <Findings items={data.items} limit={limit} />
  </div>
}
