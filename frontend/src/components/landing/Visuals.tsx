import { Calculator, Check, CircleAlert, CornerUpRight, FileText } from 'lucide-react'
import { example as e } from '../../lib/example'
import { inr } from '../../lib/format'
import { FoirTrack } from '../ui/FoirTrack'
import { RecommendationMark, StatusMark } from '../ui/Marks'

const mark = 'bg-[#f2c14e]/35'
const money = (n: number) => (n < 0 ? '−' : '') + Math.abs(n).toLocaleString('en-IN')
const Found = () => <span className="inline-flex items-center gap-1 text-xs font-semibold text-approve"><Check size={13} strokeWidth={2.5} aria-hidden />Found on the page</span>

/** The workspace in miniature, drawn from the real result for one sample file. */
export function Showcase() {
  return <figure className="@container relative" role="img" aria-label={`A sample file in LoanDesk. ${e.name} declared no other loans. Existing EMIs show ${inr(e.existingEmis)}, linked to the highlighted loan payment on the bank statement. The system suggests Refer.`}>
    <div className="absolute inset-y-0 right-0 left-10 rounded-2xl bg-shell sm:left-16" />
    <div className="relative py-8 pr-5 sm:py-11 sm:pr-10">
      <div className="overflow-hidden rounded-xl bg-paper shadow-[0_1px_0_rgb(255_255_255/.5)_inset,0_30px_50px_-20px_rgb(20_8_17/.55),0_4px_12px_rgb(20_8_17/.18)] ring-1 ring-ink/10">
        <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-3.5">
          <div className="min-w-0"><p className="truncate font-semibold">{e.name}</p><p className="text-xs text-soft">{inr(e.requested)} over {e.tenure} months</p></div>
          <span className="text-[0.8125rem]"><StatusMark status="assessed" outcome={null} /></span></div>
        <div className="grid @md:grid-cols-[10.5rem_minmax(0,1fr)] @xl:grid-cols-[12rem_minmax(0,1fr)]">
          <div className="divide-y divide-line @md:border-r @md:border-line">
            <div className="px-5 py-3.5 @max-md:hidden"><p className="text-xs text-soft">Monthly income</p><p className="my-0.5 text-lg font-semibold tracking-tight">{inr(e.income)}</p><Found /></div>
            <div className="bg-tint px-5 py-3.5 shadow-[inset_3px_0_var(--color-plum)]"><p className="text-xs text-soft">Existing EMIs</p><p className="my-0.5 text-lg font-semibold tracking-tight">{inr(e.existingEmis)}</p>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-refer"><CircleAlert size={13} strokeWidth={2.5} aria-hidden />Not declared</span></div>
            <div className="px-5 py-3.5 @max-md:hidden"><p className="text-xs text-soft">Average balance</p><p className="my-0.5 text-lg font-semibold tracking-tight">{inr(e.balance)}</p><span className="inline-flex items-center gap-1 text-xs font-semibold"><Calculator size={13} strokeWidth={2.25} aria-hidden />Calculated, no AI</span></div>
            <div className="px-5 pt-3.5 pb-5 @max-md:hidden"><p className="text-xs text-soft">FOIR</p><FoirTrack value={e.foir} limit={e.limit} over={false} /></div>
          </div>
          <div className="bg-[#e9e2dd] p-3.5 pb-20 @max-md:border-t @max-md:border-line @xl:p-5 @xl:pb-20">
            <p className="mb-2.5 flex items-center gap-1.5 text-xs font-medium text-soft"><FileText size={13} aria-hidden />bank-statement.pdf, page 1</p>
            <div className="divide-y divide-hair bg-white px-3 py-1 text-[0.6875rem] shadow-[0_1px_3px_rgb(53_32_47/.15)] @xl:text-xs">{e.rows.map(([day, text, amount]) => { const found = text.includes('EMI')
              return <div key={day} className={'flex items-center gap-3 py-2.5 ' + (found ? `found -mx-1.5 rounded-xs px-1.5 font-semibold outline-2 outline-plum ${mark}` : 'text-soft')}>
                <span className="w-[4.5rem] shrink-0 whitespace-nowrap tabular-nums @max-xl:hidden">{day}</span><span className="min-w-0 flex-1">{text}</span><span className="tabular-nums">{money(amount)}</span></div> })}</div></div>
        </div></div>
      <div className="settle absolute right-0 bottom-3 w-64 rounded-lg bg-paper p-4 shadow-[0_18px_32px_-12px_rgb(20_8_17/.55),0_2px_6px_rgb(20_8_17/.2)] ring-1 ring-ink/10 sm:right-4 sm:bottom-5">
        <p className="flex items-center justify-between gap-2 text-sm"><span className="text-soft">System suggests</span><RecommendationMark value="REFER" /></p>
        <p className="mt-1.5 text-[0.8125rem] leading-snug font-medium">{e.finding}</p></div>
    </div>
  </figure>
}

