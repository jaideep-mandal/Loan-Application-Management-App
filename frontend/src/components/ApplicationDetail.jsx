import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Check, CheckCircle2, Clock, FileText, History, Plus, UserRound, X } from 'lucide-react'
import { addDocument, errorMessage, getApplication, updateStatus } from '../services/api.js'
import { useAuth } from '../services/auth.jsx'
import { STAFF_ROLES, formatDateTime, formatINR, initials, label } from '../services/format.js'
import { useToast } from '../services/toast.jsx'
import { Skeleton } from './Spinner.jsx'
import StatusBadge from './StatusBadge.jsx'

const NEXT = {
  submitted: ['under_review'],
  under_review: ['approved', 'rejected'],
  approved: ['disbursed'],
  rejected: [],
  disbursed: [],
}
const FLOW = ['submitted', 'under_review', 'approved', 'disbursed']
const DOC_TYPES = ['id_proof', 'income_proof', 'bank_statement', 'property_docs', 'employment_letter']

function Stepper({ status }) {
  const rejected = status === 'rejected'
  const steps = rejected ? ['submitted', 'under_review', 'rejected'] : FLOW
  const current = steps.indexOf(status)
  return (
    <div className="stepper">
      {steps.map((s, i) => {
        const cls = rejected && s === 'rejected' ? 'bad' : i < current ? 'done' : i === current ? (i === steps.length - 1 ? 'done' : 'current') : ''
        return (
          <div key={s} className={`step ${cls}`}>
            <span className="dot">{cls === 'done' ? <Check size={14} /> : rejected && s === 'rejected' ? <X size={14} /> : i + 1}</span>
            {label(s)}
          </div>
        )
      })}
    </div>
  )
}

