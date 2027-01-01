import type { ReactNode } from 'react'
import type { ApplicationDetail, FactKey, Policy } from '../../lib/api'
import { factNames, factValue } from '../../lib/facts'
import { inr } from '../../lib/format'
import { FoirTrack } from '../ui/FoirTrack'
import { Origin, SectionHead } from './Origin'

const used: FactKey[] = ['net_monthly_income', 'existing_emis', 'average_balance', 'bounce_count']
const money = (value: string | null) => value === null ? 'Not available' : inr(value)

function Line({ label, value, how, children }: { label: string; value?: string; how: ReactNode; children?: ReactNode }) {
  return <div className="grid gap-x-6 gap-y-1 py-4 sm:grid-cols-[minmax(0,1fr)_11rem]"><dt><span className="font-semibold">{label}</span><span className="mt-0.5 block text-sm text-soft">{how}</span></dt>
    <dd className={'sm:text-right ' + (value === 'Not available' ? 'text-soft' : 'text-lg font-semibold')}>{children ?? value}</dd></div>
}

export function Financials({ file, policy }: { file: ApplicationDetail; policy?: Policy }) {
  const a = file.assessment
  if (!a) return null
  const c = a.calculations, fact = (key: FactKey) => file.facts.find(f => f.key === key), emis = fact('existing_emis')?.value ?? null
  const { requested_amount, tenure_months } = file.application
  const p = policy?.version === a.policy_version ? policy : undefined // formulas are described only with the limits that were used
  return <section><SectionHead title="Financial assessment">Fixed formulas work out every figure here. AI only read the document lines they start from.</SectionHead>
    <h3 className="mb-2 font-semibold">Figures used</h3>
    <dl className="grid grid-cols-2 gap-x-6 gap-y-5 border-y border-line py-5 lg:grid-cols-4">{used.map(key => { const f = fact(key), value = f?.value ?? null
      return <div key={key}><dt className="text-sm text-soft">{factNames[key]}</dt><dd className={'mt-0.5 font-semibold ' + (value === null ? 'text-soft' : 'text-xl')}>{factValue(key, value)}</dd>
        <dd className="mt-1">{value !== null && <Origin from={f?.status === 'officer_confirmed' ? 'officer' : 'derived'} />}</dd></div> })}</dl>
    <div className="mt-9 mb-1 flex flex-wrap items-baseline justify-between gap-2"><h3 className="font-semibold">Results</h3><Origin from="code" /></div>
    <dl className="divide-y divide-line border-y border-line">
      <Line label="Proposed EMI" value={money(c.proposed_emi)} how={`${inr(requested_amount)} over ${tenure_months} months${p ? ` at ${Number(p.annual_rate_percent)}% a year, reducing balance` : ''}.`} />
      <Line label="FOIR" value={c.foir_percent === null ? 'Not available' : undefined}
        how={emis !== null && c.proposed_emi && c.net_monthly_income ? `(${inr(emis)} existing + ${inr(c.proposed_emi)} proposed) ÷ ${inr(c.net_monthly_income)} income.` : 'Existing and proposed EMIs, as a share of monthly income.'}>
        {c.foir_percent !== null && <FoirTrack value={c.foir_percent} limit={p && String(Number(p.max_foir_percent))} over={a.rules.some(r => r.rule_id === 'R3' && r.result !== 'PASS')} />}</Line>
      <Line label="Affordable amount" value={money(c.affordable_amount)} how={`The largest loan over ${tenure_months} months that keeps FOIR within ${p ? Number(p.max_foir_percent) + '%' : 'the limit'}.`} />
      <Line label="Eligible amount" value={money(c.eligible_amount)} how={`The lowest of the affordable amount, ${p ? Number(p.max_income_multiple) + ' times' : 'a multiple of'} monthly income and the ${inr(requested_amount)} requested.`} />
    </dl>
    {a.observations.length > 0 && <><h3 className="mt-9 mb-1 font-semibold">Points to look at</h3><p className="mb-3 text-sm text-soft">Patterns in the statement. They do not affect the result.</p>
      <ul className="list-disc space-y-1.5 pl-5 text-sm">{a.observations.map(o => <li key={o}>{o}</li>)}</ul></>}
  </section>
}
