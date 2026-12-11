import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { BarChart3, Eye, EyeOff, Landmark, ShieldCheck, Sparkles } from 'lucide-react'
import { errorMessage, register } from '../services/api.js'
import { useAuth } from '../services/auth.jsx'
import Spinner from '../components/Spinner.jsx'

export default function Login() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [show, setShow] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to="/" replace />

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value })
  const isLogin = mode === 'login'

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      if (!isLogin) await register(form)
      await signIn(form.email, form.password)
      navigate('/')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth">
      <div className="auth-hero">
        <div className="brand"><span className="brand-logo"><Landmark size={18} /></span>LoanDesk</div>
        <div>
          <h2>Loan origination, from application to decision.</h2>
          <p>Track every application, verify documents and keep a full audit trail, with AI-assisted underwriting alongside.</p>
        </div>
        <div className="auth-points">
          <div><ShieldCheck size={18} />Role-based access with JWT security</div>
          <div><BarChart3 size={18} />Live portfolio dashboard</div>
          <div><Sparkles size={18} />RAG assistant, agents and multi-agent underwriting</div>
        </div>
      </div>
      <div className="auth-panel">
        <div className="auth-form">
          <div>
            <h1>{isLogin ? 'Welcome back' : 'Create your account'}</h1>
            <p className="hint" style={{ marginTop: 6 }}>
              {isLogin ? 'Sign in to manage loan applications.' : 'Register to start managing applications.'}
            </p>
          </div>
          <form onSubmit={submit}>
            {!isLogin && (
              <label className="field">Full name
                <input value={form.name} onChange={set('name')} placeholder="Jane Doe" required />
              </label>
            )}
            <label className="field">Email
              <input type="email" value={form.email} onChange={set('email')} placeholder="you@company.com" required />
            </label>
            <label className="field">Password
              <span className="pw">
                <input type={show ? 'text' : 'password'} value={form.password} onChange={set('password')} required />
                <button type="button" className="btn ghost icon-btn" onClick={() => setShow(!show)} aria-label="Toggle password">
                  {show ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </span>
              {!isLogin && <span className="hint">8+ characters, with an uppercase letter and a digit.</span>}
            </label>
            {error && <div className="alert error">{error}</div>}
            <button className="btn block" disabled={loading}>
              {loading && <Spinner />}{isLogin ? 'Sign in' : 'Create account'}
            </button>
          </form>
          <button className="btn ghost" onClick={() => { setMode(isLogin ? 'register' : 'login'); setError('') }}>
            {isLogin ? "Don't have an account? Register" : 'Already registered? Sign in'}
          </button>
        </div>
      </div>
    </div>
  )
}
