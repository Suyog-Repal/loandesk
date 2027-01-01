import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import type { Applicant, Policy } from '../lib/api'
import { plain } from '../lib/format'
import { today } from '../lib/requirements'
import { useAction } from '../lib/useApi'
import { Button } from './ui/Button'
import { Field, TextArea } from './ui/Field'
import { ErrorState } from './ui/States'

const choices = [['none', 'None'], ['some', 'Has EMIs'], ['unknown', 'Not stated']] as const
export type Values = Record<'name' | 'date_of_birth' | 'employer' | 'application_date' | 'requested_amount' | 'tenure_months' | 'has_emis' | 'emis', string>
type Errors = Partial<Record<keyof Values, string>>

const money = /^\d{1,12}(\.\d{1,2})?$/
const amount = (text: string) => money.test(plain(text)) && Number(plain(text)) > 0
const lines = (text: string) => text.split('\n').filter(l => l.trim())

/** The same limits the API applies, explained beside each field. */
export function problems(v: Values, policy?: Policy): Errors {
  const errors: Errors = {}, tenure = Number(v.tenure_months)
  if (!v.name.trim()) errors.name = 'Enter the applicant\'s name.'
  if (!v.date_of_birth) errors.date_of_birth = 'Enter the date of birth.'
  else if (v.application_date && v.date_of_birth >= v.application_date) errors.date_of_birth = 'The date of birth must be before the application date.'
  if (!v.employer.trim()) errors.employer = 'Enter the employer.'
  if (!v.application_date) errors.application_date = 'Enter the application date.'
  if (!amount(v.requested_amount)) errors.requested_amount = 'Enter an amount in rupees, such as 3,00,000.'
  if (!v.tenure_months.trim() || !Number.isInteger(tenure) || tenure < (policy?.min_tenure_months ?? 1) || tenure > (policy?.max_tenure_months ?? 600))
    errors.tenure_months = policy ? `Enter whole months, from ${policy.min_tenure_months} to ${policy.max_tenure_months}.` : 'Enter the tenure in whole months.'
  if (!v.has_emis) errors.has_emis = 'Choose one. "Not stated" is a valid answer.'
  if (v.has_emis === 'some') {
    const list = lines(v.emis), wrong = list.findIndex(l => !amount(l))
    if (!list.length) errors.emis = 'Enter at least one EMI, or choose None.'
    else if (wrong >= 0) errors.emis = `Line ${wrong + 1} is not an amount.`
    else if (list.length > 20) errors.emis = 'Enter up to 20 EMIs.'
  }
  return errors
}

const initial = (a?: Applicant): Values => ({
  name: a?.name ?? '', date_of_birth: a?.date_of_birth ?? '', employer: a?.employer ?? '', application_date: a?.application_date ?? today(),
  requested_amount: a ? String(Number(a.requested_amount)) : '', tenure_months: a ? String(a.tenure_months) : '',
  has_emis: !a ? '' : a.declared_emis === null ? 'unknown' : a.declared_emis.length ? 'some' : 'none', emis: a?.declared_emis?.map(e => String(Number(e))).join('\n') ?? '',
})

export function ApplicationForm({ applicant, policy, submitLabel, onSubmit, cancel, aside }: {
  applicant?: Applicant; policy?: Policy; submitLabel: string; onSubmit: (values: Applicant) => Promise<unknown>; cancel: ReactNode; aside?: (values: Values) => ReactNode
}) {
  const [values, setValues] = useState(() => initial(applicant))
  const [checked, setChecked] = useState(false) // nothing is marked wrong before the first attempt
  const form = useRef<HTMLFormElement>(null)
  const save = useAction(onSubmit)
  const errors = checked ? problems(values, policy) : {}
  const field = (name: keyof Values) => ({ name, value: values[name], error: errors[name], onChange: (e: { target: { value: string } }) => setValues(v => ({ ...v, [name]: e.target.value })) })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    const first = Object.keys(problems(values, policy))[0]
    if (first) return form.current?.querySelector<HTMLElement>(`[name=${first}]`)?.focus()
    save.run({
      name: values.name.trim(), employer: values.employer.trim(), date_of_birth: values.date_of_birth, application_date: values.application_date,
      requested_amount: plain(values.requested_amount), tenure_months: Number(values.tenure_months),
      // An unanswered question is not the same as no EMIs, and the policy treats them differently.
      declared_emis: values.has_emis === 'none' ? [] : values.has_emis === 'some' ? lines(values.emis).map(plain) : null,
    })
  }

  return <form ref={form} onSubmit={submit} noValidate className="space-y-10">
    <fieldset className="grid items-start gap-5 sm:grid-cols-2"><legend className="mb-4 text-lg font-semibold">Applicant</legend>
      <Field label="Full name" maxLength={120} autoComplete="off" {...field('name')} />
      <Field label="Date of birth" type="date" {...field('date_of_birth')} />
      <div className="sm:col-span-2"><Field label="Employer" maxLength={120} autoComplete="off" hint="As printed on the salary slips." {...field('employer')} /></div></fieldset>
    <fieldset className="grid items-start gap-5 sm:grid-cols-2"><legend className="mb-4 text-lg font-semibold">Loan</legend>
      <Field label="Amount requested (₹)" inputMode="decimal" autoComplete="off" {...field('requested_amount')} />
      <Field label="Tenure in months" inputMode="numeric" autoComplete="off" hint={policy && `${policy.min_tenure_months} to ${policy.max_tenure_months} months.`} {...field('tenure_months')} />
      <Field label="Application date" type="date" hint="Sets which months the documents must cover." {...field('application_date')} /></fieldset>
    <fieldset><legend className="mb-1 text-lg font-semibold">Existing EMIs</legend>
      <p className="mb-4 text-sm text-soft">What the applicant says they already pay each month. It is compared with the bank statement.</p>
      <div className="flex flex-wrap gap-2">{choices.map(([value, label]) =>
        <label key={value} className="flex min-h-11 items-center gap-2.5 rounded-md border border-[#9c8f95] bg-paper px-4 text-sm font-semibold transition-colors hover:border-plum has-checked:border-plum has-checked:bg-tint">
          <input type="radio" name="has_emis" onChange={field('has_emis').onChange} value={value} checked={values.has_emis === value} aria-describedby={errors.has_emis && 'emis-error'} className="accent-plum" />{label}</label>)}</div>
      {errors.has_emis && <p id="emis-error" className="mt-1.5 text-sm font-medium text-reject">{errors.has_emis}</p>}
      {values.has_emis === 'some' && <div className="mt-5 max-w-xs"><TextArea label="Monthly amounts (₹)" hint="One EMI on each line." {...field('emis')} /></div>}
      {values.has_emis === 'unknown' && <p className="mt-4 text-sm text-refer">The policy refers a file when this is not answered.</p>}</fieldset>
    {aside?.(values)}
    {save.error && <ErrorState>{save.error}</ErrorState>}
    <div className="flex flex-wrap gap-2 border-t border-line pt-6"><Button type="submit" busy={save.busy}>{submitLabel}</Button>{cancel}</div>
  </form>
}
