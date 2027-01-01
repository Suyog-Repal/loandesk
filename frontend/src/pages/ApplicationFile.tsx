import { useState } from 'react'
import { PencilLine, Trash2 } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { ApplicationForm } from '../components/ApplicationForm'
import { DeleteApplication } from '../components/DeleteApplication'
import { Button } from '../components/ui/Button'
import { Dialog } from '../components/ui/Dialog'
import { RecommendationMark, StatusMark } from '../components/ui/Marks'
import { EmptyState, ErrorState, Skeleton } from '../components/ui/States'
import { DecisionNote } from '../components/workspace/DecisionNote'
import { Documents } from '../components/workspace/Documents'
import { Facts } from '../components/workspace/Facts'
import { Financials } from '../components/workspace/Financials'
import { History } from '../components/workspace/History'
import { PolicyChecks } from '../components/workspace/PolicyChecks'
import { Progress } from '../components/workspace/Progress'
import { SourceViewer, type Source } from '../components/workspace/SourceViewer'
import { post, sendBody, type ApplicationDetail, type Policy } from '../lib/api'
import { openDifferences } from '../lib/facts'
import { date, inr } from '../lib/format'
import { useAction, useApi, useTitle } from '../lib/useApi'
import { useWide } from '../lib/useWide'

const sections = { documents: 'Documents', facts: 'Extracted facts', figures: 'Financial assessment', policy: 'Policy checks', note: 'Decision note', history: 'Audit history' }
type Section = keyof typeof sections
const isSection = (value: string | null): value is Section => value !== null && Object.hasOwn(sections, value)

export function ApplicationFile() {
  const { id } = useParams()
  return <Workspace key={id} id={id!} /> // another file starts with nothing open
}

