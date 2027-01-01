import { useEffect, useRef, useState } from 'react'
import { CircleUserRound, LogIn, LogOut, UserRound } from 'lucide-react'
import { Link } from 'react-router'
import { signOut } from '../lib/account'
import type { ApplicationList, Session } from '../lib/api'
import { date } from '../lib/format'
import { useAction, useApi } from '../lib/useApi'
import { Dialog } from './ui/Dialog'

const initials = (name: string) => name.split(/\s+/).filter(Boolean).map(w => [...w][0]!.toUpperCase()).filter((_, i, all) => i === 0 || i === all.length - 1).join('')
const item = 'flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-sm font-semibold hover:bg-ink/5 disabled:opacity-55 [&_svg]:size-[1.125rem] [&_svg]:text-soft'

function Account({ user, onClose }: { user: NonNullable<Session['user']>; onClose: () => void }) {
  const { data } = useApi<ApplicationList>('/applications')
  return <Dialog title="Your account" onClose={onClose}>
    <div className="flex items-center gap-4"><span aria-hidden className="grid size-14 shrink-0 place-items-center rounded-full bg-plum text-lg font-semibold text-white">{initials(user.name)}</span>
      <div className="min-w-0"><p className="text-lg font-semibold wrap-anywhere">{user.name}</p><p className="text-sm wrap-anywhere text-soft">{user.email}</p></div></div>
    <dl className="mt-6 divide-y divide-line border-y border-line text-sm">{[
      ['Signs in with', 'Google'], ['Account created', date(user.created_at)], ['Applications', data ? String(data.items.length) : '…'],
    ].map(([label, value]) => <div key={label} className="flex justify-between gap-6 py-3"><dt className="text-soft">{label}</dt><dd className="font-semibold tabular-nums">{value}</dd></div>)}</dl>
    <p className="mt-5 max-w-prose text-sm text-soft">No other LoanDesk user can see these applications. They stay until you delete them. Your name and email address come from Google and are updated each time you sign in.</p>
  </Dialog>
}

/** A plain disclosure with links and buttons. It closes on Escape, on a choice, and when focus or a click goes elsewhere. */
export function AccountMenu({ session }: { session?: Session }) {
  const [open, setOpen] = useState(false), [details, setDetails] = useState(false)
  const box = useRef<HTMLDivElement>(null), toggle = useRef<HTMLButtonElement>(null), out = useAction(signOut), user = session?.user
  useEffect(() => {
    if (!open) return
    const key = (event: KeyboardEvent) => { if (event.key === 'Escape') { setOpen(false); toggle.current?.focus() } }
    const press = (event: PointerEvent) => { if (!box.current?.contains(event.target as Node)) setOpen(false) }
    window.addEventListener('keydown', key)
    window.addEventListener('pointerdown', press)
    return () => { window.removeEventListener('keydown', key); window.removeEventListener('pointerdown', press) }
  }, [open])

  return <div ref={box} className="relative" onBlur={e => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
    <button ref={toggle} type="button" aria-expanded={open} aria-controls="account" aria-label={user ? `Account of ${user.name}` : 'Guest account'} disabled={!session} onClick={() => setOpen(!open)}
      className={'grid size-10 place-items-center rounded-full text-sm font-semibold transition-colors ' + (user ? 'bg-plum text-white hover:bg-plum-dark' : 'text-soft ring-1 ring-line ring-inset hover:bg-ink/5 hover:text-ink')}>
      {user ? <span aria-hidden>{initials(user.name)}</span> : <UserRound size={18} aria-hidden />}</button>
    {open && session && <div id="account" className="appear absolute top-full right-0 mt-2 w-72 max-w-[calc(100vw-1.5rem)] rounded-lg border border-line bg-paper p-2 shadow-[0_16px_32px_-12px_rgb(53_32_47/.35)]">
      <div className="border-b border-hair px-3 pt-2 pb-3">{user ? <><p className="font-semibold wrap-anywhere">{user.name}</p><p className="text-sm wrap-anywhere text-soft">{user.email}</p></>
        : <><p className="font-semibold">You are a guest</p><p className="mt-0.5 text-sm text-soft">This work belongs to this browser and is deleted after {session.expires_after_days} days without use.</p></>}</div>
      <div className="pt-2">{user ? <>
        <button type="button" className={item} onClick={() => { setOpen(false); setDetails(true) }}><CircleUserRound aria-hidden />Your account</button>
        <button type="button" className={item} disabled={out.busy} onClick={() => out.run()}><LogOut aria-hidden />{out.busy ? 'Signing out' : 'Sign out'}</button>
        {out.error && <p role="alert" className="px-3 py-2 text-sm text-reject">{out.error}</p>}</>
        : session.google_client_id ? <Link to="/sign-in" className={item}><LogIn aria-hidden />Sign in with Google</Link> : <p className="px-3 py-2 text-sm text-soft">Sign-in is not set up on this server.</p>}</div>
    </div>}
    {details && user && <Account user={user} onClose={() => setDetails(false)} />}
  </div>
}
