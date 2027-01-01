import { useEffect, useState, type ReactNode } from 'react'
import { CircleAlert } from 'lucide-react'
import { Button } from './Button'

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="border-y border-line py-10"><p className="font-semibold">{title}</p>{children && <div className="mt-1 max-w-prose text-sm text-soft">{children}</div>}</div>
}

export function ErrorState({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return <div role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-md bg-reject-tint px-4 py-3 text-sm text-reject">
    <CircleAlert size={18} className="shrink-0" aria-hidden /><div className="min-w-0 flex-1 basis-52 wrap-anywhere">{children}</div>
    {onRetry && <Button variant="outline" onClick={onRetry}>Try again</Button>}
  </div>
}

const Bar = ({ className }: { className: string }) => <span className={'block rounded-sm bg-line/70 ' + className} />

/** Explains a long wait. Free hosting sleeps when nobody is using it. */
function Waking() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000)
    return () => clearTimeout(timer)
  }, [])
  return slow && <p className="mb-4 text-sm font-medium">The server is starting up. This can take a minute.</p>
}

/** Stands in for rows of text while they load, at the same height, so nothing jumps. */
export function Skeleton({ rows, label }: { rows: number; label: string }) {
  return <div role="status"><span className="sr-only">{label}</span><Waking />
    <div aria-hidden className="divide-y divide-line border-y border-line motion-safe:animate-pulse">{Array.from({ length: rows }, (_, i) =>
      <div key={i} className="flex h-[4.5rem] items-center justify-between gap-6"><div className="w-1/2 space-y-2"><Bar className="h-4 w-4/5" /><Bar className="h-3 w-1/2" /></div><Bar className="h-4 w-1/5" /></div>)}</div>
  </div>
}
export function SkeletonFigures({ label }: { label: string }) {
  return <div role="status" className="motion-safe:animate-pulse"><span className="sr-only">{label}</span>
    <div aria-hidden><Bar className="h-8 w-72 max-w-full" /><Bar className="mt-3 h-4 w-96 max-w-full" /><Bar className="mt-9 h-2.5 w-full" />
      <div className="mt-6 grid grid-cols-2 gap-6 sm:grid-cols-3 lg:grid-cols-6">{Array.from({ length: 6 }, (_, i) => <div key={i} className="space-y-2"><Bar className="h-9 w-12" /><Bar className="h-3.5 w-20" /></div>)}</div></div>
  </div>
}
