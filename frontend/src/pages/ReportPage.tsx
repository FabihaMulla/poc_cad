import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Alert, Button, Spinner, ValueBadge, useLoad } from '../components/ui'
import './pages.css'

/** S13 analysis report (C-01): sections from the ReportWriter, the full facts table, the fixed disclaimer. */
export function ReportPage() {
  const { id = '' } = useParams()
  const r = useLoad(() => api.getReport(id), [id])
  const d = r.data
  const download = () => {
    if (!d) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: 'application/json' }))
    a.download = `case${d.case_number}_report.json`; a.click()
  }
  return (
    <div className="page">
      <div className="report-actions">
        <Link to={`/cases/${id}/workspace?step=export`}><Button>← Back to workspace</Button></Link>
        <Button variant="primary" onClick={() => window.print()} disabled={!d}>Print / save as PDF</Button>
        <Button onClick={download} disabled={!d}>Download JSON</Button>
      </div>
      {r.error && <Alert kind="red">{r.error.message}</Alert>}
      {!d && !r.error && <Spinner label="Building report…" />}
      {d && (
        <article className="report">
          <header>
            <div>
              <h1>Analysis report · Case #{d.case_number}</h1>
              <div className="meta">Target tooth FDI {d.target_fdi} · {new Date(d.created_at).toLocaleString()}<br />Model: {d.model_version}<br />Text: {d.writer}</div>
            </div>
          </header>
          {d.mock && <Alert>Mock report: produced by the in-browser mock API for interface testing. No model or analysis method ran.</Alert>}
          {d.sections.map(s => (
            <section key={s.title}>
              <h2>{s.title}<span className="src">{s.source === 'template' ? 'template text' : 'AI-drafted, guardrail-checked'}</span></h2>
              {s.paragraphs.map((p, i) => <p key={i}>{p}</p>)}
            </section>
          ))}
          <h2>Facts</h2>
          <table>
            <thead><tr><th>ID</th><th>Fact</th><th>Value</th><th>Status</th><th>Reason</th></tr></thead>
            <tbody>{d.facts.map(f => (
              <tr key={f.id}><td>{f.id}</td><td>{f.label}</td><td>{f.value === null ? '—' : `${f.value}${f.unit ? ' ' + f.unit : ''}`}</td><td><ValueBadge status={f.status} /></td><td className="muted">{f.reason ?? ''}</td></tr>
            ))}</tbody>
          </table>
          <div className="disclaimer"><Alert kind="grey">{d.disclaimer}</Alert></div>
        </article>
      )}
    </div>
  )
}
