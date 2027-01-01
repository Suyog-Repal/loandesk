import { ChevronDown } from 'lucide-react'
import type { ApplicationDetail, Assessment, ModelCall } from '../../lib/api'
import { duration, plural } from '../../lib/format'

const stages: Record<ModelCall['stage'], string> = { salary_slip: 'Salary slips', bank_statement: 'Bank statement', note: 'Decision note' }
const names: Record<string, string> = { groq: 'Groq', gemini: 'Gemini' }
const sentence = (text: string) => text[0]!.toUpperCase() + text.slice(1).replace(/\.$/, '')

/** One row for each stage and whoever answered in it. A stage has two rows when the backup model took over half way. */
export function stageRows(calls: ModelCall[]) {
  const rows = new Map<string, ModelCall & { answers: number }>()
  for (const call of calls) {
    const key = [call.stage, call.provider, call.model, call.fallback_reason].join('|'), row = rows.get(key)
    if (row) { row.answers++; row.seconds += call.seconds } else rows.set(key, { ...call, answers: 1 })
  }
  return [...rows.values()]
}

const columns = 'sm:grid-cols-[8rem_minmax(0,2fr)_4.5rem_5rem_minmax(0,1.2fr)]'

export function ProcessingDetails({ assessment: a, run }: { assessment: Assessment; run: ApplicationDetail['run'] }) {
  const calls = a.model_calls, rows = stageRows(calls), total = calls.reduce((sum, c) => sum + c.seconds, 0)
  const backup = calls.some(c => c.fallback_reason), noteByModel = calls.some(c => c.stage === 'note')
  // The latest run is the one behind this result only if it finished.
  const whole = run?.status === 'succeeded' && run.finished_at ? (Date.parse(run.finished_at) - Date.parse(run.created_at)) / 1000 : null
  return <details className="group mt-4 border-y border-line text-sm">
    <summary className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-0.5 py-2.5 hover:text-plum">
      <span className="inline-flex items-center gap-1.5 font-semibold"><ChevronDown size={16} className="-rotate-90 transition-transform group-open:rotate-0" aria-hidden />AI processing details</span>
      <span className="text-soft max-sm:pl-[1.375rem]">{calls.length ? `${plural(calls.length, 'model answer')} in ${duration(total)}` : `Read by ${a.model}`}{backup && <span className="font-medium text-refer">, backup model used</span>}</span></summary>
    <div className="fade pb-4">
      {calls.length === 0 ? <p className="max-w-prose text-soft">{names[a.provider] ?? a.provider} read the documents with {a.model}. This file was processed before LoanDesk recorded each stage. Process it again to see them.</p> : <>
        <div aria-hidden className={'hidden gap-x-5 border-b border-line pb-2 text-[0.8125rem] font-medium text-soft sm:grid ' + columns}><span>Stage</span><span>Model</span><span>Answers</span><span>Time</span><span>Backup used because</span></div>
        <ul className="divide-y divide-line max-sm:border-t max-sm:border-line">{rows.map(r => <li key={[r.stage, r.model, r.fallback_reason].join()} className={'grid grid-cols-[minmax(0,1fr)_auto] gap-x-5 gap-y-0.5 py-2.5 ' + columns}>
          <span className="font-semibold">{stages[r.stage]}</span>
          <span className="wrap-anywhere max-sm:col-span-2 max-sm:row-start-2">{names[r.provider] ?? r.provider} <span className="text-soft">{r.model}</span></span>
          <span className="tabular-nums max-sm:hidden"><span className="sr-only">Answers: </span>{r.answers}</span>
          <span className="tabular-nums max-sm:col-start-2 max-sm:row-start-1"><span className="sr-only">Time: </span>{duration(r.seconds)}</span>
          <span className="max-sm:col-span-2">{r.fallback_reason ? <span className="font-medium text-refer"><span className="sm:sr-only">Backup used because: </span>{sentence(r.fallback_reason)}</span> : <span className="text-soft max-sm:sr-only">Not needed</span>}</span></li>)}
          {!noteByModel && <li className={'grid gap-x-5 gap-y-0.5 py-2.5 ' + columns}><span className="font-semibold">Decision note</span><span className="text-soft sm:col-span-4">No model answered</span></li>}</ul>
        {a.note_source === 'template' && <p className="mt-2 max-w-prose">The current note comes from a fixed template.{a.note_fallback_reason && ` Reason: ${a.note_fallback_reason.replace(/\.$/, '')}.`}</p>}
        <p className="mt-2 max-w-prose text-soft">Time is how long the model that answered took, with its own retries.{whole !== null && ` The whole run took ${duration(whole)}, with waiting and checks.`} Calculations and policy rules use no AI.</p></>}
    </div>
  </details>
}
