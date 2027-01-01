import { useState } from 'react'
import { Info } from 'lucide-react'
import type { ApplicationDetail, Assessment, ModelCall } from '../../lib/api'
import { duration, plural } from '../../lib/format'
import { Button } from '../ui/Button'
import { Dialog } from '../ui/Dialog'

const stages: Record<ModelCall['stage'], string> = { salary_slip: 'Salary slips', bank_statement: 'Bank statement', note: 'Decision note' }
const names: Record<string, string> = { groq: 'Groq', gemini: 'Gemini' }
const sentence = (text: string) => text[0]!.toUpperCase() + text.slice(1).replace(/\.$/, '')

/** One row for each stage and whoever answered in it. A stage has two rows when the backup model took over half way. */
export function stageRows(calls: ModelCall[]) {
  const rows = new Map<string, ModelCall & { answers: number }>()
  for (const call of calls) {
    const key = [call.stage, call.provider, call.model, call.fallback_reason].join('|'), row = rows.get(key)
    if (row) { row.answers++; row.seconds += call.seconds; row.prompt_tokens += call.prompt_tokens; row.completion_tokens += call.completion_tokens } else rows.set(key, { ...call, answers: 1 })
  }
  return [...rows.values()]
}

const columns = 'md:grid-cols-[6.75rem_minmax(0,1fr)_3.75rem_4.5rem_4.5rem_6.5rem]'
const count = (n: number) => n.toLocaleString('en-IN')

type Props = { assessment: Assessment; run: ApplicationDetail['run'] }

/** A quiet button beside the file's actions. Its tooltip also shows on keyboard focus, which a title attribute does not do.
 *  On a narrow screen the button is at one edge, and `tip` names that edge, so that the tooltip stays on the screen. */
export function ProcessingDetails({ tip, ...props }: Props & { tip: 'left' | 'right' }) {
  const [open, setOpen] = useState(false)
  return <>
    <span className="group relative inline-flex">
      <Button variant="quiet" aria-label="AI processing details" aria-haspopup="dialog" onClick={() => setOpen(true)}><Info aria-hidden /></Button>
      <span aria-hidden className={(tip === 'left' ? 'max-md:left-0' : 'max-md:right-0') + ' pointer-events-none absolute bottom-full z-10 mb-1.5 rounded-md md:left-1/2 md:-translate-x-1/2 bg-shell px-2.5 py-1.5 text-[0.8125rem] font-medium whitespace-nowrap text-white opacity-0 transition-opacity group-hover:opacity-100 group-has-focus-visible:opacity-100'}>AI processing details</span>
    </span>
    {open && <Details {...props} onClose={() => setOpen(false)} />}
  </>
}

function Details({ assessment: a, run, onClose }: Props & { onClose: () => void }) {
  const calls = a.model_calls, rows = stageRows(calls), total = calls.reduce((sum, c) => sum + c.seconds, 0)
  const backup = calls.some(c => c.fallback_reason), noteByModel = calls.some(c => c.stage === 'note')
  // The latest run is the one behind this result only if it finished.
  const whole = run?.status === 'succeeded' && run.finished_at ? (Date.parse(run.finished_at) - Date.parse(run.created_at)) / 1000 : null
  return <Dialog title="AI processing details" onClose={onClose}>
    <div className="text-sm">
      {calls.length > 0 && <p className="mb-4">{plural(calls.length, 'model answer')} in {duration(total)}{backup && <span className="font-medium text-refer">, backup model used</span>}</p>}
      {calls.length === 0 ? <p className="max-w-prose text-soft">{names[a.provider] ?? a.provider} read the documents with {a.model}. This file was processed before LoanDesk recorded each stage. Process it again to see them.</p> : <>
        <div aria-hidden className={'hidden gap-x-4 border-b border-line pb-2 text-[0.8125rem] font-medium text-soft md:grid ' + columns}><span>Stage</span><span>Model</span><span>Answers</span><span>Time</span><span>Tokens</span><span>Backup used because</span></div>
        <ul className="divide-y divide-line max-md:border-t max-md:border-line">{rows.map(r => <li key={[r.stage, r.model, r.fallback_reason].join()} className={'grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-0.5 py-2.5 ' + columns}>
          <span className="font-semibold">{stages[r.stage]}</span>
          <span className="wrap-anywhere max-md:col-span-2 max-md:row-start-2">{names[r.provider] ?? r.provider} <span className="text-soft md:block">{r.model}</span></span>
          <span className="tabular-nums max-md:hidden"><span className="sr-only">Answers: </span>{r.answers}</span>
          <span className="tabular-nums max-md:col-start-2 max-md:row-start-1"><span className="sr-only">Time: </span>{duration(r.seconds)}</span>
          <span className="tabular-nums max-md:col-span-2"><span className="md:sr-only">Tokens: </span>{r.prompt_tokens + r.completion_tokens > 0 ? <><span className="md:block">{count(r.prompt_tokens)} in</span><span className="md:hidden">, </span><span className="md:block">{count(r.completion_tokens)} out</span></> : <span className="text-soft">Not reported</span>}</span>
          <span className="max-md:col-span-2">{r.fallback_reason ? <span className="font-medium text-refer"><span className="md:sr-only">Backup used because: </span>{sentence(r.fallback_reason)}</span> : <span className="text-soft max-md:sr-only">Not needed</span>}</span></li>)}
          {!noteByModel && <li className={'grid gap-x-4 gap-y-0.5 py-2.5 ' + columns}><span className="font-semibold">Decision note</span><span className="text-soft md:col-span-5">No model answered</span></li>}</ul>
        {a.note_source === 'template' && <p className="mt-2 max-w-prose">The current note comes from a fixed template.{a.note_fallback_reason && ` Reason: ${a.note_fallback_reason.replace(/\.$/, '')}.`}</p>}
        <p className="mt-2 max-w-prose text-soft">Time and tokens are for the model that answered, with its own retries.{whole !== null && ` The whole run took ${duration(whole)}, with waiting and checks.`} Calculations and policy rules use no AI.</p></>}
    </div>
  </Dialog>
}
