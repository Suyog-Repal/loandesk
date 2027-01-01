import type { ApplicationSummary } from '../lib/api'
import { inr, plural } from '../lib/format'
import { median } from '../lib/stages'
import { FoirTrack } from './ui/FoirTrack'

/** What the policy found across every file that has a current assessment. */
export function Findings({ items, limit }: { items: ApplicationSummary[]; limit?: string }) {
  const assessed = items.filter(a => a.recommendation)
  const typical = median(assessed.flatMap(a => a.foir_percent === null ? [] : [Number(a.foir_percent)]))
  const rules = new Map<string, { name: string; count: number }>()
  for (const { rule_id, name } of assessed.flatMap(a => a.open_rules)) rules.set(rule_id, { name, count: (rules.get(rule_id)?.count ?? 0) + 1 })
  const ranked = [...rules].sort(([a, x], [b, y]) => y.count - x.count || a.localeCompare(b)).slice(0, 5)
  const agreed = items.filter(a => a.outcome && a.outcome === a.recommendation).length, decided = items.filter(a => a.outcome).length

  return <section aria-labelledby="findings"><h2 id="findings" className="text-lg font-semibold">Underwriting figures</h2>
    {assessed.length === 0 ? <p className="mt-2 max-w-prose text-sm text-soft">Figures appear here once the first application has been processed.</p>
      : <div className="mt-4 grid gap-x-14 gap-y-8 border-t border-line pt-6 md:grid-cols-2">
        <dl className="grid content-start gap-5 text-sm">
          <div className="flex items-baseline justify-between gap-4"><dt className="text-soft">Requested across all files</dt><dd className="text-lg font-semibold">{inr(items.reduce((sum, a) => sum + Number(a.requested_amount), 0))}</dd></div>
          <div className="grid grid-cols-[1fr_9rem] items-center gap-4"><dt className="text-soft">Median FOIR{limit && <span className="block">Policy limit {limit}%</span>}</dt>
            <dd><FoirTrack value={typical === null ? null : typical.toFixed(2)} limit={limit} over={typical !== null && limit !== undefined && typical > Number(limit)} /></dd></div>
          <div className="flex items-baseline justify-between gap-4"><dt className="text-soft">Decisions that followed the policy</dt><dd className="font-semibold">{decided ? `${agreed} of ${decided}` : 'None yet'}</dd></div>
        </dl>
        <div><h3 className="text-sm font-semibold">Rules that did not pass</h3>
          <p className="text-sm text-soft">Across {plural(assessed.length, 'assessed file')}</p>
          {ranked.length === 0 ? <p className="mt-4 text-sm">Every rule passed.</p> : <ul className="mt-4 space-y-3 text-sm">{ranked.map(([id, { name, count }]) =>
            <li key={id} className="grid grid-cols-[8.5rem_1fr_1.5rem] items-center gap-3"><span className="truncate">{name}</span>
              <span aria-hidden className="h-2.5 bg-line/60"><span className="block h-full bg-plum" style={{ width: count / assessed.length * 100 + '%' }} /></span>
              <span className="text-right font-semibold">{count}<span className="sr-only"> files</span></span></li>)}</ul>}</div>
      </div>}
  </section>
}
