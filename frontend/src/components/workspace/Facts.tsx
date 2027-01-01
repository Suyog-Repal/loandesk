import { useRef, useState, type FormEvent } from 'react'
import { Check, CircleAlert, CircleHelp, PencilLine } from 'lucide-react'
import { sendBody, type ApplicationDetail, type DocumentItem, type Evidence, type Fact } from '../../lib/api'
import { factBasis, factNames, factValue, isCount } from '../../lib/facts'
import { plain, plural, time } from '../../lib/format'
import { useAction } from '../../lib/useApi'
import { Button } from '../ui/Button'
import { Field, TextArea } from '../ui/Field'
import { ErrorState } from '../ui/States'
import { Origin, SectionHead } from './Origin'
import type { Source } from './SourceViewer'

const states = {
  verified: { icon: Check, tone: 'text-approve', label: 'Found on the page' },
  officer_confirmed: { icon: PencilLine, tone: 'text-refer', label: 'Set by the officer' },
  unverified: { icon: CircleAlert, tone: 'text-refer', label: 'Could not be relied on' },
  disputed: { icon: CircleAlert, tone: 'text-refer', label: 'Sources disagree' },
  missing: { icon: CircleHelp, tone: 'text-soft', label: 'Not found' },
}

/** Each refresh brings new objects, so lines are compared by where they are. */
const same = (a: Evidence, b?: Evidence) => a.document === b?.document && a.page === b.page && a.box.join() === b.box.join()

function Quotes({ items, documents, active, onOpen }: { items: Evidence[]; documents: DocumentItem[]; active?: Evidence; onOpen: (source: Source) => void }) {
  const [all, setAll] = useState(false)
  const names = new Map(documents.map(d => [d.id, d.filename]))
  return <><ul className="mt-1.5 space-y-1">{(all ? items : items.slice(0, 3)).map((e, i) => <li key={i}>
    <button type="button" aria-pressed={same(e, active)} disabled={!names.has(e.document)} onClick={() => onOpen({ document: e.document, page: e.page, evidence: e })}
      className={'block w-full border-l-2 py-1.5 pr-2 pl-3 text-left transition-colors ' + (same(e, active) ? 'border-plum bg-tint' : 'border-line enabled:hover:border-plum enabled:hover:bg-paper')}>
      <q className="block font-doc text-[0.9375rem] leading-snug wrap-anywhere">{e.quote}</q>
      <span className="text-[0.8125rem] text-soft">{names.has(e.document) ? `${names.get(e.document)}, page ${e.page}` : 'From a document that has been removed'}</span></button></li>)}</ul>
    {items.length > 3 && <button type="button" onClick={() => setAll(!all)} className="mt-1.5 min-h-6 text-sm font-semibold text-plum underline-offset-4 hover:underline">{all ? 'Show fewer lines' : `Show all ${items.length} lines`}</button>}</>
}

function Correct({ fact, application, onSaved, onClose }: { fact: Fact; application: string; onSaved: (file: ApplicationDetail) => void; onClose: () => void }) {
  const [value, setValue] = useState(fact.value === null ? '' : String(Number(fact.value)))
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const whole = isCount(fact.key), typed = plain(value)
  const wrong = !(whole ? /^\d{1,4}$/ : fact.key === 'average_balance' ? /^-?\d{1,12}(\.\d{1,2})?$/ : /^\d{1,12}(\.\d{1,2})?$/).test(typed)
  const asRead = !wrong && fact.extracted_value !== null && Number(typed) === Number(fact.extracted_value)
  const waiting = fact.differences.filter(d => !d.settled)
  const save = useAction(async () => onSaved(await sendBody<ApplicationDetail>('PUT', `/applications/${application}/facts/${fact.key}`, { ...(!asRead && { value: typed }), reason: reason.trim() })))
  const submit = (event: FormEvent) => { event.preventDefault(); setChecked(true); if (!wrong && reason.trim().length >= 3) save.run() }
  return <form onSubmit={submit} noValidate aria-label={`Correct ${factNames[fact.key].toLowerCase()}`} className="mt-4 space-y-4 rounded-md border border-line bg-paper p-4">
    <div className="grid items-start gap-4 sm:grid-cols-[11rem_1fr]">
      <Field label={whole ? fact.key === 'bounce_count' ? 'Correct number' : 'Correct months' : 'Correct amount (₹)'} inputMode={whole ? 'numeric' : 'decimal'} autoComplete="off" autoFocus value={value} onChange={e => setValue(e.target.value)}
        error={checked && wrong ? whole ? 'Enter a whole number.' : 'Enter an amount, such as 60,000.' : undefined} />
      <TextArea label="Reason" rows={2} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} hint="Kept in the audit history." error={checked && reason.trim().length < 3 ? 'Say why, in a few words.' : undefined} /></div>
    <p className="text-sm text-soft">{waiting.length > 0 && `This settles ${waiting.length === 1 ? 'the difference' : 'the differences'} listed above, and no others. `}The figure read from the documents is kept, and the policy is checked again.</p>
    {save.error && <ErrorState>{save.error}</ErrorState>}
    <div className="flex flex-wrap gap-2"><Button type="submit" busy={save.busy}>{asRead ? 'Confirm as read' : 'Save correction'}</Button><Button variant="quiet" onClick={onClose}>Cancel</Button></div>
  </form>
}

