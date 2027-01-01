import { useId, type ComponentProps } from 'react'

export const control = 'h-11 w-full rounded-md border border-[#9c8f95] bg-paper px-3 text-base tabular-nums transition-colors hover:border-plum sm:text-sm'

export function Field({ label, hint, ...props }: ComponentProps<'input'> & { label: string; hint?: string }) {
  const id = useId()
  return <div><label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
    <input id={id} aria-describedby={hint && id + 'h'} className={control} {...props} />
    {hint && <p id={id + 'h'} className="mt-1.5 text-sm text-soft">{hint}</p>}</div>
}
