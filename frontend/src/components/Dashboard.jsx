import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Banknote, CheckCircle2, ClipboardList, Hourglass } from 'lucide-react'
import { errorMessage, getDashboard, listApplications } from '../services/api.js'
import { formatDate, formatINR, initials, label } from '../services/format.js'
import { Skeleton } from './Spinner.jsx'
import StatusBadge from './StatusBadge.jsx'

const STATUS_COLORS = {
  submitted: '#2563eb', under_review: '#d97706', approved: '#059669', rejected: '#dc2626', disbursed: '#7c3aed',
}

function Stat({ icon: Icon, tone, title, value }) {
  return (
    <div className="card stat">
      <div className="stat-top">{title}<span className={`stat-icon tone-${tone}`}><Icon size={18} /></span></div>
      <b>{value}</b>
    </div>
  )
}

function Donut({ data }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0)
  let acc = 0
  const stops = Object.entries(data).filter(([, v]) => v > 0).map(([k, v]) => {
    const from = (acc / total) * 100
    acc += v
    return `${STATUS_COLORS[k]} ${from}% ${(acc / total) * 100}%`
  })
  const background = total ? `conic-gradient(${stops.join(', ')})` : 'var(--surface-2)'
  return (
    <div className="donut-wrap">
      <div className="donut" style={{ background }} data-total={total} role="img" aria-label={`${total} applications by status`} />
      <div className="legend">
        {Object.entries(data).map(([k, v]) => (
          <div key={k}><i style={{ background: STATUS_COLORS[k] }} />{label(k)}<b>{v}</b></div>
        ))}
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [recent, setRecent] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    getDashboard().then(setData).catch((e) => setError(errorMessage(e)))
    listApplications({ page: 1, limit: 5 }).then((r) => setRecent(r.items)).catch(() => {})
  }, [])

  if (error) return <div className="alert error">{error}</div>
  if (!data) {
    return (
      <div className="stack">
        <Skeleton h={36} w="30%" />
        <div className="stats">{[0, 1, 2, 3].map((i) => <Skeleton key={i} h={104} />)}</div>
        <Skeleton h={260} />
      </div>
    )
  }

  const maxType = Math.max(1, ...Object.values(data.by_loan_type))
  const pending = (data.by_status.submitted ?? 0) + (data.by_status.under_review ?? 0)

  return (
    <>
      <div className="page-head"><div><h1>Dashboard</h1><p>Portfolio overview across all loan applications</p></div></div>
      <div className="stats">
        <Stat icon={ClipboardList} tone="primary" title="Total applications" value={data.total_applications} />
        <Stat icon={Hourglass} tone="warn" title="Awaiting decision" value={pending} />
        <Stat icon={CheckCircle2} tone="success" title="Approved" value={data.by_status.approved ?? 0} />
        <Stat icon={Banknote} tone="violet" title="Amount requested" value={formatINR(data.total_amount_requested)} />
      </div>
      <div className="grid-2" style={{ marginBottom: 16 }}>
        <div className="card card-pad">
          <div className="card-title">Applications by status</div>
          <Donut data={data.by_status} />
        </div>
        <div className="card card-pad">
          <div className="card-title">Applications by loan type</div>
          {Object.entries(data.by_loan_type).map(([k, v]) => (
            <div className="bar-row" key={k}>
              <span>{k}</span>
              <div className="bar"><div style={{ width: `${(v / maxType) * 100}%` }} /></div>
              <b>{v} loan{v === 1 ? '' : 's'}</b>
            </div>
          ))}
        </div>
      </div>
      <div className="card card-pad">
        <div className="card-title">Recent applications</div>
        <div className="recent">
          {recent.map((a) => (
            <Link key={a.id} to={`/applications/${a.id}`}>
              <span className="avatar">{initials(a.applicant?.name)}</span>
              <div className="grow">{a.applicant?.name ?? `Applicant ${a.applicant_id}`}<small>{a.loan_type} · {formatDate(a.submitted_at)}</small></div>
              <b className="num">{formatINR(a.amount_requested)}</b>
              <StatusBadge status={a.status} />
            </Link>
          ))}
          {recent.length === 0 && <p className="hint">No applications yet.</p>}
        </div>
      </div>
    </>
  )
}