function Item({ fact, file, editable, active, onOpen, onSaved }: { fact: Fact; file: ApplicationDetail; editable: boolean; active?: Evidence; onOpen: (source: Source) => void; onSaved: (file: ApplicationDetail) => void }) {
  const [editing, setEditing] = useState(false), heading = useRef<HTMLHeadingElement>(null)
  const close = () => { heading.current?.focus(); setEditing(false) } // the form is about to go, and would take the focus with it
  const { icon: Icon, tone, label } = states[fact.status === 'verified' && fact.differences.some(d => !d.settled) ? 'disputed' : fact.status], name = factNames[fact.key], set = fact.status === 'officer_confirmed'
  const changed = set && fact.value !== fact.extracted_value
  return <li className="py-6"><article aria-label={name}>
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
      <div><h3 ref={heading} tabIndex={-1} className="text-sm font-medium text-soft">{name}</h3>
        <p key={fact.value} className={'fade mt-0.5 text-2xl font-semibold tracking-tight ' + (fact.value === null ? 'text-soft' : '')}>{factValue(fact.key, fact.value)}</p></div>
      <div className="flex items-center gap-3"><span className={'inline-flex items-center gap-1.5 text-sm font-semibold ' + tone}><Icon size={16} strokeWidth={2.25} aria-hidden />{label}</span>
        {editable && !editing && <Button variant="outline" onClick={() => setEditing(true)} aria-label={`${fact.value === null ? 'Enter' : 'Correct'} ${name.toLowerCase()}`}>{fact.value === null ? 'Enter value' : 'Correct'}</Button>}</div></div>
    <p className="mt-1 max-w-prose text-sm text-soft">{factBasis[fact.key]}</p>
    {fact.value === null && fact.reason && <p className="mt-2 text-sm text-refer first-letter:uppercase">{fact.reason}.</p>}
    {fact.differences.map(d => <p key={d.message} className={'mt-2 flex items-start gap-2 text-sm ' + (d.settled ? 'text-soft' : 'font-medium text-refer')}>
      {d.settled ? <Check size={16} className="mt-0.5 shrink-0 text-approve" aria-hidden /> : <CircleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />}<span>{d.message}{d.settled && ' Settled by the officer.'}</span></p>)}
    {set && fact.correction && <p className="mt-3 border-l-2 border-[#b07a1c] pl-3 text-sm">{changed ? <>Read from the documents as <strong className="font-semibold">{factValue(fact.key, fact.extracted_value)}</strong>. Corrected</> : 'Confirmed as read'} on {time(fact.correction.created_at)}: {fact.correction.reason}</p>}
    {fact.needs_confirmation && fact.correction && <p className="mt-3 text-sm font-medium text-refer">An earlier correction to {factValue(fact.key, fact.correction.corrected_value)} no longer applies, because the documents or details now read differently. Check this figure again.</p>}
    {editing && <Correct fact={fact} application={file.application.id} onClose={close} onSaved={f => { close(); onSaved(f) }} />}
    {fact.evidence.length > 0 && <div className="mt-4"><p className="text-sm font-medium">{plural(fact.evidence.length, 'line')} read by AI</p><Quotes items={fact.evidence} documents={file.documents} active={active} onOpen={onOpen} /></div>}
  </article></li>
}

export function Facts({ file, active, onOpen, onSaved }: { file: ApplicationDetail; active?: Evidence; onOpen: (source: Source) => void; onSaved: (file: ApplicationDetail) => void }) {
  const { assessment: a } = file, names = new Map(file.documents.map(d => [d.id, d.filename]))
  if (!a) return null
  return <section><SectionHead title="Extracted facts"><p>AI reads lines from the documents, and code checks that each one is really on the page. Every figure is then worked out from those lines by fixed formulas. Choose a line to see it on its page.</p>
    <p className="mt-2 flex flex-wrap items-center gap-x-2"><Origin from="ai" /><span>Model: {a.model}</span></p></SectionHead>
    {a.instruction_evidence.length > 0 && <div className="mb-5 rounded-md bg-refer-tint px-4 py-3 text-sm text-refer"><p className="font-semibold">A document contains text that tries to instruct the reader.</p>
      <p>It had no effect on the figures or the policy. Correcting a figure does not settle it.</p><div className="text-ink"><Quotes items={a.instruction_evidence} documents={file.documents} active={active} onOpen={onOpen} /></div></div>}
    {a.problems.length > 0 && <div className="mb-5 rounded-md bg-refer-tint px-4 py-3 text-sm text-refer"><p className="font-semibold">Some parts could not be read reliably</p>
      <ul className="mt-1 list-disc space-y-1 pl-5">{a.problems.map((p, i) => <li key={i} className="wrap-anywhere">{names.get(p.document) ?? 'Removed document'}: {p.message}</li>)}</ul></div>}
    <ul className="divide-y divide-line border-y border-line">{file.facts.map(f => <Item key={f.key} fact={f} file={file} editable={file.application.status === 'assessed'} active={active} onOpen={onOpen} onSaved={onSaved} />)}</ul>
  </section>
}
