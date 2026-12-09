import { useEffect, useState } from 'react'
import { errorMessage, getDashboard } from '../services/api.js'
import { formatINR } from '../services/format.js'
import Spinner from './Spinner.jsx'

function Bars({ title, data }) {
  const max = Math.max(1, ...Object.values(data))
  return (
    <div className="card">
      <h3>{title}</h3>
      {Object.entries(data).map(([key, value]) => (
        <div className="bar-row" key={key}>
          <span>{key.replace('_', ' ')}</span>
          <div className="bar"><div style={{ width: `${(value / max) * 100}%` }} /></div>
          <b>{value}</b>
        </div>
      ))}
    </div>
  )
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    getDashboard().then(setData).catch((e) => setError(errorMessage(e)))
  }, [])

  if (error) return <p className="error">{error}</p>
  if (!data) return <Spinner />

  return (
    <section>
      <h2>Dashboard</h2>
      <div className="stats">
        <div className="card stat"><span>Total applications</span><b>{data.total_applications}</b></div>
        <div className="card stat"><span>Total amount requested</span><b>{formatINR(data.total_amount_requested)}</b></div>
      </div>
      <div className="grid">
        <Bars title="By status" data={data.by_status} />
        <Bars title="By loan type" data={data.by_loan_type} />
      </div>
    </section>
  )
}
