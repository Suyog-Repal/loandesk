const month = new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const day = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

/** The complete calendar months before the application date, which the documents must cover. */
export function documentWindow(applicationDate: string, count = 3) {
  const [y, m] = applicationDate.split('-').map(Number)
  if (!y || !m || y < 1900) return null
  const months = Array.from({ length: count }, (_, i) => month.format(new Date(Date.UTC(y, m - 1 - count + i, 1))))
  return { months, from: day.format(new Date(Date.UTC(y, m - 1 - count, 1))), to: day.format(new Date(Date.UTC(y, m - 1, 0))) }
}
/** Today in India, which is what the API uses too. */
export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
