import { Check, Circle } from 'lucide-react'
import type { DocumentItem } from '../lib/api'
import { documentWindow } from '../lib/requirements'

/** What to upload, for which months, and what has been added so far. */
export function Requirements({ applicationDate, count, documents }: { applicationDate: string; count?: number; documents?: DocumentItem[] }) {
  const needed = count ?? 3, period = documentWindow(applicationDate, needed)
  const slips = documents?.filter(d => d.type === 'salary_slip').length ?? 0, statement = documents?.some(d => d.type === 'bank_statement') ?? false
  const rows = [
    { done: slips >= needed, title: `${needed} salary slips`, text: period ? `One each for ${period.months.join(', ')}.` : 'One for each complete month before the application date.', added: documents && `${slips} added` },
    { done: statement, title: '1 bank statement', text: period ? `A single PDF covering ${period.from} to ${period.to}, from the account the salary is paid into.` : 'A single PDF covering the same months.', added: documents && (statement ? 'Added' : 'Not added') },
  ]
  return <ul className="divide-y divide-line border-y border-line text-sm">{rows.map(r => <li key={r.title} className="flex gap-3 py-3">
    {documents && (r.done ? <Check size={18} strokeWidth={2.25} className="mt-px shrink-0 text-approve" aria-hidden /> : <Circle size={18} className="mt-px shrink-0 text-soft" aria-hidden />)}
    <span className="min-w-0 flex-1"><span className="font-semibold">{r.title}</span><span className="block text-soft">{r.text}</span></span>
    {r.added && <span className={'shrink-0 ' + (r.done ? 'font-semibold text-approve' : 'text-soft')}>{r.added}</span>}</li>)}</ul>
}
export const fileRules = 'PDFs with selectable text, not scans or photos. Up to 5 MB and 20 pages each, without a password.'
