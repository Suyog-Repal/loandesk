import { useId, type ComponentProps, type ReactNode } from 'react'

export const control = 'w-full rounded-md border border-[#9c8f95] bg-paper px-3 text-base transition-colors hover:border-plum aria-invalid:border-reject sm:text-sm '

interface Shared { label: string; hint?: ReactNode; error?: string }
function Frame({ id, label, hint, error, children }: Shared & { id: string; children: ReactNode }) {
  return <div><label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>{children}
    {error && <p id={id + 'e'} className="mt-1.5 text-sm font-medium text-reject">{error}</p>}
    {hint && <p id={id + 'h'} className="mt-1.5 text-sm text-soft">{hint}</p>}</div>
}
const described = (id: string, { hint, error }: Shared) => ({
  id, 'aria-invalid': error ? true : undefined, 'aria-describedby': [error && id + 'e', hint && id + 'h'].filter(Boolean).join(' ') || undefined,
})

export function Field({ label, hint, error, ...props }: ComponentProps<'input'> & Shared) {
  const id = useId()
  return <Frame {...{ id, label, hint, error }}><input {...described(id, { label, hint, error })} className={control + 'h-11 tabular-nums'} {...props} /></Frame>
}
export function TextArea({ label, hint, error, ...props }: ComponentProps<'textarea'> & Shared) {
  const id = useId()
  return <Frame {...{ id, label, hint, error }}><textarea {...described(id, { label, hint, error })} rows={3} className={control + 'block py-2'} {...props} /></Frame>
}
export function Select({ label, children, ...props }: ComponentProps<'select'> & { label: string }) {
  const id = useId()
  return <div><label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label><select id={id} className={control + 'h-11'} {...props}>{children}</select></div>
}