function Workspace({ id }: { id: string }) {
  const navigate = useNavigate(), wide = useWide(), [params] = useSearchParams(), asked = params.get('section')
  const { data: file, error, reload, replace } = useApi<ApplicationDetail>(`/applications/${id}`, f => f.application.status === 'processing' ? 3000 : null)
  const policy = useApi<Policy>('/policy').data
  const [dialog, setDialog] = useState<'edit' | 'delete'>()
  const [source, setSource] = useState<Source>()
  const start = useAction(async () => { await post(`/applications/${id}/process`); reload() })
  useTitle(file?.application.name ?? 'Application')
  if (!file) return error ? <><h1 className="mb-5 text-3xl font-semibold tracking-tight">Application</h1><ErrorState onRetry={reload}>{error}</ErrorState>
    <p className="mt-5"><Link to="/applications" className="font-semibold text-plum underline underline-offset-4">All applications</Link></p></> : <Skeleton rows={6} label="Loading the application" />

  const { application: a, run, assessment, documents } = file, busy = a.status === 'processing'
  const section = isSection(asked) ? asked : assessment?.is_current ? 'facts' : 'documents'
  const beside = (section === 'documents' || (section === 'facts' && assessment)) && documents.length > 0
  const first = documents[0], page = source && documents.some(d => d.id === source.document) ? source : wide && first ? { document: first.id, page: 1 } : undefined
  const waiting = openDifferences(file.facts)
  const details: [string, string][] = [
    ['Requested', `${inr(a.requested_amount)} over ${a.tenure_months} months`], ['Employer', a.employer],
    ['Existing EMIs declared', a.declared_emis === null ? 'Not stated' : a.declared_emis.length ? a.declared_emis.map(inr).join(', ') : 'None'],
    ['Date of birth', date(a.date_of_birth)], ['Application date', date(a.application_date)],
  ]
  return <>
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div className="min-w-0"><p className="text-sm"><Link to="/applications" className="text-soft underline-offset-4 hover:text-plum hover:underline">Applications</Link></p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight wrap-anywhere">{a.name}</h1>
        <p role="status" className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1"><StatusMark status={a.status} outcome={file.decision?.outcome ?? null} />
          {assessment?.is_current && <span className="flex items-center gap-1.5 text-sm text-soft">Policy suggests <RecommendationMark value={assessment.recommendation} /></span>}</p></div>
      <div className="flex flex-wrap gap-2"><Button variant="quiet" onClick={() => setDialog('delete')}><Trash2 aria-hidden />Delete</Button>
        {a.status !== 'decided' && <><Button variant="outline" disabled={busy} onClick={() => setDialog('edit')}><PencilLine aria-hidden />Edit details</Button>
          {(a.status !== 'failed' || start.error) && <Button variant={assessment?.is_current ? 'outline' : 'primary'} busy={start.busy || busy} disabled={documents.length === 0} onClick={() => start.run()}>
            {busy ? 'Processing' : a.status === 'assessed' ? 'Process again' : a.status === 'failed' ? 'Try again' : 'Process documents'}</Button>}</>}</div>
    </div>
    <dl className="mt-6 grid grid-cols-2 gap-x-8 gap-y-3 border-t border-line pt-4 text-sm sm:flex sm:flex-wrap">{details.map(([label, value]) => <div key={label} className="min-w-0"><dt className="text-soft">{label}</dt><dd className="font-semibold wrap-anywhere">{value}</dd></div>)}</dl>

    <div className="mt-6 space-y-3 empty:hidden">{error && <ErrorState onRetry={reload}>{error}</ErrorState>}{start.error && <ErrorState>{start.error}</ErrorState>}
      {busy && run && <Progress run={run} />}
      {a.status === 'failed' && !start.error && <ErrorState onRetry={() => start.run()}>{run?.error_message ?? 'Processing did not finish.'}</ErrorState>}
      {assessment && !assessment.is_current && !busy && <p className="rounded-md bg-refer-tint px-4 py-3 text-sm font-medium text-refer">The details or documents have changed since these results. Process the documents again to bring them up to date.</p>}</div>

    <nav aria-label="Sections" className="sticky top-16 z-5 -mx-4 mt-7 mb-8 flex gap-1 overflow-x-auto border-b border-line bg-ground px-4 sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">{(Object.keys(sections) as Section[]).map(s =>
      <Link key={s} to={`?section=${s}`} replace preventScrollReset aria-current={s === section ? 'page' : undefined}
        ref={el => { if (s === section) el?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' }) }}
        className={'flex h-12 shrink-0 items-center gap-2 border-b-2 px-3 text-sm font-semibold transition-colors ' + (s === section ? 'border-plum text-plum' : 'border-transparent text-soft hover:text-ink')}>{sections[s]}
        {s === 'facts' && waiting > 0 && <span className="rounded-sm bg-refer-tint px-1.5 text-refer">{waiting}<span className="sr-only"> open</span></span>}</Link>)}</nav>

    <div className={beside && wide ? 'grid grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] gap-10' : ''}>
      <div className="min-w-0">
        {section === 'documents' ? <Documents file={file} months={policy?.statement_months} onChange={reload} onOpen={setSource} />
          : section === 'history' ? <History id={id} version={`${a.status}${assessment?.id ?? ''}${documents.length}${run?.id ?? ''}`} />
            : !assessment ? <EmptyState title={busy ? 'Working on this file' : 'No result yet'}>{busy ? 'This section fills in when processing finishes.' : documents.length ? 'Process the documents to read the figures and check them against the policy.' : 'Add the documents first, then process them.'}</EmptyState>
              : section === 'facts' ? <Facts file={file} active={page?.evidence} onOpen={setSource} onSaved={replace} />
                : section === 'figures' ? <Financials file={file} policy={policy} /> : section === 'policy' ? <PolicyChecks assessment={assessment} /> : <DecisionNote file={file} />}
      </div>
      {beside && wide && page && <aside aria-label="Source document" className="sticky top-32 h-[calc(100dvh-9rem)] self-start"><SourceViewer documents={documents} source={page} onChange={setSource} /></aside>}
    </div>
    {beside && !wide && page && <Dialog title="Source document" onClose={() => setSource(undefined)}><div className="h-[calc(100dvh-9rem)]">{page.evidence && <q className="mb-3 block font-doc text-[0.9375rem]">{page.evidence.quote}</q>}<div className="h-full max-h-[calc(100dvh-13rem)]"><SourceViewer documents={documents} source={page} onChange={setSource} /></div></div></Dialog>}
    {dialog === 'delete' && <DeleteApplication id={id} name={a.name} onClose={() => setDialog(undefined)} onDeleted={() => navigate('/applications')} />}
    {dialog === 'edit' && <Dialog title="Edit details" onClose={() => setDialog(undefined)}><p className="mb-6 text-sm text-soft">If anything changes, the documents need processing again.</p>
      <ApplicationForm applicant={a} policy={policy} submitLabel="Save details" cancel={<Button variant="quiet" onClick={() => setDialog(undefined)}>Cancel</Button>}
        onSubmit={async values => { await sendBody('PATCH', `/applications/${id}`, values); setDialog(undefined); reload() }} /></Dialog>}
  </>
}
