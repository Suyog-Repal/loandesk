import { ChevronRight, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { post, type Sample } from '../lib/api'
import { inr } from '../lib/format'
import { useAction, useApi } from '../lib/useApi'
import { Dialog } from './ui/Dialog'
import { ErrorState, Skeleton } from './ui/States'

/** Invented applicants with their documents. Choosing one opens its file. */
export function SamplePicker({ onOpened }: { onOpened?: () => void }) {
  const { data, error, reload } = useApi<{ items: Sample[] }>('/samples')
  const [chosen, setChosen] = useState<string>()
  const navigate = useNavigate()
  const create = useAction(async (id: string) => {
    setChosen(id)
    const made = await post<{ id: string }>(`/applications/from-sample/${id}`)
    onOpened?.()
    navigate(`/applications/${made.id}`)
  })
  if (error && !data) return <ErrorState onRetry={reload}>{error}</ErrorState>
  if (!data) return <Skeleton rows={5} label="Loading sample applicants" />
  if (data.items.length === 0) return <p className="text-sm text-soft">No sample applicants are installed on this server.</p>
  return <>
    {create.error && <div className="mb-4"><ErrorState>{create.error}</ErrorState></div>}
    <ul className="divide-y divide-line border-y border-line">{data.items.map(s => <li key={s.id}>
      <button type="button" disabled={create.busy} onClick={() => create.run(s.id)}
        className="group -mx-3 flex w-[calc(100%+1.5rem)] items-center gap-4 rounded-md px-3 py-3 text-left transition-colors enabled:hover:bg-tint disabled:opacity-60">
        <span className="min-w-0 flex-1"><span className="block font-semibold">{s.purpose}</span>
          <span className="block text-sm text-soft">{s.name}, {inr(s.requested_amount)} over {s.tenure_months} months</span></span>
        {create.busy && chosen === s.id ? <LoaderCircle size={18} className="shrink-0 text-plum motion-safe:animate-spin" aria-label="Opening" />
          : <ChevronRight size={18} className="shrink-0 text-soft transition-transform group-hover:translate-x-0.5" aria-hidden />}
      </button></li>)}</ul>
  </>
}

export function SampleDialog({ onClose }: { onClose: () => void }) {
  return <Dialog title="Try a sample applicant" onClose={onClose}>
    <p className="mb-4 max-w-prose text-sm text-soft">Each one is invented and comes with three salary slips and a bank statement. Pick the situation you want to see.</p>
    <SamplePicker onOpened={onClose} />
  </Dialog>
}
