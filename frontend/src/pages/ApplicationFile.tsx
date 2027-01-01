import { useId, useState } from 'react'
import { FileText, Plus, Trash2 } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { Button } from '../components/ui/Button'
import { Dialog } from '../components/ui/Dialog'
import { RecommendationMark, RuleMark, StatusMark } from '../components/ui/Marks'
import { ErrorState, Skeleton } from '../components/ui/States'
import { api, post, type ApplicationDetail, type DocumentType } from '../lib/api'
import { date, inr, plural } from '../lib/format'
import { useAction, useApi, useTitle } from '../lib/useApi'

const figures = [['net_monthly_income', 'Net monthly income'], ['proposed_emi', 'Proposed EMI'], ['foir_percent', 'FOIR'], ['eligible_amount', 'Eligible amount']] as const
const kinds: [DocumentType, string][] = [['salary_slip', 'Add salary slips'], ['bank_statement', 'Add bank statement']]

function Documents({ file, onChange }: { file: ApplicationDetail; onChange: () => void }) {
  const { id, status } = file.application, open = status !== 'processing' && status !== 'decided', field = useId()
  const [synthetic, setSynthetic] = useState(false)
  const upload = useAction(async (type: DocumentType, files: File[]) => {
    try {
      for (const f of files) {
        const body = new FormData()
        body.set('type', type)
        body.set('synthetic_confirmed', String(synthetic))
        body.set('file', f)
        await post(`/applications/${id}/documents`, body)
      }
    } finally { onChange() } // some may have been added before one was refused
  })
  const remove = useAction(async (document: string) => { await api(`/documents/${document}`, { method: 'DELETE' }); onChange() })
  return <section aria-labelledby="documents"><h2 id="documents" className="mb-3 text-lg font-semibold">Documents</h2>
    {file.documents.length === 0 ? <p className="border-y border-line py-4 text-sm text-soft">Add the salary slips for the last three complete months and a bank statement that covers them.</p>
      : <ul className="divide-y divide-line border-y border-line">{file.documents.map(d => <li key={d.id} className="flex items-center gap-3 py-2 text-sm">
        <FileText size={18} className="shrink-0 text-soft" aria-hidden />
        <a href={`/api/documents/${d.id}/file`} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate py-1.5 font-semibold underline-offset-4 hover:text-plum hover:underline">{d.filename}<span className="sr-only"> (opens in a new tab)</span></a>
        <span className="text-soft max-sm:hidden">{plural(d.page_count, 'page')}</span>
        {open && <button type="button" aria-label={`Remove ${d.filename}`} disabled={remove.busy} onClick={() => remove.run(d.id)} className="grid size-10 shrink-0 place-items-center rounded-md text-soft hover:bg-ink/5 hover:text-reject"><Trash2 size={16} aria-hidden /></button>}
      </li>)}</ul>}
    {open && <div className="mt-4 space-y-3">
      <label className="flex items-start gap-2.5 text-sm"><input type="checkbox" checked={synthetic} onChange={e => setSynthetic(e.target.checked)} className="mt-0.5 size-4 accent-plum" />The documents I add are synthetic, not a real person's.</label>
      <div className="flex flex-wrap gap-2">{kinds.map(([type, label]) => <span key={type}>
        <input id={field + type} type="file" accept="application/pdf,.pdf" multiple={type === 'salary_slip'} disabled={!synthetic || upload.busy} className="peer sr-only"
          onChange={e => { const files = [...e.target.files ?? []]; e.target.value = ''; if (files.length) upload.run(type, files) }} />
        <label htmlFor={field + type} className="inline-flex min-h-10 items-center gap-2 rounded-md border border-line bg-paper px-3.5 text-sm font-semibold transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-plum peer-enabled:hover:border-plum peer-enabled:hover:text-plum peer-disabled:opacity-55"><Plus size={16} aria-hidden />{label}</label></span>)}</div>
      <p role="status" className="text-sm text-soft">{upload.busy ? 'Uploading' : 'PDF with selectable text, up to 5 MB and 20 pages.'}</p></div>}
    {(upload.error ?? remove.error) && <div className="mt-4"><ErrorState>{upload.error ?? remove.error}</ErrorState></div>}
  </section>
}

function Result({ assessment: a }: { assessment: NonNullable<ApplicationDetail['assessment']> }) {
  return <section aria-labelledby="result" className="space-y-8">
    <div><h2 id="result" className="flex flex-wrap items-baseline gap-x-3 text-lg font-semibold">Policy suggests <span className="text-xl"><RecommendationMark value={a.recommendation} /></span></h2>
      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-5 border-y border-line py-5 lg:grid-cols-4">{figures.map(([key, label]) => { const v = a.calculations[key]
        return <div key={key}><dt className="text-sm text-soft">{label}</dt><dd className={'mt-0.5 font-semibold ' + (v ? 'text-lg' : 'text-soft')}>{v ? key === 'foir_percent' ? v + '%' : inr(v) : 'Not available'}</dd></div> })}</dl></div>
    <div><h3 className="mb-2 font-semibold">Policy rules</h3>
      <ul className="divide-y divide-line border-y border-line text-sm">{a.rules.map(r => <li key={r.rule_id} className="grid gap-x-5 items-start gap-y-1 py-3 sm:grid-cols-[9.5rem_7rem_1fr]">
        <span className="font-semibold">{r.name}</span><RuleMark value={r.result} /><span className="text-soft">{r.explanation}</span></li>)}</ul></div>
    <div><h3 className="mb-2 font-semibold">Drafted note</h3>
      <p className="max-w-[46rem] border-l-2 border-plum bg-paper px-5 py-4 font-doc text-[1.0625rem] leading-relaxed whitespace-pre-line">{a.draft_note}</p></div>
  </section>
}

