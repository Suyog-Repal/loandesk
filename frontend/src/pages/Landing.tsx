import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Calculator, CircleAlert, Menu, ScanText, UserRound, X } from 'lucide-react'
import { Link } from 'react-router'
import { ButtonLink } from '../components/ui/Button'
import { FoirTrack } from '../components/ui/FoirTrack'
import { RecommendationMark, RuleMark } from '../components/ui/Marks'
import { Reveal } from '../components/ui/Reveal'
import { example as e } from '../lib/example'
import { inr } from '../lib/format'

const sections = [
  { href: '#how-it-works', label: 'How it works' },
  { href: '#capabilities', label: 'Capabilities' },
  { href: '#responsible-ai', label: 'Responsible AI' },
]
const wide = 'mx-auto w-full max-w-[76rem] px-5 sm:px-8'
const heading = 'text-3xl font-semibold tracking-tight text-balance sm:text-4xl'
const TryDemo = ({ className = '' }: { className?: string }) => <ButtonLink to="/dashboard" className={className}>Try Demo</ButtonLink>
const Brand = () => <a href="#top" className="flex items-center gap-2.5 text-lg font-semibold tracking-tight"><img src="/logo.svg" alt="" className="size-7 rounded-md ring-1 ring-line" />LoanDesk</a>

function Header() {
  const [open, setOpen] = useState(false), toggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') { setOpen(false); toggle.current?.focus() } }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])
  return <header className="sticky top-0 z-10 border-b border-line bg-ground">
    <div className={wide + ' flex h-16 items-center gap-8'}>
      <Brand />
      <nav aria-label="Main" className="flex gap-7 max-md:hidden">{sections.map(s =>
        <a key={s.href} href={s.href} className="relative py-2 text-sm font-medium text-soft transition-colors after:absolute after:inset-x-0 after:bottom-1 after:h-px after:origin-left after:scale-x-0 after:bg-plum after:transition-transform after:duration-200 hover:text-ink hover:after:scale-x-100">{s.label}</a>)}</nav>
      {/* Account actions. Sign-in will sit beside Try Demo. */}
      <div className="ml-auto flex items-center gap-2.5">
        <TryDemo />
        <button ref={toggle} type="button" aria-expanded={open} aria-controls="menu" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)} className="-mr-2 grid size-10 place-items-center rounded-md hover:bg-ink/5 md:hidden">{open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}</button>
      </div>
    </div>
    <div id="menu" inert={!open} className={'absolute inset-x-0 top-full grid overflow-hidden bg-ground transition-[grid-template-rows,box-shadow] duration-250 ease-out md:hidden ' + (open ? 'grid-rows-[1fr] shadow-[0_1px_0_var(--color-line),0_16px_24px_-16px_rgb(53_32_47/.35)]' : 'grid-rows-[0fr]')}>
      <nav aria-label="Menu" className="min-h-0 overflow-hidden"><ul className="divide-y divide-line px-5 pb-3">{sections.map(s => <li key={s.href}><a href={s.href} onClick={() => setOpen(false)} className="block py-3.5 font-medium">{s.label}</a></li>)}</ul></nav></div>
  </header>
}

function Hero() {
  return <section className={wide + ' pt-12 pb-16 sm:pt-16 lg:pt-20 lg:pb-24'}>
    <div className="enter grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] lg:items-end">
      <h1 className="max-w-[11em] text-[2.5rem] leading-[1.06] font-semibold tracking-[-0.03em] text-balance sm:text-6xl lg:text-[4.25rem]">See where every figure in a loan file came from</h1>
      <div>
        <p className="max-w-[56ch] text-lg text-soft">LoanDesk reads salary slips and bank statements, checks them against a lending policy and drafts a decision note. The credit officer decides, with the evidence on screen.</p>
        <div className="mt-6 flex items-center gap-4"><TryDemo className="min-h-12 px-7 text-base" /><p className="text-sm text-soft">No account needed</p></div>
      </div>
      <figure className="mt-6 lg:col-span-2 lg:mt-8">
        <picture>
          <source media="(max-width: 639px)" srcSet="/preview-phone.webp" width={780} height={1240} />
          <img src="/preview.webp" width={2560} height={1520} fetchPriority="high" className="h-auto w-full rounded-lg border border-[#cbbfc5] shadow-[0_28px_48px_-32px_rgb(53_32_47/.55)]"
            alt="The LoanDesk workspace for a sample applicant. Existing EMIs are ₹9,500, marked as sources disagree, with the bank statement line that shows the loan payment." />
        </picture>
        <figcaption className="mt-4 max-w-[70ch] text-sm text-soft">A sample file in LoanDesk. The applicant declared no other loans, and the bank statement shows one. The person, employer and bank are invented.</figcaption>
      </figure>
    </div>
  </section>
}

