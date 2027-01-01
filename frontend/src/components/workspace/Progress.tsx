import { Check, LoaderCircle } from 'lucide-react'
import type { ApplicationDetail } from '../../lib/api'
import { timeAgo } from '../../lib/format'

const steps = ['Waiting to start', 'Reading the documents', 'Applying the policy and drafting the note']

export function Progress({ run }: { run: NonNullable<ApplicationDetail['run']> }) {
  const at = run.status === 'queued' || !run.step ? 0 : run.step === 'reading_documents' ? 1 : 2
  return <section aria-label="Processing" className="rounded-md bg-tint px-5 py-4 text-sm">
    <ol className="flex flex-wrap gap-x-8 gap-y-2">{steps.map((label, i) => <li key={label} aria-current={i === at ? 'step' : undefined} className={'flex items-center gap-2 ' + (i === at ? 'font-semibold text-plum' : i < at ? '' : 'text-soft')}>
      {i < at ? <Check size={16} className="text-approve" aria-hidden /> : i === at ? <LoaderCircle size={16} className="motion-safe:animate-spin" aria-hidden /> : <span aria-hidden className="grid size-4 place-items-center"><span className="size-2 rounded-full border border-soft" /></span>}{label}{i < at && <span className="sr-only"> (done)</span>}</li>)}</ol>
    <p role="status" className="mt-2 text-soft empty:hidden">{run.backup_model && `The main AI model is not available, so ${run.backup_model} is standing in. Finished work is kept.`}</p>
    <p className="mt-2 text-soft">Started {timeAgo(run.created_at).toLowerCase()}. It usually takes a minute or two, and continues if you leave this page.{run.attempt > 1 && ` It was interrupted, so this is attempt ${run.attempt} of 3.`}</p>
  </section>
}
