import type { ReactNode } from 'react'
import { Check, CornerUpRight, X } from 'lucide-react'
import { ErrorState, Skeleton } from '../components/ui/States'
import type { Policy } from '../lib/api'
import { inr } from '../lib/format'
import { policyRules } from '../lib/policy'
import { useApi, useTitle } from '../lib/useApi'

const columns = '@3xl:grid-cols-[2.5rem_minmax(0,1.3fr)_minmax(0,1.2fr)_minmax(0,1fr)]'
const outcomes: { icon: typeof Check; tone: string; label: string; text: string }[] = [
  { icon: X, tone: 'text-reject', label: 'Reject', text: 'if any rule rejects. One is enough, and it must rest on figures that are not in dispute.' },
  { icon: CornerUpRight, tone: 'text-refer', label: 'Refer', text: 'if no rule rejects, but any rule refers or could not be checked.' },
  { icon: Check, tone: 'text-approve', label: 'Approve', text: 'only if all nine rules pass.' },
]
const Term = ({ name, children }: { name: string; children: ReactNode }) => <div className="grid gap-x-8 gap-y-1 py-3.5 sm:grid-cols-[12rem_minmax(0,1fr)]"><dt className="font-semibold">{name}</dt><dd className="max-w-prose text-soft">{children}</dd></div>

function Body({ policy: p }: { policy: Policy }) {
  const foir = Number(p.max_foir_percent)
  return <div className="space-y-12">
    <dl className="flex flex-wrap gap-x-12 gap-y-4 border-y border-line py-4 text-sm">{[['Version', p.version], ['Product', 'Unsecured personal loan, salaried applicants'], ['Interest rate', `${Number(p.annual_rate_percent)}% a year, reducing balance`], ['Tenure', `${p.min_tenure_months} to ${p.max_tenure_months} months`]].map(([k, v]) =>
      <div key={k}><dt className="text-soft">{k}</dt><dd className="font-semibold">{v}</dd></div>)}</dl>
    <section aria-labelledby="rules" className="@container"><h2 id="rules" className="text-xl font-semibold">The nine rules</h2>
      <p className="mt-1 mb-5 max-w-prose text-sm text-soft">Every rule is checked on every file, even after one rejects. A value exactly on a limit passes.</p>
      <div aria-hidden className={'hidden gap-x-6 border-b border-line pb-2 text-[0.8125rem] font-medium text-soft @3xl:grid ' + columns}><span>ID</span><span>Rule</span><span>Passes when</span><span>Otherwise</span></div>
      <ol className="divide-y divide-line border-b border-line text-sm @max-3xl:border-t">{policyRules(p).map(r => <li key={r.id} id={r.id} className={'grid scroll-mt-20 grid-cols-[2.5rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 py-4 @3xl:gap-x-6 ' + columns}>
        <span className="font-semibold text-soft">{r.id}</span>
        <div><h3 className="font-semibold">{r.name}</h3><p className="text-soft">{r.asks}</p></div>
        <p className="font-medium @max-3xl:col-start-2"><span className="font-normal text-soft @3xl:sr-only">Passes when: </span>{r.threshold}</p>
        <p className={'@max-3xl:col-start-2 ' + (r.result === 'REJECT' ? 'text-reject' : r.result === 'REFER' ? 'text-refer' : 'text-ink')}><span className="text-soft @3xl:sr-only">Otherwise: </span>{r.otherwise}</p></li>)}</ol></section>
    <section aria-labelledby="outcome"><h2 id="outcome" className="text-xl font-semibold">From nine results to one suggestion</h2>
      <ul className="mt-4 divide-y divide-line border-y border-line">{outcomes.map(({ icon: Icon, tone, label, text }) => <li key={label} className="flex flex-wrap items-center gap-x-3 py-3"><span className={'inline-flex w-24 items-center gap-1.5 font-semibold ' + tone}><Icon size={16} strokeWidth={2.25} aria-hidden />{label}</span><span className="min-w-0 flex-1 basis-56 text-sm text-soft">{text}</span></li>)}</ul>
      <p className="mt-4 max-w-prose text-sm">This is a suggestion. The credit officer makes the decision, and may decide differently with a written reason.</p></section>
    <section aria-labelledby="terms"><h2 id="terms" className="text-xl font-semibold">How the figures are worked out</h2>
      <dl className="mt-4 divide-y divide-line border-y border-line text-sm">
        <Term name="Period covered">The {p.statement_months} complete calendar months before the application date.</Term>
        <Term name="Monthly income">The lower of two averages over those months: net pay on the salary slips, and salary credits in the bank statement.</Term>
        <Term name="Existing EMIs">EMIs paid in the last statement month, once per loan, plus declared EMIs with no matching payment.</Term>
        <Term name="Proposed EMI">The standard reducing-balance instalment at {Number(p.annual_rate_percent)}% a year, rounded to the nearest rupee.</Term>
        <Term name="FOIR">Existing EMIs plus the proposed EMI, divided by monthly income.</Term>
        <Term name="Affordable amount">The largest multiple of {inr(p.loan_amount_step)} whose EMI keeps FOIR at or below {foir}%.</Term>
        <Term name="Eligible amount">The lowest of the affordable amount, {Number(p.max_income_multiple)} times monthly income and the amount requested, rounded down to {inr(p.loan_amount_step)}.</Term>
        <Term name="Missing figures">Shown as “Not available” and never treated as zero. The rules that need them are not checked, and the file is referred.</Term>
      </dl></section>
  </div>
}

export function LendingPolicy() {
  useTitle('Lending policy')
  const { data, error, reload } = useApi<Policy>('/policy')
  return <><h1 className="text-3xl font-semibold tracking-tight">Lending policy</h1>
    <p className="mt-2 mb-8 max-w-prose text-soft">{data?.notice ?? 'Synthetic policy for demonstration only.'}</p>
    {data ? <Body policy={data} /> : error ? <ErrorState onRetry={reload}>{error}</ErrorState> : <Skeleton rows={9} label="Loading the lending policy" />}</>
}
