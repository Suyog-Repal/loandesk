import { useEffect, useState } from 'react'
import { getSession, post, type Session } from './api'
import { leave } from './leave'

const CHANGED = 'loandesk.account'

/** Undefined until it is known. */
export function useSession() {
  const [session, setSession] = useState<Session>()
  useEffect(() => {
    let current = true
    getSession().then(s => { if (current) setSession(s) }, () => {}) // the page's own request reports the problem
    return () => { current = false }
  }, [])
  return session
}

function changed(path: string) {
  localStorage.setItem(CHANGED, String(Date.now()))
  leave(path)
}

export async function signIn(credential: string, bringGuestWork: boolean) {
  await post('/auth/google', { credential, bring_guest_work: bringGuestWork })
  changed('/dashboard')
}

export async function signOut() {
  await post('/auth/logout')
  changed('/')
}

/** Another tab signed in or out. This one would otherwise go on showing, and saving into, the wrong workspace. */
export function followOtherTabs() {
  window.addEventListener('storage', event => { if (event.key === CHANGED && window.location.pathname !== '/') leave('/dashboard') })
}