export function ApplicationFile() {
  const { id } = useParams(), navigate = useNavigate()
  const { data: file, error, reload } = useApi<ApplicationDetail>(`/applications/${id}`, f => f.application.status === 'processing' ? 3000 : null)
  const [deleting, setDeleting] = useState(false)
  const start = useAction(async () => { await post(`/applications/${id}/process`); reload() })
  const remove = useAction(async () => { await api(`/applications/${id}`, { method: 'DELETE' }); navigate('/applications') })
  useTitle(file?.application.name ?? 'Application')
  if (!file) return error ? <><h1 className="mb-5 text-3xl font-semibold tracking-tight">Application</h1><ErrorState onRetry={reload}>{error}</ErrorState>
    <p className="mt-5"><Link to="/applications" className="font-semibold text-plum underline underline-offset-4">All applications</Link></p></> : <Skeleton rows={6} label="Loading the application" />

  const { application: a, run, assessment } = file, busy = a.status === 'processing'
  const details: [string, string][] = [
    ['Requested', `${inr(a.requested_amount)} over ${a.tenure_months} months`], ['Employer', a.employer], ['Date of birth', date(a.date_of_birth)], ['Application date', date(a.application_date)],
    ['Declared EMIs', a.declared_emis === null ? 'Not stated' : a.declared_emis.length ? a.declared_emis.map(inr).join(', ') : 'None'],
  ]
  return <>
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div className="min-w-0"><p className="text-sm"><Link to="/applications" className="text-soft underline-offset-4 hover:text-plum hover:underline">Applications</Link></p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight wrap-anywhere">{a.name}</h1>
        <p role="status" className="mt-2"><StatusMark status={a.status} outcome={file.decision?.outcome ?? null} />
          {busy && <span className="ml-3 text-sm text-soft">{run?.step === 'drafting_note' ? 'Drafting the note' : run?.step ? 'Reading the documents' : 'Waiting to start'}. This usually takes a minute or two.</span>}</p></div>
      <div className="flex gap-2"><Button variant="quiet" onClick={() => setDeleting(true)}><Trash2 aria-hidden />Delete</Button>
        {a.status !== 'decided' && <Button variant={assessment?.is_current ? 'outline' : 'primary'} busy={start.busy || busy} disabled={file.documents.length === 0} onClick={() => start.run()}>
          {busy ? 'Processing' : a.status === 'assessed' ? 'Process again' : a.status === 'failed' ? 'Try again' : 'Process documents'}</Button>}</div>
    </div>
    <div className="mt-5 space-y-3">{error && <ErrorState onRetry={reload}>{error}</ErrorState>}{start.error && <ErrorState>{start.error}</ErrorState>}
      {a.status === 'failed' && !start.error && <ErrorState>{run?.error_message ?? 'Processing did not finish.'}</ErrorState>}</div>
    <div className="mt-8 grid gap-x-14 gap-y-12 xl:grid-cols-[minmax(0,2.1fr)_minmax(0,1fr)]">
      <div className="min-w-0 xl:order-none">{assessment?.is_current ? <Result assessment={assessment} /> : <section className="border-y border-line py-8">
        <h2 className="font-semibold">{busy ? 'Working on this file' : 'No result yet'}</h2>
        <p className="mt-1 max-w-prose text-sm text-soft">{busy ? 'You can leave this page. Processing continues, and the result will be here when you come back.'
          : assessment ? 'The details or documents changed after the last result. Process the documents again.'
            : file.documents.length ? 'Process the documents to read the figures and check them against the policy.' : 'Add the documents first, then process them.'}</p></section>}</div>
      <div className="min-w-0 space-y-10">
        <section aria-labelledby="details"><h2 id="details" className="mb-3 text-lg font-semibold">Details</h2>
          <dl className="divide-y divide-line border-y border-line text-sm">{details.map(([label, value]) => <div key={label} className="flex justify-between gap-6 py-2.5"><dt className="shrink-0 text-soft">{label}</dt><dd className="text-right font-semibold wrap-anywhere">{value}</dd></div>)}</dl></section>
        <Documents file={file} onChange={reload} />
      </div>
    </div>
    {deleting && <Dialog title="Delete this application?" onClose={() => setDeleting(false)}>
      <p className="max-w-prose text-sm">This deletes {a.name}'s application with its documents, results and history. It cannot be undone.</p>
      {remove.error && <div className="mt-4"><ErrorState>{remove.error}</ErrorState></div>}
      <div className="mt-6 flex flex-wrap justify-end gap-2"><Button variant="quiet" onClick={() => setDeleting(false)}>Keep it</Button><Button variant="danger" busy={remove.busy} onClick={() => remove.run()}>Delete application</Button></div>
    </Dialog>}
  </>
}