const quotes = [
  ['Net pay (INR) 52,000.00', 'salary-slip-2026-12.pdf, page 1'],
  ['30-12-2026 SALARY BHIMA PHARMA 52,000.00 96,500.00', 'bank-statement.pdf, page 1'],
]
export function Evidence() {
  return <div><div className="flex flex-wrap items-end justify-between gap-2"><div><p className="text-[0.8125rem] text-soft">Net monthly income</p><p className="text-3xl font-semibold tracking-tight">{inr(e.income)}</p></div><Found /></div>
    <ul className="mt-4 space-y-2">{quotes.map(([quote, where], i) => <li key={quote} className={'border-l-2 py-2 pr-3 pl-3.5 ' + (i ? 'border-line bg-ground/50' : 'border-plum bg-tint')}><q className="block font-doc text-[0.9375rem] leading-snug">{quote}</q><span className="text-xs text-soft">{where}</span></li>)}</ul></div>
}

/** The December salary slip, with the parts LoanDesk reads marked. It runs off the bottom of its tile. */
export function Slip() {
  const field = (name: string, value: string) => <div key={name}><dt className="text-soft">{name}</dt><dd className="mt-0.5"><span className={'rounded-xs px-1 py-0.5 font-medium -mx-1 ' + mark}>{value}</span></dd></div>
  return <div className="rounded-t-md border-t-4 border-[#1f4a6b] bg-white px-5 pt-4 pb-6 shadow-[0_8px_28px_-6px_rgb(53_32_47/.28)] ring-1 ring-ink/8">
    <p className="text-sm font-semibold">{e.employer}</p><p className="text-xs text-soft">Salary slip for December 2026</p>
    <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-xs">{[['Employee name', e.name], ['Employer', e.employer], ['Date of joining', e.joined], ['Salary account', 'XXXXXXXX' + e.account]].map(([k, v]) => field(k!, v!))}</dl>
    <p className={'mt-4 flex justify-between rounded-xs px-2.5 py-2 text-sm font-semibold outline-2 outline-plum ' + mark}><span>Net pay (INR)</span><span>52,000.00</span></p></div>
}

export function Working() {
  return <div><dl className="text-sm">{[['Existing EMIs', inr(e.existingEmis)], ['Proposed EMI', '+ ' + inr(e.proposedEmi)], ['Monthly income', '÷ ' + inr(e.income)]].map(([k, v]) => <div key={k} className="flex justify-between gap-3 py-1.5"><dt className="text-soft">{k}</dt><dd className="font-semibold tabular-nums">{v}</dd></div>)}</dl>
    <div className="mt-2 border-t border-ink/70 pt-3"><p className="flex items-baseline justify-between"><span className="text-sm font-semibold">FOIR</span><span className="text-2xl font-semibold tracking-tight">{e.foir}%</span></p>
      <div aria-hidden className="relative mt-2 h-2 rounded-full bg-line/80"><span className="draw absolute inset-y-0 left-0 rounded-full bg-plum" style={{ width: e.foir + '%' }} /><span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: e.limit + '%' }} /></div>
      <p className="mt-2 text-center text-xs text-soft">Limit {e.limit}%</p></div></div>
}

export function Rules() {
  return <ul className="grid grid-cols-3 gap-1.5 max-xl:tracking-tight">{e.rules.map(([name, result]) => { const pass = result === 'PASS', Icon = pass ? Check : CornerUpRight
    return <li key={name} className={'rounded-md px-2.5 py-2.5 text-xs font-medium lg:max-xl:px-1.5 lg:max-xl:text-[0.6875rem] ' + (pass ? 'bg-ground/70' : 'bg-refer-tint text-refer ring-1 ring-[#b07a1c]/50')}><Icon size={15} strokeWidth={2.5} className={'mb-1.5 ' + (pass ? 'text-approve' : '')} aria-hidden />{name}<span className="sr-only">: {pass ? 'pass' : 'refer'}</span></li> })}</ul>
}

export function Suggestion() {
  return <div className="rounded-lg bg-paper p-4 text-ink"><p className="flex items-center justify-between gap-2 text-sm"><span className="text-soft">System suggests</span><RecommendationMark value="REFER" /></p>
    <p className="mt-3 border-t border-line pt-3 text-sm"><strong className="font-semibold">Consistency.</strong> {e.finding}</p>
    <p className="mt-2 text-sm text-soft">The other eight rules pass, so this is the one point left to settle.</p></div>
}
