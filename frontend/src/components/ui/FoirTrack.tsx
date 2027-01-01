/** Share of income already committed, against the policy limit. `over` comes from the rule: 50.0017% is shown as 50.00% but fails. */
export function FoirTrack({ value, limit, over }: { value: string | null; limit?: string; over: boolean }) {
  if (value === null) return <span className="text-sm text-soft">Not available</span>
  return <span className="block">
    <span className={'text-sm font-semibold ' + (over ? 'text-refer' : '')}>{value}%<span className="sr-only">{limit && `, ${over ? 'over' : 'within'} the limit of ${limit}%`}</span></span>
    <span aria-hidden className="relative mt-1.5 block h-1.5 bg-line/80">
      <span className={'grow absolute inset-y-0 left-0 ' + (over ? 'bg-[#b07a1c]' : 'bg-plum')} style={{ width: Math.min(100, Number(value)) + '%' }} />
      {limit && <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `calc(${limit}% - 1px)` }} />}
    </span>
  </span>
}
