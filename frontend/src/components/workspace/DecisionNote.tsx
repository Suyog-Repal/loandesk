import type { ApplicationDetail } from '../../lib/api'
import { DecisionMark } from '../ui/Marks'
import { Origin, SectionHead } from './Origin'

const Paper = ({ text }: { text: string }) => <p className="max-w-[46rem] border-l-2 border-plum bg-paper px-5 py-4 font-doc text-[1.0625rem] leading-relaxed whitespace-pre-line wrap-anywhere">{text}</p>

export function DecisionNote({ file: { assessment: a, officer_note, decision } }: { file: ApplicationDetail }) {
  if (!a) return null
  const ai = a.note_source === 'model'
  return <section><SectionHead title="Decision note">
    <p>{ai ? 'AI wrote the explanation from the finished policy results. Code wrote the outcome and the key figures, and checked every number in the text.' : `No AI draft was used, so this note comes from a fixed template.${a.note_fallback_reason ? ` Reason: ${a.note_fallback_reason.replace(/\.$/, '')}.` : ''}`}</p>
    <p className="mt-2"><Origin from={ai ? 'written' : 'code'} /></p></SectionHead>
    {decision && <div className="mb-8"><p className="mb-3 flex flex-wrap items-center gap-2">Final decision: <DecisionMark value={decision.outcome} /></p>{decision.override_reason && <p className="mb-3 text-sm">Reason for differing from the policy: {decision.override_reason}</p>}<Paper text={decision.final_note} /></div>}
    {(decision || officer_note) && <h3 className="mb-2 font-semibold">Drafted note</h3>}<Paper text={a.draft_note} />
    {officer_note && !decision && <><h3 className="mt-8 mb-2 font-semibold">Officer's note</h3>{!officer_note.is_current && <p className="mb-3 text-sm text-refer">Written for an earlier result.</p>}<Paper text={officer_note.text} /></>}
  </section>
}
