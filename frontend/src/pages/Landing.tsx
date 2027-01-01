import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowDown, Calculator, FileUp, FlaskConical, Gavel, Menu, Scale, ScanText, UserRoundCheck, X } from 'lucide-react'
import { Link } from 'react-router'
import { Evidence, Rules, Showcase, Slip, Suggestion, Working } from '../components/landing/Visuals'
import { ButtonLink } from '../components/ui/Button'
import { RecommendationMark } from '../components/ui/Marks'
import { Reveal } from '../components/ui/Reveal'
import { cases } from '../lib/example'

const sections = [
  { href: '#how-it-works', label: 'How it works' },
  { href: '#capabilities', label: 'Capabilities' },
  { href: '#responsible-ai', label: 'Responsible AI' },
]
const wide = 'mx-auto w-full max-w-[80rem] px-5 sm:px-8'
const space = 'py-20 lg:py-28'
const heading = 'text-[2rem] leading-[1.12] font-semibold tracking-[-0.025em] text-balance sm:text-[2.625rem]'
const TryDemo = ({ large = false }: { large?: boolean }) => <ButtonLink to="/dashboard" className={large ? 'min-h-12 px-7 text-base' : ''}>Try Demo</ButtonLink>
/** Size is also set on the image itself, because the file has none of its own. */
const Brand = () => <span className="inline-flex items-center gap-2.5 text-lg leading-none font-semibold tracking-tight"><img src="/logo.svg" alt="" width={30} height={30} className="size-7.5 shrink-0 rounded-md ring-1 ring-ink/10" />LoanDesk</span>

function Header() {
  const [open, setOpen] = useState(false), toggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') { setOpen(false); toggle.current?.focus() } }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])
  return <header className="sticky top-0 z-10 border-b border-line bg-ground">
    <div className={wide + ' flex h-18 items-center justify-between md:grid md:grid-cols-[1fr_auto_1fr]'}>
      <a href="#top" className="flex justify-self-start rounded-md"><Brand /></a>
      <nav aria-label="Main" className="flex items-center gap-9 max-md:hidden">{sections.map(s =>
        <a key={s.href} href={s.href} className="relative py-2 text-[0.9375rem] font-medium text-soft transition-colors after:absolute after:inset-x-0 after:bottom-1 after:h-px after:origin-left after:scale-x-0 after:bg-plum after:transition-transform after:duration-200 hover:text-ink hover:after:scale-x-100">{s.label}</a>)}</nav>
      <div className="flex items-center gap-2.5 justify-self-end">
        <ButtonLink to="/sign-in" variant="quiet" className="max-md:hidden">Sign in</ButtonLink><TryDemo />
        <button ref={toggle} type="button" aria-expanded={open} aria-controls="menu" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)} className="-mr-2 grid size-10 place-items-center rounded-md hover:bg-ink/5 md:hidden">{open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}</button>
      </div>
    </div>
    <div id="menu" inert={!open} className={'absolute inset-x-0 top-full grid overflow-hidden bg-ground transition-[grid-template-rows,box-shadow] duration-250 ease-out md:hidden ' + (open ? 'grid-rows-[1fr] shadow-[0_1px_0_var(--color-line),0_16px_24px_-16px_rgb(53_32_47/.35)]' : 'grid-rows-[0fr]')}>
      <nav aria-label="Menu" className="min-h-0 overflow-hidden"><ul className="divide-y divide-line px-5 pb-3">{sections.map(s => <li key={s.href}><a href={s.href} onClick={() => setOpen(false)} className="block py-3.5 font-medium">{s.label}</a></li>)}<li><Link to="/sign-in" className="block py-3.5 font-medium">Sign in</Link></li></ul></nav></div>
  </header>
}

function Hero() {
  return <section className={wide + ' grid items-center gap-x-14 gap-y-14 pt-14 pb-20 sm:pt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.22fr)] lg:pt-20 lg:pb-28 xl:gap-x-20'}>
    <div className="enter">
      <h1 className="max-w-[11em] text-[2.75rem] leading-[1.04] font-semibold tracking-[-0.035em] text-balance sm:text-6xl lg:text-[3.25rem] xl:text-[4.125rem]">Every loan figure, traced to its source</h1>
      <p className="mt-6 max-w-[34rem] text-lg leading-relaxed text-soft">LoanDesk reads salary slips and bank statements, checks them against a lending policy, and shows credit officers the evidence behind each number.</p>
      <div className="mt-9 flex flex-wrap items-center gap-x-3 gap-y-3"><TryDemo large /><a href="#how-it-works" className="inline-flex min-h-12 items-center gap-2 rounded-md px-4 font-semibold transition-colors hover:text-plum">See how it works<ArrowDown size={17} aria-hidden /></a></div>
      <p className="mt-5 text-sm text-soft">No account needed. Sample files are included.</p>
    </div>
    <div className="enter"><Showcase /></div>
  </section>
}

