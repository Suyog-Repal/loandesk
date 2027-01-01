import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ExternalLink, ZoomIn, ZoomOut } from 'lucide-react'
import type { DocumentItem, Evidence } from '../../lib/api'
import { control } from '../ui/Field'
import { ErrorState } from '../ui/States'

export interface Source { document: string; page: number; evidence?: Evidence }
const tool = 'grid size-10 shrink-0 place-items-center rounded-md text-soft transition-colors enabled:hover:bg-ink/5 enabled:hover:text-ink disabled:opacity-40'

/** One page of a document, with the quoted words marked where they were found. */
export function SourceViewer({ documents, source, onChange }: { documents: DocumentItem[]; source: Source; onChange: (source: Source) => void }) {
  const document = documents.find(d => d.id === source.document), { page, evidence } = source
  const [zoomed, setZoomed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const key = `${source.document}/${page}/${attempt}`
  const [shown, setShown] = useState<{ key: string; width: number; height: number } | { key: string; failed: true }>()
  const loaded = shown?.key === key && 'width' in shown ? shown : null, failed = shown?.key === key && 'failed' in shown
  const mark = useRef<HTMLDivElement>(null), frame = useRef<HTMLDivElement>(null)
  useEffect(() => { // moves only the page inside its frame, never the whole window
    const box = mark.current, view = frame.current
    if (!loaded || !view) return
    view.scrollTop = box ? box.offsetTop - view.clientHeight / 3 : 0
    view.scrollLeft = box ? box.offsetLeft - 24 : 0
  }, [loaded, evidence, zoomed])
  if (!document) return <p className="border-y border-line py-6 text-sm text-soft">This document has been removed.</p>

  // Two pixels to a PDF point, except on very large pages, where a mark would be in the wrong place.
  const box = loaded && evidence && Math.max(loaded.width, loaded.height) < 3400 && evidence.box.map((v, i) => 200 * v / (i % 2 ? loaded.height : loaded.width))
  return <div className="flex h-full min-h-0 flex-col">
    <div className="flex flex-wrap items-center gap-1 pb-2">
      <select aria-label="Document" value={document.id} onChange={e => onChange({ document: e.target.value, page: 1 })} className={control + 'h-10 min-w-0 flex-1 font-semibold max-sm:basis-full'}>{documents.map(d => <option key={d.id} value={d.id}>{d.filename}</option>)}</select>
      <button type="button" className={tool} aria-label="Previous page" disabled={page <= 1} onClick={() => onChange({ document: document.id, page: page - 1 })}><ChevronLeft size={18} aria-hidden /></button>
      <span className="text-sm whitespace-nowrap tabular-nums">{page} of {document.page_count}</span>
      <button type="button" className={tool} aria-label="Next page" disabled={page >= document.page_count} onClick={() => onChange({ document: document.id, page: page + 1 })}><ChevronRight size={18} aria-hidden /></button>
      <button type="button" className={tool} aria-label="Enlarge the page" aria-pressed={zoomed} onClick={() => setZoomed(!zoomed)}>{zoomed ? <ZoomOut size={18} aria-hidden /> : <ZoomIn size={18} aria-hidden />}</button>
      <a href={`/api/documents/${document.id}/file`} target="_blank" rel="noreferrer" className={tool + ' hover:bg-ink/5 hover:text-ink'} aria-label="Open the PDF in a new tab"><ExternalLink size={17} aria-hidden /></a>
    </div>
    <div ref={frame} tabIndex={0} role="region" aria-label={`Page ${page} of ${document.filename}`} className="relative min-h-60 flex-1 overflow-auto border border-line bg-[#e4dcd7]">
      {failed ? <div className="p-4"><ErrorState onRetry={() => setAttempt(attempt + 1)}>This page could not be shown.</ErrorState></div> : <div className={'relative ' + (zoomed ? 'w-[180%]' : 'w-full')}>
        {!loaded && <p role="status" className="absolute inset-x-0 top-10 text-center text-sm text-soft">Loading the page</p>}
        <img key={key} src={`/api/documents/${document.id}/pages/${page}`} alt={`Page ${page} of ${document.filename}`} className={'block w-full ' + (loaded ? '' : 'min-h-60 opacity-0')}
          onLoad={e => setShown({ key, width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight })} onError={() => setShown({ key, failed: true })} />
        {box && <div ref={mark} data-testid="mark" aria-hidden className="absolute rounded-xs bg-[#f2c14e]/30 outline-2 outline-offset-2 outline-plum"
          style={{ left: box[0] + '%', top: box[1] + '%', width: box[2]! - box[0]! + '%', height: box[3]! - box[1]! + '%' }} />}
      </div>}
    </div>
  </div>
}
