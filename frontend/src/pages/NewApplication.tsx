import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { Button, ButtonLink } from '../components/ui/Button'
import { Field } from '../components/ui/Field'
import { ErrorState } from '../components/ui/States'
import { post, type Policy } from '../lib/api'
import { useAction, useApi, useTitle } from '../lib/useApi'

const plain = (text: string) => text.replace(/[₹,\s]/g, '')
const choices = [['none', 'None'], ['some', 'Has EMIs'], ['unknown', 'Not stated']] as const

export function NewApplication() {
  useTitle('New application')
  const navigate = useNavigate()
  const policy = useApi<Policy>('/policy').data
  const [emis, setEmis] = useState<typeof choices[number][0]>()
  const create = useAction(async (form: FormData) => {
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const made = await post<{ id: string }>('/applications', {
      name: text('name'), date_of_birth: text('date_of_birth'), employer: text('employer'),
      requested_amount: plain(text('requested_amount')), tenure_months: Number(text('tenure_months')),
      // An unanswered question is not the same as no EMIs, and the policy treats them differently.
      declared_emis: emis === 'none' ? [] : emis === 'some' ? text('emis').split(/\n+/).map(plain).filter(Boolean) : null,
    })
    navigate(`/applications/${made.id}`)
  })
  const submit = (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); create.run(new FormData(event.currentTarget)) }

  return <div className="max-w-2xl">
    <h1 className="text-3xl font-semibold tracking-tight">New application</h1>
    <p className="mt-2 text-soft">Enter invented details only. You add the documents next.</p>
    <form onSubmit={submit} className="mt-8 space-y-10">
      <fieldset className="grid gap-5 sm:grid-cols-2"><legend className="mb-4 text-lg font-semibold">Applicant</legend>
        <Field label="Full name" name="name" required maxLength={120} autoComplete="off" />
        <Field label="Date of birth" name="date_of_birth" type="date" required />
        <div className="sm:col-span-2"><Field label="Employer" name="employer" required maxLength={120} autoComplete="off" hint="As printed on the salary slips." /></div></fieldset>
      <fieldset className="grid gap-5 sm:grid-cols-2"><legend className="mb-4 text-lg font-semibold">Loan</legend>
        <Field label="Amount requested (₹)" name="requested_amount" required inputMode="decimal" pattern="[₹\s]*[0-9][0-9,]*(\.[0-9]{1,2})?\s*" title="An amount such as 3,00,000" autoComplete="off" />
        <Field label="Tenure in months" name="tenure_months" type="number" required min={policy?.min_tenure_months} max={policy?.max_tenure_months}
          hint={policy && `${policy.min_tenure_months} to ${policy.max_tenure_months} months.`} /></fieldset>
      <fieldset><legend className="mb-1 text-lg font-semibold">Existing EMIs</legend>
        <p className="mb-4 text-sm text-soft">What the applicant says they already pay each month. It is compared with the bank statement.</p>
        <div className="flex flex-wrap gap-2">{choices.map(([value, label]) =>
          <label key={value} className="flex min-h-11 items-center gap-2.5 rounded-md border border-[#9c8f95] bg-paper px-4 text-sm font-semibold transition-colors hover:border-plum has-checked:border-plum has-checked:bg-tint">
            <input type="radio" name="has_emis" value={value} required checked={emis === value} onChange={() => setEmis(value)} className="accent-plum" />{label}</label>)}</div>
        {emis === 'some' && <div className="mt-5 max-w-xs"><label htmlFor="emis" className="mb-1.5 block text-sm font-semibold">Monthly amounts (₹)</label>
          <textarea id="emis" name="emis" required rows={3} aria-describedby="emis-hint" className="w-full rounded-md border border-[#9c8f95] bg-paper px-3 py-2 text-base tabular-nums hover:border-plum sm:text-sm" />
          <p id="emis-hint" className="mt-1 text-sm text-soft">One EMI on each line.</p></div>}
        {emis === 'unknown' && <p className="mt-4 text-sm text-refer">The policy refers a file when this is not answered.</p>}</fieldset>
      {create.error && <ErrorState>{create.error}</ErrorState>}
      <div className="flex flex-wrap gap-2 border-t border-line pt-6"><Button type="submit" busy={create.busy}>Create application</Button><ButtonLink to="/" variant="quiet">Cancel</ButtonLink></div>
    </form>
  </div>
}
