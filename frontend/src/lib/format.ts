const rupees = (digits: number) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: digits, maximumFractionDigits: digits })
const whole = rupees(0), withPaise = rupees(2)
const day = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
const moment = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
const clock = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', second: '2-digit' })
const ago = new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' })

export const inr = (amount: string | number) => (Number.isInteger(Number(amount)) ? whole : withPaise).format(Number(amount))
export const date = (iso: string) => day.format(new Date(iso))
export const time = (iso: string) => moment.format(new Date(iso))
export const clockTime = (iso: string) => clock.format(new Date(iso))
/** What an officer types, such as ₹3,00,000, as the API wants it. */
export const plain = (text: string) => text.replace(/[₹,\s]/g, '')
export const duration = (seconds: number) => {
  const whole = Math.round(seconds)
  return whole < 60 ? `${seconds < 10 ? seconds.toFixed(1) : whole} s` : `${Math.floor(whole / 60)} min ${whole % 60} s`
}
export const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`

export function timeAgo(iso: string, now = Date.now()) {
  const seconds = Math.min(0, (new Date(iso).getTime() - now) / 1000) // a server clock slightly ahead is still "now"
  if (seconds > -60) return 'Just now'
  if (seconds > -3600) return ago.format(Math.round(seconds / 60), 'minute')
  if (seconds > -86400) return ago.format(Math.round(seconds / 3600), 'hour')
  return seconds > -7 * 86400 ? ago.format(Math.round(seconds / 86400), 'day') : date(iso)
}
