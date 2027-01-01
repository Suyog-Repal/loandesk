import { Link } from 'react-router'
import type { Assessment } from '../../lib/api'
import { plural } from '../../lib/format'
import { RecommendationMark, RuleMark } from '../ui/Marks'
import { Origin, SectionHead } from './Origin'

const why = { APPROVE: 'All nine rules passed.', REFER: 'No rule rejects, but at least one needs a person to look.', REJECT: 'At least one rule rejects. One is enough.' }
const columns = '@3xl:grid-cols-[2.5rem_9rem_minmax(0,1fr)_minmax(0,1fr)_7rem]'

export function PolicyChecks({ assessment: a }: { assessment: Assessment }) {
  const open = a.rules.filter(r => r.result !== 'PASS').length
  return <section className="@container"><SectionHead title="Policy checks"><p>The <Link to="/policy" className="font-medium text-plum underline underline-offset-4">synthetic policy {a.policy_version}</Link>, applied by code. All nine rules are always checked.</p><p className="mt-2"><Origin from="code" /></p></SectionHead>
    <p key={a.id} className="appear mb-6 flex flex-wrap items-center gap-x-2 gap-y-1 border-y border-line py-4"><span className="font-semibold">Policy suggests</span><span className="text-lg"><RecommendationMark value={a.recommendation} /></span>
      <span className="text-sm text-soft">{why[a.recommendation]} {open > 0 && `${plural(open, 'rule')} did not pass.`}</span></p>
    <div aria-hidden className={'hidden gap-x-5 border-b border-line pb-2 text-[0.8125rem] font-medium text-soft @3xl:grid ' + columns}><span>ID</span><span>Rule</span><span>Requirement</span><span>Actual</span><span>Result</span></div>
    <ul className="divide-y divide-line border-b border-line text-sm @max-3xl:border-t">{a.rules.map(r => <li key={r.rule_id} className={'grid grid-cols-[2.5rem_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1.5 py-4 @3xl:gap-x-5 ' + columns}>
      <span className="font-semibold text-soft">{r.rule_id}</span><h3 className="font-semibold">{r.name}</h3>
      <p className="@max-3xl:col-span-2 @max-3xl:col-start-2 @max-3xl:row-start-2"><span className="text-soft @3xl:sr-only">Requirement: </span>{r.threshold ?? 'See below'}</p>
      <p className="@max-3xl:col-span-2 @max-3xl:col-start-2 @max-3xl:row-start-3"><span className="text-soft @3xl:sr-only">Actual: </span>{r.actual ?? (r.threshold ? 'Not available' : 'See below')}</p>
      <span className="@max-3xl:col-start-3 @max-3xl:row-start-1"><RuleMark value={r.result} /></span>
      <p className="col-span-2 col-start-2 max-w-prose text-soft @3xl:col-span-4 @3xl:col-start-2">{r.explanation}</p></li>)}</ul>
  </section>
}
