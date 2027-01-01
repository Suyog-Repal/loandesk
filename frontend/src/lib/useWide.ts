import { useSyncExternalStore } from 'react'

const query = () => window.matchMedia?.('(min-width: 80rem)')
const subscribe = (changed: () => void) => { const q = query(); q?.addEventListener('change', changed); return () => q?.removeEventListener('change', changed) }
/** Whether the source page fits beside the facts. Matches Tailwind's xl. */
export const useWide = () => useSyncExternalStore(subscribe, () => query()?.matches ?? true)
