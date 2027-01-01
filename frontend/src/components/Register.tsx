import { Link } from 'react-router'
import type { ApplicationSummary } from '../lib/api'
import { stageNames, stageOf, stages } from '../lib/stages'

/** Every application once: a band in proportion, and the count behind each part. */
export function Register({ items }: { items: ApplicationSummary[] }) {
  const counts = Object.fromEntries(stageNames.map(s => [s, items.filter(a => stageOf(a) === s).length])) as Record<typeof stageNames[number], number>
  const figure = 'group block rounded-md py-1 pr-2'
  return <section aria-label="Applications by stage">
    <div aria-hidden className="flex h-2.5 gap-0.5">{items.length === 0 ? <span className="flex-1 bg-line" />
      : stageNames.filter(s => counts[s]).map(s => <span key={s} className={'transition-[flex-grow] duration-300 ' + stages[s].bar} style={{ flexGrow: counts[s], flexBasis: 0 }} />)}</div>
    <ul className="mt-5 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-3 lg:grid-cols-6">
      <li><Link to="/applications" className={figure}><span className="block text-3xl font-semibold tracking-tight sm:text-4xl">{items.length}</span>
        <span className="mt-1 block text-sm text-soft group-hover:text-plum group-hover:underline">Total applications</span></Link></li>
      {stageNames.map(s => <li key={s} className="lg:border-l lg:border-line lg:pl-5"><Link to={`/applications?stage=${s}`} className={figure}>
        <span className="block text-3xl font-semibold tracking-tight sm:text-4xl">{counts[s]}</span>
        <span className="mt-1 flex items-center gap-2 text-sm text-soft group-hover:text-plum group-hover:underline"><span aria-hidden className={'size-2.5 shrink-0 ' + stages[s].bar} />{stages[s].label}</span></Link></li>)}
    </ul>
  </section>
}
