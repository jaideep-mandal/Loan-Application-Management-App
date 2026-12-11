import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Car, Home, UserPlus, Wallet } from 'lucide-react'
import { createApplicant, createApplication, errorMessage } from '../services/api.js'
import { emi, formatINR } from '../services/format.js'
import { useToast } from '../services/toast.jsx'
import Spinner from './Spinner.jsx'

const LIMITS = { personal: 2_500_000, auto: 5_000_000, home: 50_000_000 }
const TYPES = [
  { key: 'personal', icon: Wallet, hint: 'up to ₹25 L' },
  { key: 'home', icon: Home, hint: 'up to ₹5 Cr' },
  { key: 'auto', icon: Car, hint: 'up to ₹50 L' },
]
const EMPTY = { applicant_id: '', loan_type: 'personal', amount_requested: '', tenure_months: '', purpose: '' }
const EMPTY_APPLICANT = { name: '', email: '', phone: '', annual_income: '', credit_score: '', employment_status: 'salaried' }

function validate(f) {
  const errs = {}
  if (!f.applicant_id || Number(f.applicant_id) < 1) errs.applicant_id = 'Applicant ID is required'
  const amount = Number(f.amount_requested)
  if (!amount || amount < 10000) errs.amount_requested = 'Amount must be at least ₹10,000'
  else if (amount > LIMITS[f.loan_type]) {
    errs.amount_requested = `Amount for ${f.loan_type} loans must not exceed ₹${LIMITS[f.loan_type].toLocaleString('en-IN')}`
  }
  const tenure = Number(f.tenure_months)
  if (!tenure || tenure < 6 || tenure > 360) errs.tenure_months = 'Tenure must be between 6 and 360 months'
  if (!f.purpose.trim()) errs.purpose = 'Purpose is required'
  return errs
}

function validateApplicant(a) {
  const errs = {}
  if (!a.name.trim()) errs.name = 'Name is required'
  if (!/^\S+@\S+\.\S+$/.test(a.email)) errs.email = 'A valid email is required'
  if (a.phone.trim().length < 7 || a.phone.trim().length > 15) errs.phone = 'Phone must be 7-15 characters'
  if (!(Number(a.annual_income) > 0)) errs.annual_income = 'Annual income must be greater than 0'
  if (a.credit_score && (Number(a.credit_score) < 300 || Number(a.credit_score) > 900)) {
    errs.credit_score = 'Credit score must be between 300 and 900'
  }
  return errs
}

