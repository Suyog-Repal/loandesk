import { useNavigate } from 'react-router'
import { ApplicationForm } from '../components/ApplicationForm'
import { fileRules, Requirements } from '../components/Requirements'
import { ButtonLink } from '../components/ui/Button'
import { post, type Policy } from '../lib/api'
import { useApi, useTitle } from '../lib/useApi'

export function NewApplication() {
  useTitle('New application')
  const navigate = useNavigate(), policy = useApi<Policy>('/policy').data
  return <div className="max-w-2xl">
    <h1 className="text-3xl font-semibold tracking-tight">New application</h1>
    <p className="mt-2 mb-8 text-soft">Enter invented details only. You add the documents on the next page.</p>
    <ApplicationForm policy={policy} submitLabel="Create application" cancel={<ButtonLink to="/dashboard" variant="quiet">Cancel</ButtonLink>}
      onSubmit={async values => { const made = await post<{ id: string }>('/applications', values); navigate(`/applications/${made.id}`) }}
      aside={values => <section aria-labelledby="needed"><h2 id="needed" className="mb-3 text-lg font-semibold">Documents to have ready</h2>
        <Requirements applicationDate={values.application_date} count={policy?.statement_months} /><p className="mt-3 text-sm text-soft">{fileRules}</p></section>} />
  </div>
}
