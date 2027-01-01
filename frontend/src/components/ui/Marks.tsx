import { Check, CircleAlert, CircleDashed, CircleMinus, Clock, CornerUpRight, LoaderCircle, X } from 'lucide-react'
import type { ApplicationSummary, Outcome, RuleResult } from '../../lib/api'

type Icon = typeof Check
function Mark({ icon: Icon, tone, label, spin }: { icon: Icon; tone: string; label: string; spin?: boolean }) {
  return <span className={'inline-flex items-center gap-1.5 font-semibold whitespace-nowrap ' + tone}><Icon size={16} strokeWidth={2.25} className={'shrink-0 ' + (spin ? 'motion-safe:animate-spin' : '')} aria-hidden />{label}</span>
}

const outcomes: Record<Outcome, { icon: Icon; tone: string; done: string; verb: string }> = {
  APPROVE: { icon: Check, tone: 'text-approve', done: 'Approved', verb: 'Approve' },
  REFER: { icon: CornerUpRight, tone: 'text-refer', done: 'Referred', verb: 'Refer' },
  REJECT: { icon: X, tone: 'text-reject', done: 'Rejected', verb: 'Reject' },
}
/** What the officer decided, in the past tense. */
export const DecisionMark = ({ value }: { value: Outcome }) => <Mark icon={outcomes[value].icon} tone={outcomes[value].tone} label={outcomes[value].done} />
/** What the policy suggests. Worded as an action still to be taken. */
export const RecommendationMark = ({ value }: { value: Outcome }) => <Mark icon={outcomes[value].icon} tone={outcomes[value].tone} label={outcomes[value].verb} />

const waiting = {
  draft: { icon: CircleDashed, tone: 'text-soft', label: 'Not processed' },
  processing: { icon: LoaderCircle, tone: 'text-plum', label: 'Processing', spin: true },
  assessed: { icon: Clock, tone: 'text-ink', label: 'Ready to decide' },
  failed: { icon: CircleAlert, tone: 'text-reject', label: 'Processing failed' },
}
export function StatusMark({ status, outcome }: Pick<ApplicationSummary, 'status' | 'outcome'>) {
  if (status === 'decided') return outcome && <DecisionMark value={outcome} />
  return <Mark {...waiting[status]} />
}

const results: Record<RuleResult, { icon: Icon; tone: string; label: string }> = {
  PASS: { icon: Check, tone: 'text-approve', label: 'Pass' },
  REFER: { icon: CornerUpRight, tone: 'text-refer', label: 'Refer' },
  REJECT: { icon: X, tone: 'text-reject', label: 'Reject' },
  NOT_EVALUATED: { icon: CircleMinus, tone: 'text-soft', label: 'Not checked' },
}
export const RuleMark = ({ value }: { value: RuleResult }) => <Mark {...results[value]} />
