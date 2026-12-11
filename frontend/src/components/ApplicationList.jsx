import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ChevronLeft, ChevronRight, FileSearch, Plus, Search } from 'lucide-react'
import { errorMessage, listApplications } from '../services/api.js'
import { formatDate, formatINR, initials } from '../services/format.js'
import { Skeleton } from './Spinner.jsx'
import StatusBadge from './StatusBadge.jsx'

const STATUSES = ['', 'submitted', 'under_review', 'approved', 'rejected', 'disbursed']
const LOAN_TYPES = ['personal', 'home', 'auto']
const PAGE_SIZE = 10

export default function ApplicationList() {
  const navigate = useNavigate()
  const [filters, setFilters] = useState({ status: '', loan_type: '' })
  const [query, setQuery] = useState('')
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

  const change = (field, value) => {
    setFilters({ ...filters, [field]: value })
    setPage(1)
  }
  const pages = Math.max(1, Math.ceil(data.total_count / PAGE_SIZE))

  // Search filters the current page only; status and type filters run on the server.
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return data.items
    return data.items.filter((a) => `${a.id} ${a.applicant?.name ?? ''} ${a.purpose}`.toLowerCase().includes(q))
  }, [data.items, query])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <p>{data.total_count} loan application{data.total_count === 1 ? '' : 's'} in the pipeline</p>
        </div>
        <Link className="btn" to="/applications/new"><Plus size={16} />New application</Link>
      </div>

      <div className="card">
        <div className="toolbar">
          <div className="segmented">
            {STATUSES.map((s) => (
              <button key={s || 'all'} className={filters.status === s ? 'on' : ''} onClick={() => change('status', s)}>
                {s ? s.replace('_', ' ') : 'All'}
              </button>
            ))}
          </div>
          <div className="input-icon grow">
            <Search size={16} />
            <input placeholder="Search by name, ID or purpose" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <select value={filters.loan_type} onChange={(e) => change('loan_type', e.target.value)} aria-label="Loan type">
            <option value="">All loan types</option>
            {LOAN_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        {error && <div className="alert error" style={{ margin: 14 }}>{error}</div>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Applicant</th><th>Loan</th><th>Amount</th><th>Status</th><th>Submitted</th></tr>
            </thead>
            <tbody>
              {loading && Array.from({ length: 5 }, (_, i) => (
                <tr key={i}><td colSpan="5"><Skeleton h={20} /></td></tr>
              ))}
              {!loading && rows.map((a) => (
                <tr key={a.id} onClick={() => navigate(`/applications/${a.id}`)}>
                  <td>
                    <div className="person">
                      <span className="avatar">{initials(a.applicant?.name)}</span>
                      <div>{a.applicant?.name ?? `Applicant ${a.applicant_id}`}<small>#{a.id}</small></div>
                    </div>
                  </td>
                  <td><span className="chip">{a.loan_type}</span> <small className="hint">{a.tenure_months} mo</small></td>
                  <td className="num">{formatINR(a.amount_requested)}</td>
                  <td><StatusBadge status={a.status} /></td>
                  <td>{formatDate(a.submitted_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!loading && rows.length === 0 && (
            <div className="empty"><FileSearch size={32} />No applications match your filters.</div>
          )}
        </div>
        <div className="pager">
          <span>Page {page} of {pages}</span>
          <div>
            <button className="btn secondary sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={14} />Previous</button>
            <button className="btn secondary sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next<ChevronRight size={14} /></button>
          </div>
        </div>
      </div>
    </>
  )
}
