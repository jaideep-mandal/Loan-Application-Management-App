import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createApplicant, createApplication, errorMessage } from '../services/api.js'

const LIMITS = { personal: 2_500_000, auto: 5_000_000, home: 50_000_000 }
const EMPTY = {
  applicant_id: '', loan_type: 'personal', amount_requested: '', tenure_months: '', purpose: '',
}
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

function Field({ label, error, children }) {
  return (
    <label>
      {label}
      {children}
      {error && <span className="error">{error}</span>}
    </label>
  )
}

export default function ApplicationForm() {
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [apiError, setApiError] = useState('')
  const [loading, setLoading] = useState(false)

  const [showApplicant, setShowApplicant] = useState(false)
  const [applicant, setApplicant] = useState(EMPTY_APPLICANT)
  const [applicantErrors, setApplicantErrors] = useState({})
  const [applicantMessage, setApplicantMessage] = useState('')

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value })
  const setA = (field) => (e) => setApplicant({ ...applicant, [field]: e.target.value })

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
      navigate(`/applications/${created.id}`)
    } catch (err) {
      setApiError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const submitApplicant = async (e) => {
    e.preventDefault()
    setApiError('')
    setApplicantMessage('')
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
      setApplicantMessage(`Applicant created with ID ${created.id} and filled in below.`)
      setApplicant(EMPTY_APPLICANT)
      setShowApplicant(false)
    } catch (err) {
      setApiError(errorMessage(err))
    }
  }

  return (
    <section className="narrow">
      <h2>New loan application</h2>
      {applicantMessage && <p className="success">{applicantMessage}</p>}

      <button type="button" className="link" onClick={() => setShowApplicant(!showApplicant)}>
        {showApplicant ? 'Hide applicant form' : "Applicant doesn't exist yet? Create one"}
      </button>
      {showApplicant && (
        <form className="card" onSubmit={submitApplicant} noValidate>
          <Field label="Name" error={applicantErrors.name}><input value={applicant.name} onChange={setA('name')} /></Field>
          <Field label="Email" error={applicantErrors.email}><input value={applicant.email} onChange={setA('email')} /></Field>
          <Field label="Phone" error={applicantErrors.phone}><input value={applicant.phone} onChange={setA('phone')} /></Field>
          <Field label="Annual income (₹)" error={applicantErrors.annual_income}>
            <input type="number" value={applicant.annual_income} onChange={setA('annual_income')} />
          </Field>
          <Field label="Credit score (optional)" error={applicantErrors.credit_score}>
            <input type="number" value={applicant.credit_score} onChange={setA('credit_score')} />
          </Field>
          <Field label="Employment status">
            <select value={applicant.employment_status} onChange={setA('employment_status')}>
              <option value="salaried">salaried</option>
              <option value="self_employed">self employed</option>
              <option value="unemployed">unemployed</option>
            </select>
          </Field>
          <button>Create applicant</button>
        </form>
      )}

      <form onSubmit={submit} noValidate>
        <Field label="Applicant ID" error={errors.applicant_id}>
          <input type="number" value={form.applicant_id} onChange={set('applicant_id')} />
        </Field>
        <Field label="Loan type">
          <select value={form.loan_type} onChange={set('loan_type')}>
            <option value="personal">personal</option>
            <option value="home">home</option>
            <option value="auto">auto</option>
          </select>
        </Field>
        <Field label="Amount requested (₹)" error={errors.amount_requested}>
          <input type="number" value={form.amount_requested} onChange={set('amount_requested')} />
        </Field>
        <Field label="Tenure (months)" error={errors.tenure_months}>
          <input type="number" value={form.tenure_months} onChange={set('tenure_months')} />
        </Field>
        <Field label="Purpose" error={errors.purpose}>
          <textarea rows="3" value={form.purpose} onChange={set('purpose')} />
        </Field>
        {apiError && <p className="error">{apiError}</p>}
        <button disabled={loading}>{loading ? 'Submitting…' : 'Submit application'}</button>
      </form>
    </section>
  )
}
