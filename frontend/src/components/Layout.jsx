import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../services/auth.jsx'

export default function Layout() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()

  const logout = () => {
    signOut()
    navigate('/login')
  }

  return (
    <>
      <header className="topbar">
        <strong>Loan Application Management</strong>
        <nav>
          <NavLink to="/applications" end>Applications</NavLink>
          <NavLink to="/applications/new">New application</NavLink>
          <NavLink to="/dashboard">Dashboard</NavLink>
        </nav>
        <span className="user">
          {user.email} <small>({user.role})</small>
          <button className="link" onClick={logout}>Sign out</button>
        </span>
      </header>
      <main><Outlet /></main>
    </>
  )
}
