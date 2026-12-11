export const formatINR = (n) => `₹${Number(n).toLocaleString('en-IN')}`
export const STAFF_ROLES = ['loan_officer', 'manager', 'admin']

export const formatDate = (iso) =>
  new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
export const formatDateTime = (iso) =>
  new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
export const label = (s) => (s || '').replace(/_/g, ' ')
export const initials = (name) =>
  (name || '?').split(/\s+/).slice(0, 2).map((p) => p[0]?.toUpperCase()).join('')

// Same 12% p.a. reducing-balance EMI used by the Phase 5 underwriting agents.
export function emi(principal, months, annualRate = 12) {
  const r = annualRate / 12 / 100
  if (!principal || !months) return 0
  return Math.round((principal * r * (1 + r) ** months) / ((1 + r) ** months - 1))
}
