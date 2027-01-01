import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'

/** The browser's own modal dialog: it keeps focus inside, closes on Escape and returns focus afterwards. */
export function Dialog({ title, onClose, children, drawer = false }: { title: string; onClose: () => void; children: ReactNode; drawer?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null), id = useId()
  useLayoutEffect(() => { // closing before the element is removed lets the browser return focus
    const dialog = ref.current!
    if (!dialog.open) dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-labelledby={id} onCancel={e => { e.preventDefault(); onClose() }}
    onClick={e => { if (e.target === e.currentTarget) onClose() }}
    className={drawer ? 'drawer on-shell m-0 h-dvh max-h-none w-72 max-w-[85vw] bg-shell text-white'
      : 'm-auto w-[min(44rem,calc(100vw-2rem))] max-h-[calc(100dvh-2rem)] rounded-lg bg-paper max-sm:mb-4'}>
    <div className={drawer ? 'flex h-full flex-col' : 'flex max-h-[calc(100dvh-2rem)] flex-col'}>
      <div className={'flex items-center justify-between gap-4 ' + (drawer ? 'h-16 pr-2 pl-4' : 'border-b border-line py-3 pr-3 pl-5 sm:pl-6')}>
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close" className={'grid size-10 place-items-center rounded-md ' + (drawer ? 'hover:bg-white/10' : 'text-soft hover:bg-ink/5 hover:text-ink')}><X size={18} aria-hidden /></button>
      </div>
      <div className={drawer ? 'flex min-h-0 flex-1 flex-col' : 'min-h-0 overflow-y-auto px-5 py-5 sm:px-6'}>{children}</div>
    </div>
  </dialog>
}
