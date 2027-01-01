import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Check, Copy, RotateCcw } from 'lucide-react'
import { ApiError, post, sendBody, type ApplicationDetail, type Assessment, type Outcome } from '../../lib/api'
import { time } from '../../lib/format'
import { useAction } from '../../lib/useApi'
import { Button } from '../ui/Button'
import { Dialog } from '../ui/Dialog'
import { TextArea } from '../ui/Field'
import { DecisionMark, RecommendationMark } from '../ui/Marks'
import { ErrorState } from '../ui/States'
import { Origin, SectionHead } from './Origin'

/** What the officer has typed but not saved, and the result it was typed for. */
export interface Edits { assessment: string; text: string }
export const unsaved = (edits: Edits | undefined, file: ApplicationDetail | undefined) => !!edits && !!file && !file.decision && edits.text !== noteText(file)
const noteText = ({ officer_note: n, assessment }: ApplicationDetail) => n?.is_current ? n.text : assessment?.draft_note ?? ''

const order: Outcome[] = ['APPROVE', 'REFER', 'REJECT']
const verbs: Record<Outcome, string> = { APPROVE: 'approve', REFER: 'refer', REJECT: 'reject' }
const sheet = 'border-l-2 border-plum bg-paper px-5 py-4 font-doc text-[1.0625rem] leading-relaxed wrap-anywhere whitespace-pre-line'

function CopyNote({ text }: { text: string }) {
  const [state, setState] = useState<'done' | 'failed'>()
  useEffect(() => { if (!state) return; const timer = setTimeout(() => setState(undefined), 2500); return () => clearTimeout(timer) }, [state])
  const copy = async () => { try { await navigator.clipboard.writeText(text); setState('done') } catch { setState('failed') } }
  return <><Button variant="quiet" onClick={copy}>{state === 'done' ? <Check aria-hidden /> : <Copy aria-hidden />}{state === 'done' ? 'Copied' : 'Copy'}</Button>
    <span role="status" className={state === 'failed' ? 'text-sm text-reject' : 'sr-only'}>{state === 'done' ? 'Note copied' : state === 'failed' ? 'The browser did not allow copying. Select the text instead.' : ''}</span></>
}

