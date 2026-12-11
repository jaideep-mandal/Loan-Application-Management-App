import { label } from '../services/format.js'

export default function StatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{label(status)}</span>
}