function Field({ label, error, hint, className = '', children }) {
  return (
    <label className={`field ${className}`}>
      {label}
      {children}
      {hint && !error && <span className="hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  )
}

export default function ApplicationForm() {
  const navigate = useNavigate()
  const toast = useToast()
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [apiError, setApiError] = useState('')
  const [loading, setLoading] = useState(false)

  const [showApplicant, setShowApplicant] = useState(false)
  const [applicant, setApplicant] = useState(EMPTY_APPLICANT)
  const [applicantErrors, setApplicantErrors] = useState({})

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value })
  const setA = (field) => (e) => setApplicant({ ...applicant, [field]: e.target.value })
  const monthly = emi(Number(form.amount_requested), Number(form.tenure_months))

  const submit = async (e) => {
    e.preventDefault()
    setApiError('')
    const found = validate(form)
    setErrors(found)
    if (Object.keys(found).length) return
    setLoading(true)
    try {
      const created = await createApplication({
        applicant_id: Number(form.applicant_id),
        loan_type: form.loan_type,
        amount_requested: Number(form.amount_requested),
        tenure_months: Number(form.tenure_months),
        purpose: form.purpose.trim(),
      })
      toast.success(`Application #${created.id} submitted`)
      navigate(`/applications/${created.id}`)
    } catch (err) {
      setApiError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const submitApplicant = async (e) => {
    e.preventDefault()
    const found = validateApplicant(applicant)
    setApplicantErrors(found)
    if (Object.keys(found).length) return
    try {
      const created = await createApplicant({
        name: applicant.name.trim(),
        email: applicant.email.trim(),
        phone: applicant.phone.trim(),
        annual_income: Number(applicant.annual_income),
        credit_score: applicant.credit_score ? Number(applicant.credit_score) : null,
        employment_status: applicant.employment_status,
      })
      setForm({ ...form, applicant_id: String(created.id) })
      toast.success(`Applicant created (ID ${created.id}) and selected`)
      setApplicant(EMPTY_APPLICANT)
      setShowApplicant(false)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <>
      <div className="page-head">
        <div><h1>New application</h1><p>Capture the loan request. Validation runs before anything is sent.</p></div>
      </div>
      <div className="layout-2">
        <div className="stack">
          <div className="card card-pad">
            <div className="card-title"><UserPlus size={16} />Applicant</div>
            <Field label="Applicant ID" error={errors.applicant_id} hint="Use an existing ID, or create a new applicant below.">
              <input type="number" value={form.applicant_id} onChange={set('applicant_id')} />
            </Field>
            <button type="button" className="btn ghost sm" style={{ marginTop: 10 }} onClick={() => setShowApplicant(!showApplicant)}>
              {showApplicant ? 'Hide new applicant form' : '+ Create a new applicant'}
            </button>
            {showApplicant && (
              <form onSubmit={submitApplicant} noValidate style={{ marginTop: 14 }}>
                <div className="form-grid">
                  <Field label="Full name" error={applicantErrors.name}><input value={applicant.name} onChange={setA('name')} /></Field>
                  <Field label="Email" error={applicantErrors.email}><input value={applicant.email} onChange={setA('email')} /></Field>
                  <Field label="Phone" error={applicantErrors.phone}><input value={applicant.phone} onChange={setA('phone')} /></Field>
                  <Field label="Annual income (₹)" error={applicantErrors.annual_income}>
                    <input type="number" value={applicant.annual_income} onChange={setA('annual_income')} />
                  </Field>
                  <Field label="Credit score (optional)" error={applicantErrors.credit_score}>
                    <input type="number" value={applicant.credit_score} onChange={setA('credit_score')} />
                  </Field>
                  <Field label="Employment">
                    <select value={applicant.employment_status} onChange={setA('employment_status')}>
                      <option value="salaried">Salaried</option>
                      <option value="self_employed">Self employed</option>
                      <option value="unemployed">Unemployed</option>
                    </select>
                  </Field>
                  <div className="full"><button className="btn secondary">Create applicant</button></div>
                </div>
              </form>
            )}
          </div>

          <form className="card card-pad" onSubmit={submit} noValidate>
            <div className="card-title"><Wallet size={16} />Loan details</div>
            <div className="stack">
              <div className="type-cards" role="radiogroup" aria-label="Loan type">
                {TYPES.map(({ key, icon: Icon, hint }) => (
                  <button type="button" key={key} role="radio" aria-checked={form.loan_type === key}
                    className={`type-card${form.loan_type === key ? ' on' : ''}`}
                    onClick={() => setForm({ ...form, loan_type: key })}>
                    <Icon size={18} /><b style={{ textTransform: 'capitalize' }}>{key}</b><small>{hint}</small>
                  </button>
                ))}
              </div>
              <div className="form-grid">
                <Field label="Amount requested (₹)" error={errors.amount_requested}>
                  <input type="number" value={form.amount_requested} onChange={set('amount_requested')} placeholder="500000" />
                </Field>
                <Field label="Tenure (months)" error={errors.tenure_months} hint="Between 6 and 360">
                  <input type="number" value={form.tenure_months} onChange={set('tenure_months')} placeholder="60" />
                </Field>
                <Field label="Purpose" error={errors.purpose} className="full">
                  <textarea rows="3" value={form.purpose} onChange={set('purpose')} placeholder="What is the loan for?" />
                </Field>
              </div>
              {apiError && <div className="alert error">{apiError}</div>}
              <div><button className="btn" disabled={loading}>{loading && <Spinner />}Submit application</button></div>
            </div>
          </form>
        </div>

        <aside className="sticky">
          <div className="emi">
            <small>Estimated monthly EMI</small>
            <b>{monthly ? formatINR(monthly) : '—'}</b>
            <p>Indicative, at 12% p.a. reducing balance. The same rate the underwriting agents use.</p>
          </div>
        </aside>
      </div>
    </>
  )
}