const people = { you: { icon: UserRound, label: 'You' }, ai: { icon: ScanText, label: 'AI, checked by code' }, code: { icon: Calculator, label: 'Code, no AI' } }
const steps: { title: string; by: keyof typeof people; text: string }[] = [
  { title: 'Upload documents', by: 'you', text: 'Add three salary slips and a bank statement as PDFs, with the details from the application.' },
  { title: 'Extract facts', by: 'ai', text: 'AI picks out the lines that matter. Code then confirms that each one is really on the page.' },
  { title: 'Assess lending policy', by: 'code', text: 'Fixed formulas work out the EMI, FOIR and eligible amount. Nine rules are checked on every file.' },
  { title: 'Review decision', by: 'you', text: 'Correct a figure, edit the note, then approve, refer or reject. Overriding the suggestion needs a reason.' },
]
function HowItWorks() {
  return <section id="how-it-works" aria-labelledby="how" className="scroll-mt-16 border-t border-line bg-paper py-16 lg:py-24"><div className={wide}>
    <h2 id="how" className={heading}>How it works</h2>
    <p className="mt-3 max-w-[60ch] text-soft">Four steps, and it is always clear who did each one.</p>
    <Reveal role="list" className="mt-10 grid gap-x-8 max-lg:gap-y-8 sm:grid-cols-2 lg:mt-14 lg:grid-cols-4">{steps.map(({ title, by, text }, i) => { const { icon: Icon, label } = people[by]
      return <div key={title} role="listitem" className={'border-t-2 pt-5 ' + (by === 'you' ? 'border-plum' : 'border-[#cdbfc8]')}>
        <h3 className="flex gap-2.5 text-lg font-semibold"><span className="text-plum">{i + 1}</span>{title}</h3>
        <p className="mt-2 text-[0.9375rem] text-soft">{text}</p>
        <p className={'mt-4 inline-flex items-center gap-1.5 text-sm font-semibold ' + (by === 'you' ? 'text-plum' : 'text-ink')}><Icon size={15} aria-hidden />{label}</p></div> })}</Reveal>
  </div></section>
}

function Capability({ title, text, className = '', children }: { title: string; text: string; className?: string; children: ReactNode }) {
  return <article className={'flex flex-col rounded-lg border border-line bg-paper p-5 transition-[transform,border-color] duration-200 ease-out hover:-translate-y-0.5 hover:border-plum/50 sm:p-7 ' + className}>
    <h3 className="text-xl font-semibold tracking-tight">{title}</h3><p className="mt-2 max-w-[58ch] text-[0.9375rem] text-soft">{text}</p><div className="mt-auto pt-6">{children}</div></article>
}

