import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import { fireEvent } from '@testing-library/dom'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { routes } from './App'
import { grouped } from './lib/events'
import type { ActivityItem, ApplicationSummary } from './lib/api'
import { inr, timeAgo } from './lib/format'
import { median, stageOf } from './lib/stages'

type Reply = { status?: number; body: unknown } | (() => { status?: number; body: unknown })
let replies: Record<string, Reply>, calls: { key: string; body: unknown }[]

const app = (values: Partial<ApplicationSummary>): ApplicationSummary => ({
  id: 'a1', name: 'Ananya Deshmukh', employer: 'Sahyadri Foods', requested_amount: '300000.00', tenure_months: 36, application_date: '2027-01-04',
  status: 'draft', recommendation: null, outcome: null, foir_percent: null, open_rules: [], created_at: new Date().toISOString(), ...values,
})
const list = (...items: ApplicationSummary[]) => {
  const counts: Record<string, number> = {}
  for (const i of items) counts[i.status] = (counts[i.status] ?? 0) + 1
  return { body: { items, counts } }
}
const fail = (status: number, code: string, message: string) => ({ status, body: { error: { code, message } } })

beforeEach(() => {
  // jsdom has no modal dialogs
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open') }
  window.scrollTo = () => {}
  localStorage.clear()
  calls = []
  replies = {
    'POST /session': { body: { created: true } },
    'GET /policy': { body: { version: 'demo-1.0', max_foir_percent: '50', min_tenure_months: 12, max_tenure_months: 60 } },
    'GET /samples': { body: { items: [{ id: 'A04', name: 'Sagar Pawar', employer: 'X', requested_amount: '200000', tenure_months: 24, purpose: 'FOIR too high' }] } },
    'GET /activity': { body: { items: [] } },
    'GET /applications': list(),
  }
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url.replace('/api', '').split('?')[0]}`
    calls.push({ key, body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })
    const found = replies[key] ?? fail(404, 'not_found', `No reply for ${key}`), { status = 200, body } = typeof found === 'function' ? found() : found
    return new Response(JSON.stringify(body), { status })
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const open = (path = '/dashboard') => {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}
const made = (key: string) => calls.filter(c => c.key === key)

test('every page warns against real documents', async () => {
  for (const path of ['/dashboard', '/applications', '/applications/new', '/nowhere']) {
    open(path)
    expect(screen.getByRole('note').textContent).toContain('never real ones')
    cleanup()
  }
})

test('the dashboard counts each application once', async () => {
  replies['GET /applications'] = list(
    app({ id: '1', status: 'decided', outcome: 'APPROVE', recommendation: 'APPROVE', foir_percent: '30.00' }),
    app({ id: '2', status: 'decided', outcome: 'REJECT', recommendation: 'REFER', foir_percent: '50.00', open_rules: [{ rule_id: 'R3', name: 'FOIR', result: 'REFER' }] }),
    app({ id: '3', status: 'decided', outcome: 'REFER', recommendation: 'REFER', foir_percent: '40.00' }),
    app({ id: '4', status: 'assessed', recommendation: 'APPROVE', foir_percent: '20.00' }), app({ id: '5', status: 'failed' }), app({ id: '6' }), app({ id: '7', status: 'processing' }),
  )
  open()
  const stages = within(await screen.findByRole('region', { name: 'Applications by stage' }))
  expect(stages.getAllByRole('link').map(l => l.textContent)).toEqual(['7Total applications', '3Pending', '1Processing', '1Approved', '1Referred', '1Rejected'])
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('1 file is ready to decide')
  const figures = within(screen.getByRole('region', { name: 'Underwriting figures' }))
  expect(figures.getByText(/^35\.00%/)).toBeTruthy()
  expect(figures.getByText('2 of 3')).toBeTruthy()
  // The rule, not the rounded figure, decides whether the limit was passed.
  await waitFor(() => expect(screen.getByText(/50\.00%/).textContent).toContain('over the limit of 50%'))
})

test('loading is announced, then an empty workspace offers samples', async () => {
  const router = open()
  expect(screen.getByText('Loading applications')).toBeTruthy()
  expect(await screen.findByRole('heading', { name: 'No applications yet' })).toBeTruthy()
  replies['POST /applications/from-sample/A04'] = { status: 201, body: { id: 'new1' } }
  fireEvent.click(await screen.findByRole('button', { name: /FOIR too high/ }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/applications/new1'))
})

test('a failed load explains itself and can be retried', async () => {
  replies['GET /applications'] = fail(503, 'database_unavailable', 'The database is not available.')
  open()
  expect((await screen.findByRole('alert')).textContent).toContain('The database is not available.')
  replies['GET /applications'] = list(app({}))
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('heading', { name: '1 file has not been processed' })).toBeTruthy()
})

test('a sleeping server is described as starting, not as broken JSON', async () => {
  vi.stubGlobal('fetch', async () => new Response('<html>Bad gateway</html>', { status: 502 }))
  open()
  expect((await screen.findByRole('alert')).textContent).toContain('may be starting up')
})

test('calls made together share one session, and an expired one is replaced once', async () => {
  vi.resetModules()
  const { api } = await import('./lib/api') // a fresh page, without the session of earlier tests
  await Promise.all([api('/applications'), api('/samples'), api('/policy')])
  expect(made('POST /session')).toHaveLength(1)
  const sessions = () => made('POST /session').length
  replies['GET /applications'] = () => sessions() === 1 ? fail(401, 'no_session', 'Start a session first.') : list(app({}))
  const both = await Promise.all([api<{ items: unknown[] }>('/applications'), api<{ items: unknown[] }>('/applications')])
  expect(both.map(r => r.items.length)).toEqual([1, 1])
  expect(sessions()).toBe(2)
})

test('the list is searched, filtered and sorted from the address', async () => {
  replies['GET /applications'] = list(
    app({ id: '1', name: 'Asha Approved', status: 'decided', outcome: 'APPROVE', foir_percent: '20.00' }), app({ id: '2', name: 'Bina Ready', status: 'assessed', recommendation: 'REFER', foir_percent: '45.00' }),
    app({ id: '3', name: 'Chetan Draft', employer: 'Nilgiri' }),
  )
  const router = open('/applications?sort=foir'), names = () => screen.getAllByRole('listitem').map(l => /Asha|Bina|Chetan/.exec(l.textContent!)?.[0]).filter(Boolean)
  await screen.findByText('Asha Approved')
  expect(names()).toEqual(['Bina', 'Asha', 'Chetan']) // without a figure, last
  const status = screen.getByLabelText('Status')
  expect([...status.querySelectorAll('option')].map(o => o.textContent)).toContain('Ready to decide (1)')
  fireEvent.change(status, { target: { value: 'pending' } })
  await waitFor(() => expect(names()).toEqual(['Bina', 'Chetan']))
  fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'nilgiri ch' } })
  await waitFor(() => expect(names()).toEqual(['Chetan']))
  expect(router.state.location.search).toBe('?sort=foir&stage=pending&q=nilgiri+ch')
  fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'nobody' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Clear search and filter' }))
  await waitFor(() => expect(names()).toHaveLength(3))
})

test('deleting from the list asks first', async () => {
  replies['GET /applications'] = list(app({}))
  replies['DELETE /applications/a1'] = { body: {} }
  open('/applications')
  fireEvent.click(await screen.findByRole('button', { name: 'Delete Ananya Deshmukh' }))
  expect(made('DELETE /applications/a1')).toHaveLength(0)
  replies['GET /applications'] = list()
  fireEvent.click(screen.getByRole('button', { name: 'Delete application' }))
  expect(await screen.findByText('No applications yet')).toBeTruthy()
  expect(made('DELETE /applications/a1')).toHaveLength(1)
})

test('the drawer opens, navigates and closes', async () => {
  const router = open()
  fireEvent.click(screen.getByRole('button', { name: 'Open menu' }))
  const drawer = screen.getByRole('dialog', { name: 'LoanDesk' })
  fireEvent.click(within(drawer).getByRole('link', { name: 'Applications' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/applications'))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('the sidebar remembers that it was collapsed', () => {
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
  cleanup()
  open()
  expect(screen.getByRole('button', { name: 'Expand sidebar' }).getAttribute('aria-expanded')).toBe('false')
})

test.each([['None', []], ['Not stated', null], ['Has EMIs', ['8000', '2500.50']]])('existing EMIs: %s', async (choice, sent) => {
  replies['POST /applications'] = { status: 201, body: { id: 'new1' } }
  const router = open('/applications/new')
  const fill = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
  fill(/Full name/, 'Test Person'); fill(/Date of birth/, '1990-01-01'); fill(/Employer/, 'Test Co'); fill(/Amount requested/, '₹3,00,000'); fill(/Tenure/, '36')
  fireEvent.click(screen.getByLabelText(choice))
  if (choice === 'Has EMIs') fill(/Monthly amounts/, '8,000\n\n₹2,500.50\n')
  fireEvent.click(screen.getByRole('button', { name: 'Create application' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/applications/new1'))
  expect(made('POST /applications')[0]!.body).toMatchObject({ requested_amount: '300000', tenure_months: 36, declared_emis: sent })
})

test('stages, medians, amounts and times', () => {
  expect(stageOf({ status: 'failed', outcome: null })).toBe('pending')
  expect([median([]), median([3, 1, 2]), median([4, 1, 2, 3])]).toEqual([null, 2, 2.5])
  expect([inr('300000.00'), inr('12345678.50')]).toEqual(['₹3,00,000', '₹1,23,45,678.50'])
  const now = Date.parse('2027-01-04T12:00:00Z'), at = (iso: string) => timeAgo(iso, now)
  expect([at('2027-01-04T12:00:05Z'), at('2027-01-04T11:59:30Z'), at('2027-01-04T11:55:00Z'), at('2027-01-03T12:00:00Z')]).toEqual(['Just now', 'Just now', '5 min. ago', 'yesterday'])
})

test('a batch of uploads is one line of activity', () => {
  const event = (id: string, action: string, application_id = 'a') => ({ id, action, application_id }) as ActivityItem
  expect(grouped([event('1', 'document_added'), event('2', 'document_added'), event('3', 'document_added', 'b'), event('4', 'fact_corrected', 'b'), event('5', 'fact_corrected', 'b')]).map(g => g.count)).toEqual([2, 1, 1, 1])
})