function SectionHead({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <div className="grid items-end gap-x-16 gap-y-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]"><h2 id={id} className={heading}>{title}</h2><p className="max-w-[30rem] text-lg text-pretty text-soft lg:w-full lg:justify-self-end">{children}</p></div>
}

const steps = [
  { icon: FileUp, title: 'Upload documents', text: 'Add three salary slips and a bank statement as PDFs.', by: 'You' },
  { icon: ScanText, title: 'Extract facts', text: 'AI finds the lines that matter. Code confirms each one is on the page.', by: 'AI, checked by code' },
  { icon: Scale, title: 'Assess lending policy', text: 'Fixed formulas and nine rules give the same answer every time.', by: 'Code, no AI' },
  { icon: Gavel, title: 'Review decision', text: 'Check the evidence, then approve, refer or reject.', by: 'You' },
]
function HowItWorks() {
  return <section id="how-it-works" aria-labelledby="how" className={'scroll-mt-18 border-y border-line bg-paper ' + space}><div className={wide}>
    <SectionHead id="how" title="From documents to a decision in four steps">You always know who did the work: a person, the AI or plain code.</SectionHead>
    <Reveal role="list" className="mt-14 grid gap-x-8 lg:mt-20 lg:grid-cols-4">{steps.map(({ icon: Icon, title, text, by }, i) => { const you = by === 'You', last = i === steps.length - 1
      return <div key={title} role="listitem" className={'relative flex gap-5 lg:block ' + (last ? '' : 'max-lg:pb-10')}>
        {!last && <><span aria-hidden className="draw absolute top-8 left-20 -right-4 h-0.5 bg-[#cdbfc8] max-lg:hidden" /><span aria-hidden className="draw-down absolute top-18 bottom-2 left-[1.9375rem] w-0.5 bg-[#cdbfc8] lg:hidden" /></>}
        <span className={'relative grid size-16 shrink-0 place-items-center rounded-full ' + (you ? 'bg-plum text-white' : 'bg-tint text-plum')}><Icon size={26} strokeWidth={1.75} aria-hidden />
          <span className="absolute -top-1 -right-1 grid size-6.5 place-items-center rounded-full bg-paper text-[0.8125rem] font-semibold text-ink ring-1 ring-line"><span className="sr-only">Step </span>{i + 1}</span></span>
        <div className="lg:mt-6 lg:pr-4"><h3 className="text-xl font-semibold tracking-tight">{title}</h3><p className="mt-2 text-soft">{text}</p><p className="mt-3 text-sm font-semibold text-plum">{by}</p></div></div> })}</Reveal>
  </div></section>
}

const tile = 'flex flex-col overflow-hidden rounded-2xl border border-transparent p-6 transition-[transform,box-shadow] duration-250 ease-out hover:-translate-y-0.5 hover:shadow-[0_18px_32px_-22px_rgb(53_32_47/.5)] sm:p-7 lg:max-xl:p-5 '
const light = tile + 'border-line! bg-paper '
const TileHead = ({ title, children }: { title: string; children: string }) => <div><h3 className="text-xl font-semibold tracking-tight">{title}</h3><p className="mt-1.5 text-[0.9375rem] text-pretty opacity-80">{children}</p></div>
function Capabilities() {
  return <section id="capabilities" aria-labelledby="what" className={'scroll-mt-18 ' + space}><div className={wide}>
    <SectionHead id="what" title="Nothing to take on trust">Each part of an assessment can be opened and checked. These come from one sample file.</SectionHead>
    <Reveal className="mt-12 grid gap-4 md:grid-cols-2 lg:mt-16 lg:grid-cols-12 lg:gap-5">
      <article className={light + 'gap-6 md:col-span-2 lg:col-span-7 lg:justify-between'}><TileHead title="Source evidence">Every figure keeps the exact lines it came from.</TileHead><Evidence /></article>
      <article className={tile + 'gap-6 bg-[#e6dcd9] pb-0! lg:col-span-5'}><TileHead title="Document extraction">Reads the parts an officer would look for.</TileHead><div className="mt-auto -mb-2"><Slip /></div></article>
      <article className={light + 'gap-6 lg:col-span-4'}><TileHead title="Exact calculations">Worked out by formula, never by AI.</TileHead><div className="mt-auto"><Working /></div></article>
      <article className={light + 'gap-6 lg:col-span-4'}><TileHead title="Policy checks">Nine rules, all checked on every file.</TileHead><div className="mt-auto"><Rules /></div></article>
      <article className={tile + 'gap-6 bg-plum-dark text-white lg:col-span-4'}><TileHead title="Explained suggestions">Always with the rule behind it.</TileHead><div className="mt-auto"><Suggestion /></div></article>
    </Reveal>
  </div></section>
}

const principles = [
  { icon: UserRoundCheck, title: 'A person decides', text: 'The system suggests. An officer records the decision, and gives a written reason to override it.' },
  { icon: Calculator, title: 'The working is visible', text: 'Formulas and limits are published in the app. A missing figure is shown as missing, never guessed.' },
  { icon: FlaskConical, title: 'The data is synthetic', text: 'Applicants, banks and the policy are invented. Please do not upload real documents.' },
]
function ResponsibleAI() {
  return <section id="responsible-ai" aria-labelledby="responsible" className={'on-shell scroll-mt-18 bg-shell text-white ' + space}><div className={wide}>
    <h2 id="responsible" className="max-w-[46rem] text-[1.6875rem] leading-[1.12] text-balance font-semibold tracking-[-0.03em] sm:text-5xl lg:text-[3.5rem]"><span className="block">AI reads the documents.</span> <span className="block text-[#d9b3cb]">It does not decide the loan.</span></h2>
    <Reveal className="mt-14 grid gap-x-12 gap-y-10 md:grid-cols-3 lg:mt-20">{principles.map(({ icon: Icon, title, text }) => <div key={title} className="border-t border-white/25 pt-6"><Icon size={26} strokeWidth={1.75} className="text-[#d9b3cb]" aria-hidden /><h3 className="mt-5 text-xl font-semibold tracking-tight">{title}</h3><p className="mt-2 max-w-[24rem] text-pretty text-white/75">{text}</p></div>)}</Reveal>
  </div></section>
}

function Start() {
  return <section aria-labelledby="start" className={space}><div className={wide}><Reveal><div className="grid items-center gap-x-20 gap-y-10 rounded-2xl border border-line bg-paper p-7 sm:p-12 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:p-16">
    <div><h2 id="start" className={heading}>Open a sample file and check our work</h2><p className="mt-4 max-w-[32rem] text-lg text-pretty text-soft">Eleven invented applicants are ready. Your workspace is kept separate from every other visitor’s.</p><div className="mt-8"><TryDemo large /></div></div>
    <div><h3 className="text-sm font-medium text-soft">Three of the sample files</h3><ul className="mt-2 divide-y divide-line border-y border-line">{cases.map(c => <li key={c.id} className="flex items-center justify-between gap-3 py-4"><span className="font-medium max-sm:text-[0.9375rem]">{c.title}</span><RecommendationMark value={c.suggests} /></li>)}</ul></div>
  </div></Reveal></div></section>
}

const link = 'inline-block py-1 text-soft underline-offset-4 transition-colors hover:text-plum hover:underline'
function Footer() {
  return <footer className="border-t border-line"><div className={wide + ' pt-14 pb-8'}>
    <div className="grid gap-x-10 gap-y-10 max-sm:grid-cols-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
      <div className="max-sm:col-span-2"><Brand /><p className="mt-4 max-w-[22rem] text-[0.9375rem] text-balance text-soft">A copilot for credit officers who assess personal loans.</p></div>
      <nav aria-label="On this page"><h2 className="text-sm font-semibold">Product</h2><ul className="mt-3 space-y-1 text-[0.9375rem]">{sections.map(s => <li key={s.href}><a href={s.href} className={link}>{s.label}</a></li>)}</ul></nav>
      <nav aria-label="In the demo"><h2 className="text-sm font-semibold">Demo</h2><ul className="mt-3 space-y-1 text-[0.9375rem]">{[['/dashboard', 'Dashboard'], ['/applications', 'Applications'], ['/policy', 'Lending policy']].map(([to, label]) => <li key={to}><Link to={to!} className={link}>{label}</Link></li>)}</ul></nav></div>
    <p className="mt-12 border-t border-line pt-6 text-sm text-soft">LoanDesk is a demonstration. It is not a lender and does not offer credit.</p></div></footer>
}

export function Landing() {
  useEffect(() => { document.title = 'LoanDesk | Every loan figure, traced to its source' }, [])
  return <div id="top" className="landing">
    <a href="#main" className="sr-only z-20 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to content</a>
    <Header />
    <main id="main" tabIndex={-1} className="scroll-mt-18 outline-none"><Hero /><HowItWorks /><Capabilities /><ResponsibleAI /><Start /></main>
    <Footer />
  </div>
}