function Statement() {
  const money = (n: number) => Math.abs(n).toLocaleString('en-IN')
  return <table className="w-full text-[0.8125rem]"><caption className="sr-only">Lines from the bank statement</caption>
    <thead><tr className="border-b border-line text-left text-soft"><th scope="col" className="py-2 pr-3 pl-1.5 font-medium max-sm:hidden">Date</th><th scope="col" className="py-2 pr-3 font-medium max-sm:pl-1.5">Narration</th><th scope="col" className="py-2 pr-3 text-right font-medium">Amount</th><th scope="col" className="py-2 pr-1.5 text-right font-medium max-sm:hidden">Balance</th></tr></thead>
    <tbody className="divide-y divide-hair">{e.rows.map(([day, text, amount, balance]) => { const found = text.includes('EMI')
      return <tr key={day} className={found ? 'rounded-xs bg-[#f2c14e]/30 font-semibold outline-2 outline-plum' : 'text-soft'}><td className="py-2 pr-3 pl-1.5 whitespace-nowrap max-sm:hidden">{day}</td><td className="py-2 pr-3 max-sm:pl-1.5">{text}</td><td className="py-2 pr-3 text-right whitespace-nowrap tabular-nums">{amount < 0 && '−'}{money(amount)}</td><td className="py-2 pr-1.5 text-right tabular-nums max-sm:hidden">{money(balance)}</td></tr> })}</tbody></table>
}

const line = 'flex items-baseline justify-between gap-4 py-2'
function Capabilities() {
  return <section id="capabilities" aria-labelledby="what" className="scroll-mt-16 py-16 lg:py-24"><div className={wide}>
    <h2 id="what" className={heading}>One file, from page to suggestion</h2>
    <p className="mt-3 max-w-[62ch] text-soft">{e.name}, an invented applicant, asks for {inr(e.requested)} over {e.tenure} months and declares no other loans. This is what LoanDesk makes of the file.</p>
    <Reveal className="mt-10 grid gap-4 md:grid-cols-6 lg:mt-12 lg:gap-5">
      <Capability title="Document extraction" text="Reads the lines an officer would look for, in text PDFs of different layouts." className="md:col-span-6 lg:col-span-2">
        <dl className="divide-y divide-line border-y border-line text-sm">{[['Salary slips', 'Net pay for each month', 'Employer and joining date', 'Salary account'], ['Bank statement', 'Salary credits', 'EMIs and bounced payments', 'Every running balance']].map(([k, ...lines]) => <div key={k} className="py-3 max-lg:flex max-lg:flex-wrap max-lg:gap-x-6"><dt className="font-semibold max-lg:w-full">{k}</dt>{lines.map(l => <dd key={l} className="text-soft">{l}</dd>)}</div>)}</dl></Capability>
      <Capability title="Source evidence" text="Every extracted figure keeps the lines it came from. Choose one in the workspace to see it outlined on the original page." className="md:col-span-6 lg:col-span-4">
        <div className="grid items-center gap-x-8 gap-y-5 sm:grid-cols-[11rem_minmax(0,1fr)]">
          <div><p className="text-sm font-medium text-soft">Existing EMIs</p><p className="text-3xl font-semibold tracking-tight">{inr(e.existingEmis)}</p>
            <p className="mt-2 flex items-start gap-1.5 text-sm font-medium text-refer"><CircleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />{e.finding}</p></div>
          <Statement /></div></Capability>
      <Capability title="Exact calculations" text="Code does the arithmetic with fixed formulas. The same inputs always give the same result." className="md:col-span-6 lg:col-span-3">
        <dl className="divide-y divide-line border-t border-line text-sm">{[['Existing EMIs', inr(e.existingEmis)], ['Plus the proposed EMI', inr(e.proposedEmi)], ['Divided by monthly income', inr(e.income)]].map(([k, v]) => <div key={k} className={line}><dt className="text-soft">{k}</dt><dd className="font-semibold tabular-nums">{v}</dd></div>)}</dl>
        <div className="border-t border-ink pt-3"><p className="mb-1 text-sm text-soft">FOIR, the share of income going to EMIs. The limit is {e.limit}%.</p><FoirTrack value={e.foir} limit={e.limit} over={false} /></div></Capability>
      <Capability title="Policy checks" text="Nine rules, all checked on every file, each with its limit and the figure it was given." className="md:col-span-6 lg:col-span-3">
        <ul className="divide-y divide-line border-y border-line text-sm sm:columns-2 sm:gap-x-8 sm:divide-y-0">{e.rules.map(([name, result]) => <li key={name} className="flex break-inside-avoid items-center justify-between gap-4 py-2"><span>{name}</span><RuleMark value={result} /></li>)}</ul></Capability>
      <Capability title="Explained suggestions" text="A suggestion always names the rules behind it. Approve needs all nine to pass, and one open question is enough to refer." className="md:col-span-6">
        <div className="grid gap-x-12 gap-y-4 border-t border-line pt-5 sm:grid-cols-[auto_minmax(0,1fr)]"><p className="flex items-center gap-2 text-lg"><span className="text-base text-soft">System suggests</span><RecommendationMark value="REFER" /></p>
          <p className="sm:border-l sm:border-line sm:pl-12"><strong className="font-semibold">Consistency.</strong> {e.finding} Income, FOIR and the other rules pass, so the officer has one thing to ask about.</p></div></Capability>
    </Reveal>
  </div></section>
}

