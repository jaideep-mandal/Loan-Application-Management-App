import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { addDocument, errorMessage, getApplication, updateStatus } from '../services/api.js'
import { useAuth } from '../services/auth.jsx'
import { STAFF_ROLES, formatINR } from '../services/format.js'
import Spinner from './Spinner.jsx'
import StatusBadge from './StatusBadge.jsx'

const NEXT = {
  submitted: ['under_review'],
  under_review: ['approved', 'rejected'],
  approved: ['disbursed'],
  rejected: [],
  disbursed: [],
}
const DOC_TYPES = ['id_proof', 'income_proof', 'bank_statement', 'property_docs', 'employment_letter']

export default function ApplicationDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const [app, setApp] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [newStatus, setNewStatus] = useState('')
  const [remarks, setRemarks] = useState('')
  const [docType, setDocType] = useState(DOC_TYPES[0])
  const [fileName, setFileName] = useState('')

  const load = useCallback(() => getApplication(id).then(setApp).catch((e) => setError(errorMessage(e))), [id])
  useEffect(() => { load() }, [load])

  if (error && !app) return <p className="error">{error}</p>
  if (!app) return <Spinner />

  const isStaff = STAFF_ROLES.includes(user.role)
  const options = NEXT[app.status]

  const run = async (action, success) => {
    setError('')
    setNotice('')
    try {
      await action()
      setNotice(success)
      await load()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  const submitStatus = (e) => {
    e.preventDefault()
    run(
      () => updateStatus(app.id, { new_status: newStatus, remarks: remarks.trim() || null }),
      `Status updated to ${newStatus.replace('_', ' ')}.`,
    ).then(() => { setNewStatus(''); setRemarks('') })
  }

  const submitDoc = (e) => {
    e.preventDefault()
    if (!fileName.trim()) return setError('File name is required')
    run(() => addDocument(app.id, { doc_type: docType, file_name: fileName.trim() }), 'Document added.')
      .then(() => setFileName(''))
  }

  return (
    <section>
      <Link to="/applications">← All applications</Link>
      <div className="row">
        <h2>Application #{app.id}</h2>
        <StatusBadge status={app.status} />
      </div>
      {notice && <p className="success">{notice}</p>}
      {error && <p className="error">{error}</p>}

      <div className="grid">
        <div className="card">
          <h3>Loan</h3>
          <dl>
            <dt>Type</dt><dd>{app.loan_type}</dd>
            <dt>Amount</dt><dd>{formatINR(app.amount_requested)}</dd>
            <dt>Tenure</dt><dd>{app.tenure_months} months</dd>
            <dt>Purpose</dt><dd>{app.purpose}</dd>
            <dt>Submitted</dt><dd>{new Date(app.submitted_at).toLocaleString()}</dd>
          </dl>
        </div>
        <div className="card">
          <h3>Applicant</h3>
          {app.applicant ? (
            <dl>
              <dt>Name</dt><dd>{app.applicant.name}</dd>
              <dt>Email</dt><dd>{app.applicant.email}</dd>
              <dt>Phone</dt><dd>{app.applicant.phone}</dd>
              <dt>Income</dt><dd>{formatINR(app.applicant.annual_income)}</dd>
              <dt>Credit score</dt><dd>{app.applicant.credit_score ?? '—'}</dd>
              <dt>Employment</dt><dd>{app.applicant.employment_status.replace('_', ' ')}</dd>
            </dl>
          ) : <p>Applicant {app.applicant_id}</p>}
        </div>
      </div>

      {isStaff && options.length > 0 && (
        <form className="card" onSubmit={submitStatus}>
          <h3>Update status</h3>
          <label>New status
            <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} required>
              <option value="">Select…</option>
              {options.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
            </select>
          </label>
          <label>Remarks (optional)
            <input value={remarks} onChange={(e) => setRemarks(e.target.value)} maxLength={1000} />
          </label>
          <button disabled={!newStatus}>Update status</button>
        </form>
      )}

      <div className="card">
        <h3>Documents</h3>
        {app.documents.length === 0 ? <p className="empty">No documents yet.</p> : (
          <ul>
            {app.documents.map((d) => (
              <li key={d.id}>{d.doc_type.replace('_', ' ')} — {d.file_name} {d.verified ? '✓ verified' : '(unverified)'}</li>
            ))}
          </ul>
        )}
        <form className="inline" onSubmit={submitDoc}>
          <select value={docType} onChange={(e) => setDocType(e.target.value)}>
            {DOC_TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ')}</option>)}
          </select>
          <input placeholder="file name, e.g. id.pdf" value={fileName} onChange={(e) => setFileName(e.target.value)} />
          <button>Add document</button>
        </form>
      </div>

      <div className="card">
        <h3>Status history</h3>
        <ol className="timeline">
          {[...app.status_history].sort((a, b) => new Date(a.changed_at) - new Date(b.changed_at)).map((h) => (
            <li key={h.id}>
              <StatusBadge status={h.new_status} />
              <span>{h.old_status ? `from ${h.old_status.replace('_', ' ')} ` : ''}by {h.changed_by}</span>
              <time>{new Date(h.changed_at).toLocaleString()}</time>
              {h.remarks && <em>{h.remarks}</em>}
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
