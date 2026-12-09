import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage, listApplications } from '../services/api.js'
import { formatINR } from '../services/format.js'
import Spinner from './Spinner.jsx'
import StatusBadge from './StatusBadge.jsx'

const STATUSES = ['submitted', 'under_review', 'approved', 'rejected', 'disbursed']
const LOAN_TYPES = ['personal', 'home', 'auto']
const PAGE_SIZE = 10

export default function ApplicationList() {
  const [filters, setFilters] = useState({ status: '', loan_type: '' })
  const [page, setPage] = useState(1)
  const [data, setData] = useState({ items: [], total_count: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    const params = { page, limit: PAGE_SIZE }
    if (filters.status) params.status = filters.status
    if (filters.loan_type) params.loan_type = filters.loan_type
    setLoading(true)
    listApplications(params)
      .then((d) => { if (!cancelled) { setData(d); setError('') } })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [filters, page])

  const change = (field) => (e) => {
    setFilters({ ...filters, [field]: e.target.value })
    setPage(1)
  }
  const pages = Math.max(1, Math.ceil(data.total_count / PAGE_SIZE))

  return (
    <section>
      <div className="row">
        <h2>Applications</h2>
        <Link className="btn" to="/applications/new">+ New application</Link>
      </div>
      <div className="filters">
        <label>Status
          <select value={filters.status} onChange={change('status')}>
            <option value="">All</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
          </select>
        </label>
        <label>Loan type
          <select value={filters.loan_type} onChange={change('loan_type')}>
            <option value="">All</option>
            {LOAN_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      {loading ? <Spinner /> : (
        <table>
          <thead>
            <tr><th>ID</th><th>Applicant</th><th>Type</th><th>Amount</th><th>Status</th><th>Submitted</th></tr>
          </thead>
          <tbody>
            {data.items.map((a) => (
              <tr key={a.id}>
                <td><Link to={`/applications/${a.id}`}>#{a.id}</Link></td>
                <td>{a.applicant?.name ?? `Applicant ${a.applicant_id}`}</td>
                <td>{a.loan_type}</td>
                <td>{formatINR(a.amount_requested)}</td>
                <td><StatusBadge status={a.status} /></td>
                <td>{new Date(a.submitted_at).toLocaleDateString()}</td>
              </tr>
            ))}
            {data.items.length === 0 && <tr><td colSpan="6" className="empty">No applications found.</td></tr>}
          </tbody>
        </table>
      )}
      <div className="pager">
        <button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page} of {pages} · {data.total_count} total</span>
        <button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </section>
  )
}