const principles = [
  ['A person decides', 'The system suggests and the officer records the decision. Nothing is preselected, an override needs a written reason, and corrections and decisions stay in the file’s history.'],
  ['The working is visible', 'AI never calculates a figure or chooses the outcome. Formulas and limits are published in the app. A figure that cannot be found is shown as not available, never guessed.'],
  ['The data is synthetic', 'Every applicant, employer and bank is invented, and so is the lending policy. Please do not upload real documents, or use LoanDesk for real credit decisions.'],
]
function ResponsibleAI() {
  return <section id="responsible-ai" aria-labelledby="responsible" className="on-shell scroll-mt-16 bg-shell py-16 text-white lg:py-24"><div className={wide + ' grid gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.35fr]'}>
    <div><h2 id="responsible" className={heading}><span className="block">AI reads the documents.</span> <span className="block">It does not decide the loan.</span></h2><p className="mt-4 max-w-[46ch] text-white/75">A credit decision affects someone’s life, so LoanDesk keeps the AI’s part small and easy to check.</p></div>
    <Reveal className="divide-y divide-white/15 border-y border-white/15">{principles.map(([title, text]) => <div key={title} className="grid gap-x-8 gap-y-1.5 py-6 sm:grid-cols-[11rem_minmax(0,1fr)]"><h3 className="font-semibold">{title}</h3><p className="text-[0.9375rem] text-white/75">{text}</p></div>)}</Reveal>
  </div></section>
}

export function Landing() {
  useEffect(() => { document.title = 'LoanDesk | Loan files with the evidence beside every figure' }, [])
  return <div id="top" className="landing">
    <a href="#main" className="sr-only z-20 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to content</a>
    <Header />
    <main id="main" tabIndex={-1} className="scroll-mt-16 outline-none"><Hero /><HowItWorks /><Capabilities /><ResponsibleAI />
      <section aria-labelledby="start" className="py-16 lg:py-24"><Reveal className={wide + ' flex flex-wrap items-end justify-between gap-x-16 gap-y-7'}>
        <div><h2 id="start" className={heading}>Open a sample file and check it yourself</h2><p className="mt-3 max-w-[58ch] text-soft">Eleven invented applicants are ready, from a clean approval to a slip that tries to instruct the AI. Your workspace is separate from every other visitor’s.</p></div>
        <TryDemo className="min-h-12 px-7 text-base" /></Reveal></section></main>
    <footer className="border-t border-line"><div className={wide + ' flex flex-wrap items-center justify-between gap-x-10 gap-y-4 py-8 text-sm text-soft'}>
      <p className="max-w-[52ch]"><strong className="font-semibold text-ink">LoanDesk</strong> is a demonstration. It is not a lender and does not offer credit.</p>
      <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2">{[['/policy', 'Lending policy'], ['/dashboard', 'Dashboard']].map(([to, label]) => <Link key={to} to={to!} className="py-1 underline-offset-4 hover:text-plum hover:underline">{label}</Link>)}</nav></div></footer>
  </div>
}
