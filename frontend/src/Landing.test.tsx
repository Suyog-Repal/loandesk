import { readFileSync } from 'node:fs'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { routes } from './App'
import { cases, example } from './lib/example'

const fetched = vi.fn(async (url: string) => new Response(JSON.stringify(url.endsWith('/applications') ? { items: [], counts: {} } : { items: [] })))
beforeEach(() => { fetched.mockClear(); vi.stubGlobal('fetch', fetched); window.scrollTo = vi.fn() as typeof window.scrollTo; localStorage.clear() })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })
const open = () => render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/'] })} />)

test('the landing page asks the server for nothing, and Try Demo opens the dashboard', async () => {
  open()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('traced to its source')
  expect(screen.queryByRole('note')).toBeNull() // not inside the app shell
  expect(fetched).not.toHaveBeenCalled() // a visitor who only reads gets no workspace
  const demo = screen.getAllByRole('link', { name: 'Try Demo' })
  expect(demo.map(a => a.getAttribute('href'))).toEqual(['/dashboard', '/dashboard', '/dashboard'])
  fireEvent.click(demo[2]!)
  expect(await screen.findByRole('heading', { name: 'No applications yet' })).toBeTruthy()
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0) // the demo starts at its top, although the button was at the bottom
})

test('the menu opens, and closes on Escape or a choice', () => {
  open()
  const toggle = screen.getByRole('button', { name: 'Open menu' }), menu = document.getElementById('menu')!
  expect(menu.hasAttribute('inert')).toBe(true)
  fireEvent.click(toggle)
  expect(toggle.getAttribute('aria-expanded')).toBe('true')
  expect(menu.hasAttribute('inert')).toBe(false)
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(menu.hasAttribute('inert')).toBe(true)
  expect(document.activeElement).toBe(toggle)
  fireEvent.click(toggle)
  fireEvent.click(within(menu).getByText('Responsible AI'))
  expect(menu.hasAttribute('inert')).toBe(true)
})

test('every link within the page has a target', () => {
  open()
  for (const a of document.querySelectorAll('a[href^="#"]')) expect(document.getElementById(a.getAttribute('href')!.slice(1))).toBeTruthy()
})

test('the worked example matches the dataset', () => {
  const read = (name: string) => JSON.parse(readFileSync(`../data/development/${name}`, 'utf8'))
  const applicant = read('applicants.json').applicants.find((a: { id: string }) => a.id === 'A07'), { facts } = read('expected.json').cases.find((c: { id: string }) => c.id === 'A07')
  expect([applicant.application.name, Number(applicant.application.requested_amount), applicant.application.tenure_months, applicant.application.declared_emis]).toEqual([example.name, Number(example.requested), example.tenure, []])
  expect([Number(facts.net_monthly_income), Number(facts.existing_emis), facts.average_balance]).toEqual([Number(example.income), Number(example.existingEmis), example.balance])
  expect(((Number(example.existingEmis) + Number(example.proposedEmi)) / Number(example.income) * 100).toFixed(2)).toBe(example.foir)
  for (const [day, text, amount] of example.rows) {
    const row = applicant.bank_statement.transactions.find((t: { date: string }) => t.date === day.split('-').reverse().join('-'))
    expect([row.description, Number(row.amount)]).toEqual([text, amount])
  }
  const slip = applicant.salary_slips.at(-1)
  expect([slip.employer, slip.joining_date.split('-').reverse().join('-'), slip.salary_account_last4, Number(slip.net_pay)]).toEqual([example.employer, example.joined, example.account, Number(example.income)])
  for (const c of cases) expect([c.id, read('expected.json').cases.find((x: { id: string }) => x.id === c.id).outcome]).toEqual([c.id, c.suggests])
})
