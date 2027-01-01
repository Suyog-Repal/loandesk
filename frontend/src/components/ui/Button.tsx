import type { ComponentProps } from 'react'
import { LoaderCircle } from 'lucide-react'
import { Link } from 'react-router'

const base = 'inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-md text-sm font-semibold whitespace-nowrap transition-[color,background-color,border-color,transform] duration-150 enabled:active:translate-y-px [a&]:active:translate-y-px disabled:opacity-55 [&_svg]:size-4 [&_svg]:shrink-0 '
const variants = {
  primary: 'bg-plum px-4 text-white enabled:hover:bg-plum-dark [a&]:hover:bg-plum-dark',
  outline: 'border border-line bg-paper px-3.5 enabled:hover:border-plum enabled:hover:text-plum [a&]:hover:border-plum [a&]:hover:text-plum',
  quiet: 'px-3 text-soft enabled:hover:bg-ink/5 enabled:hover:text-ink [a&]:hover:bg-ink/5 [a&]:hover:text-ink',
  danger: 'bg-reject px-4 text-white enabled:hover:bg-[#842220]',
}
type Variant = keyof typeof variants

export function Button({ variant = 'primary', busy = false, className = '', disabled, children, ...props }:
  ComponentProps<'button'> & { variant?: Variant; busy?: boolean }) {
  return <button type="button" className={base + variants[variant] + ' ' + className} disabled={disabled || busy} aria-busy={busy || undefined} {...props}>
    {busy && <LoaderCircle className="motion-safe:animate-spin" aria-hidden />}{children}
  </button>
}

export function ButtonLink({ variant = 'primary', className = '', ...props }: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={base + variants[variant] + ' ' + className} {...props} />
}
