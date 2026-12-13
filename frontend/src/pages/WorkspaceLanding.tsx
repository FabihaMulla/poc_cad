import { Navigate, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Button, Card, PageTitle, Spinner, useLoad } from '../components/ui'

/** Sidebar "Crown workspace" with no case selected (U-8): open the most recent reviewable case, else an empty state. */
export function WorkspaceLanding() {
  const nav = useNavigate()
  const cases = useLoad(() => api.listCases(), [])
  if (!cases.data) return <Spinner />
  const c = cases.data.find(x => x.action === 'open')
  if (c) return <Navigate to={`/cases/${c.case_id}/workspace`} replace />
  return (
    <div className="page">
      <PageTitle>Crown workspace</PageTitle>
      <Card><p>Open a case from the dashboard. No case is ready for review yet.</p><Button onClick={() => nav('/dashboard')}>Go to dashboard</Button></Card>
    </div>
  )
}
