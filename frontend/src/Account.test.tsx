import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const leave = vi.fn()
vi.mock('./lib/leave', () => ({ leave }))

const user = { name: 'Asha Rao Kulkarni', email: 'asha@example.com', created_at: '2027-01-01T05:00:00Z' }
const guest = { created: false, expires_after_days: 30, applications: 0, user: null, google_client_id: 'client-1' }
type Reply = { status?: number; body?: unknown }
let replies: Record<string, Reply | (() => Reply)>, sent: { key: string; body: unknown }[], google: { initialize: ReturnType<typeof vi.fn<(options: unknown) => void>>; renderButton: ReturnType<typeof vi.fn<() => void>> }
const refuse = (status: number, code: string, message: string) => ({ status, body: { error: { code, message } } })

beforeEach(() => {
  vi.resetModules() // the session is kept for the life of the page, and each test is a new page
  leave.mockClear(); sent = []; localStorage.clear(); window.scrollTo = () => {}
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open') }
  google = { initialize: vi.fn<(options: unknown) => void>(), renderButton: vi.fn<() => void>() }
  window.google = { accounts: { id: google } }
  replies = { 'POST /session': { body: guest }, 'POST /auth/nonce': { body: { nonce: 'n1' } }, 'POST /auth/google': { status: 204 }, 'POST /auth/logout': { status: 204 }, 'GET /applications': { body: { items: [], counts: {} } }, 'GET /activity': { body: { items: [] } }, 'GET /samples': { body: { items: [] } } }
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url.replace('/api', '').split('?')[0]}`
    sent.push({ key, body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })
    const found = replies[key] ?? { body: {} }, { status = 200, body } = typeof found === 'function' ? found() : found
    return new Response(status === 204 ? null : JSON.stringify(body), { status })
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.head.querySelectorAll('script').forEach(s => s.remove()) })

async function open(path: string) {
  // Loaded again together, so that the page and its router are the same copies.
  const [{ routes }, { createMemoryRouter, RouterProvider }] = await Promise.all([import('./App'), import('react-router')])
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}
/** Google's script arrives, and the visitor picks an account. */
async function googleLoads() {
  const script = await waitFor(() => { const s = document.head.querySelector('script'); if (!s) throw new Error('no script'); return s })
  fireEvent.load(script)
  await waitFor(() => expect(google.renderButton).toHaveBeenCalled())
  return google.initialize.mock.calls[0]![0] as { client_id: string; nonce: string; callback: (a: { credential: string }) => void }
}
const bodies = (key: string) => sent.filter(s => s.key === key).map(s => s.body)

test('signing in sends the token, and guest work only comes along while ticked', async () => {
  for (const keep of [true, false]) {
    vi.resetModules(); document.head.querySelector('script')?.remove(); google.initialize.mockClear(); google.renderButton.mockClear()
    replies['POST /session'] = { body: { ...guest, applications: 2 } }
    await open('/sign-in')
    const box = await screen.findByRole('checkbox', { name: /Bring the 2 applications from this browser/ }) as HTMLInputElement
    expect(box.checked).toBe(true)
    if (!keep) fireEvent.click(box)
    const options = await googleLoads()
    expect([options.client_id, options.nonce]).toEqual(['client-1', 'n1'])
    options.callback({ credential: 'jwt' })
    await waitFor(() => expect(leave).toHaveBeenLastCalledWith('/dashboard'))
    expect(bodies('POST /auth/google').at(-1)).toEqual({ credential: 'jwt', bring_guest_work: keep })
    cleanup(); leave.mockClear()
  }
})

test('a refused sign-in says why and stays on the page', async () => {
  replies['POST /auth/google'] = refuse(409, 'too_many_applications', 'Your account has 24 applications.')
  await open('/sign-in')
  const options = await googleLoads()
  options.callback({ credential: 'jwt' })
  expect((await screen.findByRole('alert')).textContent).toContain('24 applications')
  expect(leave).not.toHaveBeenCalled()
  expect(screen.queryByRole('checkbox')).toBeNull() // no work, nothing to offer
})

test('without a client ID, or when Google is blocked, the guest way stays open', async () => {
  replies['POST /session'] = { body: { ...guest, google_client_id: null } }
  await open('/sign-in')
  expect(await screen.findByText(/Sign-in is not set up/)).toBeTruthy()
  expect(document.head.querySelector('script')).toBeNull()
  cleanup(); vi.resetModules()
  replies['POST /session'] = { body: guest }
  await open('/sign-in')
  fireEvent.error(await waitFor(() => document.head.querySelector('script') ?? Promise.reject(new Error('no script'))))
  expect((await screen.findByRole('alert')).textContent).toContain('content blocker')
  expect(screen.getByRole('link', { name: 'Continue as a guest' }).getAttribute('href')).toBe('/dashboard')
})

test('a signed-in visitor skips the sign-in page, sees the account and can sign out', async () => {
  replies['POST /session'] = { body: { ...guest, user } }
  const router = await open('/sign-in')
  fireEvent.click(await screen.findByRole('button', { name: 'Account of Asha Rao Kulkarni' }))
  expect(router.state.location.pathname).toBe('/dashboard')
  fireEvent.click(screen.getByRole('button', { name: 'Your account' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Your account' }))
  expect(dialog.getByText('asha@example.com')).toBeTruthy()
  expect(dialog.getByText('1 Jan 2027')).toBeTruthy()
  fireEvent.click(dialog.getByRole('button', { name: 'Close' }))
  fireEvent.click(screen.getByRole('button', { name: 'Account of Asha Rao Kulkarni' }))
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  await waitFor(() => expect(leave).toHaveBeenCalledWith('/'))
  expect(bodies('POST /auth/logout')).toHaveLength(1)
})

test('a guest is told what a guest is, and the menu closes on Escape', async () => {
  await open('/dashboard')
  const toggle = await screen.findByRole('button', { name: 'Guest account' })
  await waitFor(() => expect((toggle as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(toggle)
  expect(screen.getByText(/deleted after 30 days without use\.$/, { selector: '#account p' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Sign in with Google' }).getAttribute('href')).toBe('/sign-in')
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(screen.queryByText('You are a guest')).toBeNull()
  expect(document.activeElement).toBe(toggle)
})

test('an ended sign-in leads to the sign-in page and never on as a guest', async () => {
  for (const end of [refuse(401, 'signed_out', 'ended'), refuse(401, 'no_session', 'none')]) { // ended here, or signed out in another tab
    vi.resetModules(); leave.mockClear(); sent = []
    replies['POST /session'] = { body: { ...guest, user } }
    replies['GET /applications'] = end
    await open('/applications')
    await waitFor(() => expect(leave).toHaveBeenCalledWith('/sign-in?ended'))
    expect(bodies('POST /session')).toHaveLength(1) // no guest workspace was asked for
    const { post } = await import('./lib/api')
    await expect(post('/applications')).rejects.toThrow('was not saved')
    expect(bodies('POST /applications')).toHaveLength(0)
    cleanup()
  }
})

test('the sign-in page recovers from an ended session by itself', async () => {
  let first = true
  replies['POST /session'] = () => { const reply = first ? refuse(401, 'signed_out', 'ended') : { body: guest }; first = false; return reply }
  await open('/sign-in?ended')
  expect(screen.getByText(/Your sign-in has ended/)).toBeTruthy()
  await googleLoads()
})

test('another tab signing in or out reloads this one', async () => {
  const { followOtherTabs } = await import('./lib/account')
  followOtherTabs()
  window.history.replaceState(null, '', '/applications')
  window.dispatchEvent(new StorageEvent('storage', { key: 'loandesk.sidebar' }))
  expect(leave).not.toHaveBeenCalled()
  window.dispatchEvent(new StorageEvent('storage', { key: 'loandesk.account' }))
  expect(leave).toHaveBeenCalledWith('/dashboard')
  window.history.replaceState(null, '', '/')
})