export default function ApplicationDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const toast = useToast()
  const [app, setApp] = useState(null)
  const [error, setError] = useState('')
  const [newStatus, setNewStatus] = useState('')
  const [remarks, setRemarks] = useState('')
  const [docType, setDocType] = useState(DOC_TYPES[0])
  const [fileName, setFileName] = useState('')

  const load = useCallback(() => getApplication(id).then(setApp).catch((e) => setError(errorMessage(e))), [id])
  useEffect(() => { load() }, [load])

  if (error && !app) return <div className="alert error">{error}</div>
  if (!app) {
    return <div className="stack"><Skeleton h={36} w="40%" /><Skeleton h={90} /><Skeleton h={220} /></div>
  }

  const isStaff = STAFF_ROLES.includes(user.role)
  const options = NEXT[app.status]
  const run = async (action, success) => {
    try {
      await action()
      toast.success(success)
      await load()
      return true
    } catch (e) {
      toast.error(errorMessage(e))
      return false
    }
  }

  const submitStatus = async (e) => {
    e.preventDefault()
    const ok = await run(
      () => updateStatus(app.id, { new_status: newStatus, remarks: remarks.trim() || null }),
      `Status updated to ${label(newStatus)}`,
    )
    if (ok) { setNewStatus(''); setRemarks('') }
  }

  const submitDoc = async (e) => {
    e.preventDefault()
    if (!fileName.trim()) return toast.error('File name is required')
    if (await run(() => addDocument(app.id, { doc_type: docType, file_name: fileName.trim() }), 'Document added')) {
      setFileName('')
    }
  }

  const history = [...app.status_history].sort((a, b) => new Date(b.changed_at) - new Date(a.changed_at))

  return (
    <>
      <Link to="/applications" className="crumb"><ArrowLeft size={16} />All applications</Link>
      <div className="page-head">
        <div>
          <h1>Application #{app.id}</h1>
          <p>{app.applicant?.name} · {app.loan_type} loan · {formatINR(app.amount_requested)}</p>
        </div>
        <StatusBadge status={app.status} />
      </div>

      <div className="card card-pad" style={{ marginBottom: 16 }}><Stepper status={app.status} /></div>

      <div className="layout-2">
        <div className="stack">
          <div className="grid-2">
            <div className="card card-pad">
              <div className="card-title"><FileText size={16} />Loan</div>
              <dl className="kv">
                <dt>Type</dt><dd style={{ textTransform: 'capitalize' }}>{app.loan_type}</dd>
                <dt>Amount</dt><dd>{formatINR(app.amount_requested)}</dd>
                <dt>Tenure</dt><dd>{app.tenure_months} months</dd>
                <dt>Purpose</dt><dd>{app.purpose}</dd>
                <dt>Submitted</dt><dd>{formatDateTime(app.submitted_at)}</dd>
              </dl>
            </div>
            <div className="card card-pad">
              <div className="card-title"><UserRound size={16} />Applicant</div>
              {app.applicant ? (
                <>
                  <div className="person" style={{ marginBottom: 12 }}>
                    <span className="avatar">{initials(app.applicant.name)}</span>
                    <div><b>{app.applicant.name}</b><small>{app.applicant.email}</small></div>
                  </div>
                  <dl className="kv">
                    <dt>Phone</dt><dd>{app.applicant.phone}</dd>
                    <dt>Income</dt><dd>{formatINR(app.applicant.annual_income)}</dd>
                    <dt>Credit score</dt><dd>{app.applicant.credit_score ?? '—'}</dd>
                    <dt>Employment</dt><dd style={{ textTransform: 'capitalize' }}>{label(app.applicant.employment_status)}</dd>
                  </dl>
                </>
              ) : <p>Applicant {app.applicant_id}</p>}
            </div>
          </div>

          <div className="card card-pad">
            <div className="card-title"><FileText size={16} />Documents</div>
            {app.documents.length === 0 ? <p className="hint" style={{ marginBottom: 14 }}>No documents uploaded yet.</p> : (
              <ul className="doc-list">
                {app.documents.map((d) => (
                  <li key={d.id}>
                    {d.verified ? <CheckCircle2 size={18} className="ok" /> : <Clock size={18} className="pending" />}
                    <div className="grow"><b style={{ textTransform: 'capitalize' }}>{label(d.doc_type)}</b><small>{d.file_name}</small></div>
                    <span className="chip">{d.verified ? 'Verified' : 'Pending'}</span>
                  </li>
                ))}
              </ul>
            )}
            <form onSubmit={submitDoc} style={{ flexDirection: 'row', flexWrap: 'wrap', display: 'flex', gap: 8 }}>
              <select style={{ width: 'auto' }} value={docType} onChange={(e) => setDocType(e.target.value)}>
                {DOC_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
              </select>
              <input style={{ flex: 1, minWidth: 160 }} placeholder="file name, e.g. id.pdf" value={fileName} onChange={(e) => setFileName(e.target.value)} />
              <button className="btn secondary"><Plus size={16} />Add</button>
            </form>
          </div>
        </div>

        <div className="stack">
          {isStaff && options.length > 0 && (
            <form className="card card-pad" onSubmit={submitStatus}>
              <div className="card-title">Update status</div>
              <div className="stack">
                <label className="field">New status
                  <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} required>
                    <option value="">Select…</option>
                    {options.map((s) => <option key={s} value={s}>{label(s)}</option>)}
                  </select>
                </label>
                <label className="field">Remarks (optional)
                  <input value={remarks} onChange={(e) => setRemarks(e.target.value)} maxLength={1000} placeholder="Reason or notes" />
                </label>
                <button className="btn" disabled={!newStatus}>Update status</button>
              </div>
            </form>
          )}
          <div className="card card-pad">
            <div className="card-title"><History size={16} />Status history</div>
            <ol className="timeline">
              {history.map((h) => (
                <li key={h.id}>
                  <StatusBadge status={h.new_status} />
                  <small>{h.old_status ? `From ${label(h.old_status)} · ` : ''}{h.changed_by}</small>
                  <small>{formatDateTime(h.changed_at)}</small>
                  {h.remarks && <em>{h.remarks}</em>}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </>
  )
}
