import { useEffect, useRef, useState, type ReactNode } from 'react'
import { FileStack, LayoutDashboard, Menu, PanelLeftClose, PanelLeftOpen, Plus, Scale, UsersRound } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { useSession } from '../lib/account'
import type { Session } from '../lib/api'
import { AccountMenu } from './AccountMenu'
import { SampleDialog } from './Samples'
import { Button, ButtonLink } from './ui/Button'
import { Dialog } from './ui/Dialog'

const pages = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/applications', label: 'Applications', icon: FileStack },
  { to: '/policy', label: 'Lending policy', icon: Scale },
]
const COLLAPSED = 'loandesk.sidebar'
const fade = 'whitespace-nowrap transition-opacity duration-200 '

/** label is the class that fades the words out when only icons fit. They stay available to screen readers. */
function Navigation({ label, onNavigate }: { label: string; onNavigate?: () => void }) {
  return <nav aria-label="Main" className="space-y-1 px-3">{pages.map(({ to, label: text, icon: Icon }) =>
    <NavLink key={to} to={to} onClick={onNavigate} title={text}
      className={({ isActive }) => 'flex h-10 items-center gap-3 rounded-md px-3 text-sm font-semibold transition-colors ' + (isActive ? 'bg-white/14 text-white' : 'text-white/75 hover:bg-white/8 hover:text-white')}>
      <Icon size={18} className="shrink-0" aria-hidden /><span className={fade + label}>{text}</span></NavLink>)}</nav>
}

function Brand({ label }: { label: string }) {
  return <Link to="/dashboard" className="flex h-16 items-center gap-3 px-[1.1875rem] font-semibold text-white" aria-label="LoanDesk, dashboard">
    <img src="/logo.svg" alt="" className="size-[1.625rem] shrink-0" /><span className={'text-lg tracking-tight ' + fade + label}>LoanDesk</span></Link>
}

function Foot({ label, session, children }: { label: string; session?: Session; children?: ReactNode }) {
  return <div className="mt-auto space-y-3 border-t border-white/12 px-3 py-4">
    <p className={'px-3 text-[0.8125rem] leading-snug text-white/65 ' + (label && (label === 'opacity-0' ? 'sr-only' : 'max-xl:sr-only'))}>{session?.user ? <>Signed in as <span className="wrap-anywhere text-white/85">{session.user.email}</span>. Your applications stay in your account.</>
      : <>This workspace belongs to this browser. Clearing cookies loses it, and it is deleted after 30 days without use.{session?.google_client_id && <> <Link to="/sign-in" className={'font-semibold text-white underline underline-offset-4 ' + (label && (label === 'opacity-0' ? 'hidden' : 'max-xl:hidden'))}>Sign in to keep it</Link></>}</>}</p>
    {children}
  </div>
}

export function Shell() {
  const [drawer, setDrawer] = useState(false)
  const [samples, setSamples] = useState(false), session = useSession()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED) === '1')
  const main = useRef<HTMLElement>(null), { pathname, key } = useLocation(), shown = useRef(key === 'default' ? pathname : null) // null when arriving from the landing page
  useEffect(() => { // a new page starts at the top, for the eye and for the keyboard
    if (shown.current === pathname) return
    shown.current = pathname
    main.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [pathname])
  const toggle = () => setCollapsed(was => { localStorage.setItem(COLLAPSED, was ? '0' : '1'); return !was })
  const label = collapsed ? 'opacity-0' : 'max-xl:opacity-0'

  return <div className="flex min-h-dvh">
    <a href="#main" className="sr-only z-20 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to content</a>
    <aside className={'on-shell sticky top-0 flex h-dvh w-16 shrink-0 flex-col overflow-hidden bg-shell transition-[width] duration-200 ease-out max-md:hidden ' + (collapsed ? '' : 'xl:w-60')}>
      <Brand label={label} /><div className="mt-3"><Navigation label={label} /></div>
      <Foot label={label} session={session}><button type="button" onClick={toggle} aria-expanded={!collapsed} className="flex h-10 w-full items-center gap-3 rounded-md px-3 text-sm font-semibold text-white/75 hover:bg-white/8 hover:text-white max-xl:hidden">
        {collapsed ? <PanelLeftOpen size={18} className="shrink-0" aria-hidden /> : <PanelLeftClose size={18} className="shrink-0" aria-hidden />}<span className={fade + label}>{collapsed ? 'Expand sidebar' : 'Collapse sidebar'}</span></button></Foot>
    </aside>
    {drawer && <Dialog drawer title="LoanDesk" onClose={() => setDrawer(false)}><Navigation label="" onNavigate={() => setDrawer(false)} /><Foot label="" session={session} /></Dialog>}

    <div className="flex min-w-0 flex-1 flex-col">
      <header className="sticky top-0 z-10 flex h-16 items-center gap-2 border-b border-line bg-paper px-3 sm:px-6 lg:px-8">
        <button type="button" onClick={() => setDrawer(true)} aria-label="Open menu" className="grid size-10 place-items-center rounded-md hover:bg-ink/5 md:hidden"><Menu size={20} aria-hidden /></button>
        <span className="font-semibold md:hidden">LoanDesk</span>
        <p className="text-sm text-soft max-md:hidden">Personal loan underwriting</p>
        <div className="ml-auto flex items-center gap-1 sm:gap-2">
          <Button variant="quiet" onClick={() => setSamples(true)} className="max-sm:px-2"><UsersRound aria-hidden /><span className="max-sm:sr-only">Try a sample applicant</span></Button>
          <ButtonLink to="/applications/new"><Plus aria-hidden /><span>New<span className="max-sm:sr-only"> application</span></span></ButtonLink>
          <AccountMenu session={session} />
        </div>
      </header>
      <aside aria-label="Demonstration"><p role="note" className="border-b border-[#ead9b4] bg-refer-tint px-4 py-2 text-[0.8125rem] font-medium text-refer sm:px-6 lg:px-8">Demonstration only. Upload synthetic documents, never real ones.</p></aside>
      <main id="main" ref={main} tabIndex={-1} className="mx-auto w-full max-w-[84rem] flex-1 px-4 py-8 outline-none sm:px-6 lg:px-8 lg:py-10"><div key={pathname} className="fade"><Outlet /></div></main>
    </div>
    {samples && <SampleDialog onClose={() => setSamples(false)} />}
  </div>
}