function Editor({ file, assessment: a, edits, onEdit, onSaved, onConflict }: { file: ApplicationDetail; assessment: Assessment; edits?: Edits; onEdit: (edits?: Edits) => void; onSaved: (note: ApplicationDetail['officer_note']) => void; onConflict: () => void }) {
  const saved = noteText(file), text = edits?.assessment === a.id ? edits.text : saved, changed = text !== saved
  // A note written for an earlier result is offered, never used without being asked for.
  const earlier = edits && edits.assessment !== a.id ? edits.text : file.officer_note?.is_current === false ? file.officer_note.text : null
  const save = useAction(async () => {
    try { onSaved(await sendBody('PUT', `/applications/${file.application.id}/note`, { assessment_id: a.id, text: text.trim() })) }
    catch (error) { if (error instanceof ApiError && ['newer_assessment', 'not_assessed', 'policy_changed'].includes(error.code)) onConflict(); throw error }
  })
  const state = changed ? 'Unsaved changes' : file.officer_note?.is_current ? saved === a.draft_note ? 'Saved, same as the draft' : 'Your saved version' : 'Draft, not edited'
  return <div>
    <div className="mb-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1"><label htmlFor="note" className="font-semibold">Note</label><span role="status" className={'text-sm ' + (changed ? 'font-medium text-refer' : 'text-soft')}>{state}</span></div>
    {earlier && !changed && <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md bg-refer-tint px-4 py-3 text-sm text-refer"><p className="min-w-0 flex-1 basis-60">You wrote a note for an earlier result. Its figures may be out of date.</p><Button variant="outline" onClick={() => onEdit({ assessment: a.id, text: earlier })}>Use my earlier note</Button></div>}
    <textarea id="note" value={text} maxLength={8000} onChange={e => onEdit({ assessment: a.id, text: e.target.value })} spellCheck className={sheet + ' field-sizing-content block min-h-64 w-full resize-y rounded-r-md outline-offset-0 max-sm:px-4 whitespace-pre-wrap!'} />
    {save.error && <div className="mt-3"><ErrorState>{save.error}</ErrorState></div>}
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <Button variant={changed ? 'primary' : 'outline'} busy={save.busy} disabled={!changed || !text.trim()} onClick={() => save.run()}>Save note</Button>
      {changed && <Button variant="quiet" disabled={save.busy} onClick={() => onEdit(undefined)}>Discard changes</Button>}
      <Button variant="quiet" disabled={text === a.draft_note || save.busy} onClick={() => onEdit({ assessment: a.id, text: a.draft_note })}><RotateCcw aria-hidden />Restore draft</Button>
      <CopyNote text={text} /></div>
  </div>
}

function Decide({ file, assessment: a, dirty, onDecided, onConflict }: { file: ApplicationDetail; assessment: Assessment; dirty: boolean; onDecided: () => void; onConflict: () => void }) {
  const [outcome, setOutcome] = useState<Outcome>()
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const differs = outcome !== undefined && outcome !== a.recommendation, short = differs && reason.trim().length < 3
  const record = useAction(async () => {
    try { await post(`/applications/${file.application.id}/decision`, { assessment_id: a.id, outcome, ...(differs && { override_reason: reason.trim() }) }); onDecided() }
    catch (error) { setConfirming(false); if (error instanceof ApiError && error.code !== 'offline' && error.code !== 'unavailable') onConflict(); throw error }
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (!outcome || short) return form.current?.querySelector<HTMLElement>(outcome ? 'textarea' : 'input')?.focus()
    if (!dirty) setConfirming(true)
  }
  return <form ref={form} onSubmit={submit} noValidate aria-labelledby="decide" className="rounded-lg border border-line bg-paper p-5">
    <h3 id="decide" className="text-lg font-semibold">Your decision</h3>
    <p className="mt-1 text-sm text-soft">The system only suggests. What you choose here is final.</p>
    <p className="mt-4 flex flex-wrap items-center gap-x-2 border-y border-line py-3 text-sm"><span className="text-soft">System suggests</span><RecommendationMark value={a.recommendation} /></p>
    <fieldset className="mt-4" aria-describedby={checked && !outcome ? 'outcome-error' : undefined}><legend className="sr-only">Decision</legend>
      <div className="grid gap-2">{order.map(o => <label key={o} className="flex min-h-12 items-center gap-3 rounded-md border border-[#9c8f95] px-4 text-sm transition-colors hover:border-plum has-checked:border-plum has-checked:bg-tint">
        <input type="radio" name="outcome" value={o} checked={outcome === o} onChange={() => setOutcome(o)} className="size-4 accent-plum" /><RecommendationMark value={o} />{o === a.recommendation && <span className="ml-auto text-soft">As suggested</span>}</label>)}</div>
      {checked && !outcome && <p id="outcome-error" className="mt-2 text-sm font-medium text-reject">Choose a decision.</p>}</fieldset>
    {differs && <div className="appear mt-4"><p className="mb-3 text-sm font-medium text-refer">This overrides the system's suggestion to {verbs[a.recommendation]}.{!file.officer_note?.is_current && ' The note still gives the system\'s reasoning, so consider editing it first.'}</p>
      <TextArea label="Reason for overriding" value={reason} maxLength={1000} onChange={e => setReason(e.target.value)} hint="Kept with the decision and in the audit history." error={checked && short ? 'Give a reason, in a few words.' : undefined} /></div>}
    {dirty && <p role="status" className="mt-4 text-sm font-medium text-refer">Save or discard your note changes first. The saved note becomes part of the decision.</p>}
    {record.error && <div className="mt-4"><ErrorState>{record.error}</ErrorState></div>}
    <Button type="submit" disabled={dirty} className="mt-5 w-full">Record decision</Button>
    {confirming && outcome && <Dialog title="Record this decision?" onClose={() => setConfirming(false)}>
      <dl className="divide-y divide-line border-y border-line text-sm">{[['Applicant', file.application.name], ['Your decision', <RecommendationMark value={outcome} />], ['System suggested', <RecommendationMark value={a.recommendation} />], ...(differs ? [['Your reason', reason.trim()]] : []), ['Note', file.officer_note?.is_current ? 'Your saved version' : 'The draft, unedited']].map(([k, v]) =>
        <div key={String(k)} className="grid grid-cols-[9rem_minmax(0,1fr)] gap-4 py-2.5"><dt className="text-soft">{k}</dt><dd className="font-medium wrap-anywhere">{v}</dd></div>)}</dl>
      <p className="mt-4 text-sm">This is final. The details, documents, figures and note can no longer be changed.</p>
      <div className="mt-6 flex flex-wrap justify-end gap-2"><Button variant="quiet" disabled={record.busy} onClick={() => setConfirming(false)}>Go back</Button><Button busy={record.busy} onClick={() => record.run()}>Record decision</Button></div>
    </Dialog>}
  </form>
}

function Recorded({ file, decision: d, focus }: { file: ApplicationDetail; decision: NonNullable<ApplicationDetail['decision']>; focus: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null), a = file.assessment!
  useEffect(() => { if (focus) heading.current?.focus() }, [focus])
  const differs = d.outcome !== a.recommendation
  return <div className="appear space-y-8">
    <div className="rounded-lg border border-line bg-paper p-5 sm:p-6"><h3 ref={heading} tabIndex={-1} className="flex flex-wrap items-center gap-x-3 text-xl font-semibold outline-none"><span>Final decision</span><DecisionMark value={d.outcome} /></h3>
      <p className="mt-1 text-sm text-soft">Recorded by the officer on {time(d.created_at)}. It cannot be changed.</p>
      <dl className="mt-4 divide-y divide-line border-t border-line text-sm"><div className="grid grid-cols-[9rem_minmax(0,1fr)] gap-4 py-2.5"><dt className="text-soft">System suggested</dt><dd className="flex flex-wrap gap-x-2"><RecommendationMark value={a.recommendation} /><span className="text-soft">{differs ? 'Overridden by the officer' : 'The officer agreed'}</span></dd></div>
        {d.override_reason && <div className="grid grid-cols-[9rem_minmax(0,1fr)] gap-4 pt-2.5"><dt className="text-soft">Reason</dt><dd className="font-medium wrap-anywhere">{d.override_reason}</dd></div>}</dl></div>
    <div><div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Final note</h3><CopyNote text={d.final_note} /></div><p className={sheet}>{d.final_note}</p></div>
    {d.final_note !== a.draft_note && <details className="group"><summary className="min-h-6 text-sm font-semibold text-plum underline-offset-4 hover:underline">Show the system's original draft</summary><p className={sheet + ' mt-3 border-line'}>{a.draft_note}</p></details>}
  </div>
}

export function DecisionNote({ file, edits, onEdit, onChange, onReload }: { file: ApplicationDetail; edits?: Edits; onEdit: (edits?: Edits) => void; onChange: (file: ApplicationDetail) => void; onReload: () => void }) {
  const a = file.assessment, [justDecided, setJustDecided] = useState(false)
  if (!a) return null
  const ai = a.note_source === 'model', dirty = edits?.assessment === a.id && unsaved(edits, file)
  return <section><SectionHead title="Decision note">
    <p>{ai ? 'AI wrote the explanation from the finished policy results. Code wrote the outcome and the key figures, and checked every number in the text.' : `No AI draft was used, so this note comes from a fixed template.${a.note_fallback_reason ? ` Reason: ${a.note_fallback_reason.replace(/\.$/, '')}.` : ''}`}</p>
    <p className="mt-2"><Origin from={ai ? 'written' : 'template'} /></p></SectionHead>
    {file.decision ? <Recorded file={file} decision={file.decision} focus={justDecided} />
      : !a.is_current ? <><p className={sheet}>{file.officer_note?.text ?? a.draft_note}</p><p className="mt-4 text-sm font-medium text-refer">This result is out of date, so it cannot be edited or decided. Process the documents again first.</p></>
        : <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1fr)_21rem]">
          <Editor file={file} assessment={a} edits={edits} onEdit={onEdit} onConflict={onReload} onSaved={note => { onEdit(undefined); onChange({ ...file, officer_note: note }) }} />
          <div className="lg:sticky lg:top-32"><Decide key={a.id} file={file} assessment={a} dirty={dirty} onConflict={onReload} onDecided={() => { onEdit(undefined); setJustDecided(true); onReload() }} /></div></div>}
  </section>
}
