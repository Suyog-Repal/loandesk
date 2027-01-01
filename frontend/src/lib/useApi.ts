import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from './api'

const messageOf = (error: unknown) => error instanceof ApiError ? error.message : 'Something went wrong. Try again.'

interface State<T> { path: string; data?: T; error?: string }

/** Loads a route. A failed refresh keeps the data already shown. pollEvery returns milliseconds, or null to stop. */
export function useApi<T>(path: string, pollEvery?: (data: T) => number | null) {
  const [state, setState] = useState<State<T>>({ path })
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion(v => v + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setState({ path, data }) },
      error => { if (!controller.signal.aborted) setState(old => ({ path, data: old.path === path ? old.data : undefined, error: messageOf(error) })) },
    )
    return () => controller.abort()
  }, [path, version])

  const current: State<T> = state.path === path ? state : { path }
  const delay = current.data !== undefined && pollEvery ? pollEvery(current.data) : null
  useEffect(() => {
    if (delay === null) return
    const timer = setTimeout(reload, delay)
    return () => clearTimeout(timer)
  }, [state, delay, reload])

  /** Shows data that a change has just returned, without asking again. */
  const replace = useCallback((data: T) => setState({ path, data }), [path])
  return { data: current.data, error: current.error, reload, replace }
}

/** Runs something the officer asked for, once at a time. */
export function useAction<A extends unknown[]>(action: (...args: A) => Promise<unknown>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()
  const run = async (...args: A) => {
    if (busy) return
    setBusy(true)
    setError(undefined)
    try { await action(...args) } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  return { run, busy, error }
}

export function useTitle(title: string) {
  useEffect(() => { document.title = `${title} | LoanDesk` }, [title])
}
