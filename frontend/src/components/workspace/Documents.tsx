import { useId, useState } from 'react'
import { FileText, Plus, Trash2 } from 'lucide-react'
import { api, post, type ApplicationDetail, type DocumentItem, type DocumentType } from '../../lib/api'
import { plural } from '../../lib/format'
import { useAction } from '../../lib/useApi'
import { fileRules, Requirements } from '../Requirements'
import { Button } from '../ui/Button'
import { Dialog } from '../ui/Dialog'
import { ErrorState } from '../ui/States'
import { SectionHead } from './Origin'
import type { Source } from './SourceViewer'

const kinds: [DocumentType, string][] = [['salary_slip', 'Add salary slips'], ['bank_statement', 'Add bank statement']]
const size = (bytes: number) => bytes < 1e6 ? Math.max(1, Math.round(bytes / 1e3)) + ' KB' : (bytes / 1e6).toFixed(1) + ' MB'

export function Documents({ file, months, onChange, onOpen }: { file: ApplicationDetail; months?: number; onChange: () => void; onOpen: (source: Source) => void }) {
  const { id, status, application_date } = file.application, open = status !== 'processing' && status !== 'decided', field = useId()
  const [synthetic, setSynthetic] = useState(false)
  const [step, setStep] = useState('')
  const [removing, setRemoving] = useState<DocumentItem>()
  const upload = useAction(async (type: DocumentType, files: File[]) => {
    try {
      for (const [i, f] of files.entries()) {
        setStep(files.length > 1 ? `Uploading ${i + 1} of ${files.length}: ${f.name}` : `Uploading ${f.name}`)
        const body = new FormData()
        body.set('type', type)
        body.set('synthetic_confirmed', String(synthetic))
        body.set('file', f)
        await post(`/applications/${id}/documents`, body).catch(error => { error.message = `${f.name}: ${error.message}`; throw error })
      }
    } finally { onChange() } // some may have been added before one was refused
  })
  const remove = useAction(async (document: string) => { await api(`/documents/${document}`, { method: 'DELETE' }); setRemoving(undefined); onChange() })

  return <section><SectionHead title="Documents">{open ? 'The policy needs all of these. Anything missing leads to a referral.' : undefined}</SectionHead>
    <Requirements applicationDate={application_date} count={months} documents={file.documents} />
    {file.documents.length > 0 && <><h3 className="mt-8 mb-2 font-semibold">Files</h3><ul className="divide-y divide-line border-y border-line">{file.documents.map(d => <li key={d.id} className="flex items-center gap-3 py-2 text-sm">
      <FileText size={18} className="shrink-0 text-soft" aria-hidden />
      <button type="button" onClick={() => onOpen({ document: d.id, page: 1 })} className="min-w-0 flex-1 py-1 text-left underline-offset-4 hover:text-plum hover:underline"><span className="block truncate font-semibold">{d.filename}</span>
        <span className="block text-soft">{d.type === 'salary_slip' ? 'Salary slip' : 'Bank statement'}, {plural(d.page_count, 'page')}, {size(d.size)}</span></button>
      {open && <button type="button" aria-label={`Remove ${d.filename}`} onClick={() => setRemoving(d)} className="grid size-10 shrink-0 place-items-center rounded-md text-soft hover:bg-ink/5 hover:text-reject"><Trash2 size={16} aria-hidden /></button>}
    </li>)}</ul></>}
    {open && <div className="mt-8 space-y-3"><h3 className="font-semibold">Add documents</h3>
      <p className="text-sm text-soft">{fileRules}</p>
      <label className="flex items-start gap-2.5 text-sm"><input type="checkbox" checked={synthetic} onChange={e => setSynthetic(e.target.checked)} className="mt-0.5 size-4 accent-plum" />The documents I add are synthetic, not a real person's.</label>
      <div className="flex flex-wrap gap-2">{kinds.map(([type, label]) => <span key={type}>
        <input id={field + type} type="file" accept="application/pdf,.pdf" multiple={type === 'salary_slip'} disabled={!synthetic || upload.busy} className="peer sr-only"
          onChange={e => { const files = [...e.target.files ?? []]; e.target.value = ''; if (files.length) upload.run(type, files) }} />
        <label htmlFor={field + type} className="inline-flex min-h-10 items-center gap-2 rounded-md border border-line bg-paper px-3.5 text-sm font-semibold transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-plum peer-enabled:hover:border-plum peer-enabled:hover:text-plum peer-disabled:opacity-55"><Plus size={16} aria-hidden />{label}</label></span>)}</div>
      <p role="status" className="text-sm text-soft">{upload.busy ? step : !synthetic && 'Tick the box to choose files.'}</p></div>}
    {upload.error && <div className="mt-4"><ErrorState>{upload.error}</ErrorState></div>}
    {removing && <Dialog title="Remove this document?" onClose={() => setRemoving(undefined)}>
      <p className="max-w-prose text-sm wrap-anywhere">{removing.filename} will be deleted{file.assessment?.is_current && ', and the current result will no longer apply until you process the file again'}.</p>
      {remove.error && <div className="mt-4"><ErrorState>{remove.error}</ErrorState></div>}
      <div className="mt-6 flex flex-wrap justify-end gap-2"><Button variant="quiet" onClick={() => setRemoving(undefined)}>Keep it</Button><Button variant="danger" busy={remove.busy} onClick={() => remove.run(removing.id)}>Remove document</Button></div>
    </Dialog>}
  </section>
}
