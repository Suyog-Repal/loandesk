import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { App } from './App'

test('warns that only synthetic documents are allowed', () => {
  render(<App />)
  expect(screen.getByRole('note').textContent).toContain('never real ones')
})
