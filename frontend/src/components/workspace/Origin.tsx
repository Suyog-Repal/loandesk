import { Calculator, FileText, PencilLine, ScanText } from 'lucide-react'

const origins = {
  ai: { icon: ScanText, tone: 'text-plum', label: 'Read by AI' },
  derived: { icon: ScanText, tone: 'text-plum', label: 'From lines AI read' },
  template: { icon: FileText, tone: 'text-ink', label: 'From a template, no AI' },
  written: { icon: ScanText, tone: 'text-plum', label: 'Written by AI' },
  code: { icon: Calculator, tone: 'text-ink', label: 'Calculated, no AI' },
  officer: { icon: PencilLine, tone: 'text-refer', label: 'Set by the officer' },
}
/** Where something came from. The same signs are used on every section. */
export function Origin({ from }: { from: keyof typeof origins }) {
  const { icon: Icon, tone, label } = origins[from]
  return <span className={'inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap ' + tone}><Icon size={15} aria-hidden />{label}</span>
}

export function SectionHead({ title, children }: { title: string; children?: React.ReactNode }) {
  return <div className="mb-5"><h2 className="text-xl font-semibold">{title}</h2>{children && <div className="mt-1 max-w-prose text-sm text-soft">{children}</div>}</div>
}
