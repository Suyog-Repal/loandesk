import { useEffect, useRef, useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { Showcase } from '../components/landing/Visuals'
import { ButtonLink } from '../components/ui/Button'
import { ErrorState } from '../components/ui/States'
import { signIn } from '../lib/account'
import { ApiError, getSession, post, type Session } from '../lib/api'
import { plural } from '../lib/format'
import { loadGoogle } from '../lib/google'
import { leave } from '../lib/leave'
import { useAction, useTitle } from '../lib/useApi'

const blocked = 'Google\'s sign-in could not be loaded. Check your connection, or allow accounts.google.com in your content blocker, then try again.'

export function SignIn() {
  useTitle('Sign in')
  const ended = useSearchParams()[0].has('ended')
  const [session, setSession] = useState<Session>(), [problem, setProblem] = useState<string>(), [ready, setReady] = useState(false)
  const button = useRef<HTMLDivElement>(null), bring = useRef<HTMLInputElement>(null)
  const action = useAction((credential: string) => signIn(credential, bring.current?.checked ?? false))
  const answer = useRef(action.run)
  useEffect(() => { answer.current = action.run })

  useEffect(() => {
    let current = true
    // An ended session is refused once and its cookie cleared, so the second try starts as a guest.
    getSession().catch(error => { if (error instanceof ApiError && error.code === 'signed_out') return getSession(); throw error })
      .then(s => { if (current) setSession(s) }, error => { if (current) setProblem(error instanceof ApiError ? error.message : 'Something went wrong. Reload the page.') })
    return () => { current = false }
  }, [])

  const client = session && !session.user ? session.google_client_id : null
  useEffect(() => {
    if (!client) return
    let current = true
    loadGoogle().then(async google => {
      if (!current) return
      const { nonce } = await post<{ nonce: string }>('/auth/nonce')
      if (!current || !button.current) return
      google.initialize({ client_id: client, nonce, callback: ({ credential }) => void answer.current(credential) })
      google.renderButton(button.current, { theme: 'outline', size: 'large', text: 'continue_with', shape: 'rectangular', logo_alignment: 'left', width: Math.min(400, button.current.clientWidth) })
      setReady(true)
    }).catch(error => { if (current) setProblem(error instanceof ApiError ? error.message : blocked) })
    return () => { current = false }
  }, [client])

  if (session?.user) return <Navigate to="/dashboard" replace />
  const work = session?.applications ?? 0
  return <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
    <div className="flex flex-col">
      <header className="px-5 py-5 sm:px-8"><Link to="/" aria-label="LoanDesk, home" className="inline-flex items-center gap-2.5 rounded-md text-lg leading-none font-semibold tracking-tight"><img src="/logo.svg" alt="" width={30} height={30} className="size-7.5 shrink-0 rounded-md ring-1 ring-ink/10" />LoanDesk</Link></header>
      <main className="mx-auto flex w-full max-w-[25rem] flex-1 flex-col justify-center px-5 pt-6 pb-20">
        <h1 className="text-3xl leading-tight font-semibold tracking-tight">Sign in to LoanDesk</h1>
        <p className="mt-2.5 text-soft">Keep your applications and their history in an account, and open them from any browser.</p>
        {ended && <p role="status" className="mt-6 rounded-md bg-refer-tint px-4 py-3 text-sm font-medium text-refer">Your sign-in has ended. Sign in again to return to your applications.</p>}
        {problem ? <div className="mt-6"><ErrorState onRetry={() => leave('/sign-in')}>{problem}</ErrorState></div>
          : session && !client ? <p role="status" className="mt-6 rounded-md bg-ink/5 px-4 py-3 text-sm">Sign-in is not set up on this server. You can still use LoanDesk as a guest.</p>
            : <>
              {work > 0 && <label className="mt-6 flex items-start gap-3 rounded-md bg-tint px-4 py-3.5 text-sm"><input ref={bring} type="checkbox" defaultChecked disabled={action.busy} className="mt-0.5 size-4 shrink-0 accent-plum" />
                <span><span className="font-semibold">Bring the {work === 1 ? 'application' : plural(work, 'application')} from this browser</span><span className="mt-0.5 block text-soft">{work === 1 ? 'It moves' : 'They move'} into your account with all documents, decisions and history. Untick this if someone else made {work === 1 ? 'it' : 'them'}.</span></span></label>}
              <div className="mt-7 min-h-11" aria-busy={!ready || action.busy}>
                {(!ready || action.busy) && <p role="status" className="flex h-10 items-center justify-center gap-2 rounded-sm border border-line text-sm text-soft"><LoaderCircle size={16} className="motion-safe:animate-spin" aria-hidden />{action.busy ? 'Signing you in' : 'Preparing Google sign-in'}</p>}
                <div ref={button} className={action.busy ? 'hidden' : ''} /></div>
              {action.error && <div className="mt-4"><ErrorState>{action.error}</ErrorState></div>}</>}
        <p className="my-4 flex items-center gap-3 text-sm text-soft before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">or</p>
        <ButtonLink to="/dashboard" variant="outline" className="w-full">Continue as a guest</ButtonLink>
        <p className="mt-2.5 text-sm text-soft">Guests can use everything. Their work stays in this browser only.</p>
        <p className="mt-8 border-t border-line pt-5 text-[0.8125rem] text-soft">From Google, LoanDesk stores your name, your email address and your account's ID. It cannot see anything else in your Google account.</p>
      </main>
    </div>
    <aside className="flex flex-col justify-center overflow-hidden bg-shell px-12 py-16 max-lg:hidden xl:px-20"><div className="mx-auto w-full max-w-[36rem]"><Showcase /></div></aside>
  </div>
}
