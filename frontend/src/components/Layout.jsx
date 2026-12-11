import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { FilePlus2, FileText, Landmark, LayoutDashboard, LogOut, Menu, MessageSquareText, Moon, Sun } from 'lucide-react'
import { initials, label } from '../services/format.js'
import { CHAT_URL, chatUrl, useAuth } from '../services/auth.jsx'
import { applyTheme, getTheme } from '../services/theme.js'

const NAV = [
  { to: '/dashboard', icon: LayoutDashboard, text: 'Dashboard' },
  { to: '/applications', icon: FileText, text: 'Applications', end: true },
  { to: '/applications/new', icon: FilePlus2, text: 'New application' },
]

export default function Layout() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [theme, setTheme] = useState(getTheme)

  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    applyTheme(next)
    setTheme(next)
  }
  const logout = () => {
    signOut()
    navigate('/login')
  }

  return (
    <div className="shell">
      <aside className={`sidebar${open ? ' open' : ''}`} onClick={() => setOpen(false)}>
        <div className="brand">
          <span className="brand-logo"><Landmark size={18} /></span>
          LoanDesk
        </div>
        <span className="nav-label">Workspace</span>
        <nav className="nav">
          {NAV.map(({ to, icon: Icon, text, end }) => (
            <NavLink key={to} to={to} end={end}><Icon size={18} />{text}</NavLink>
          ))}
        </nav>
        <span className="nav-label">Assistant</span>
        <nav className="nav">
          <a href={CHAT_URL} onClick={(e) => { e.preventDefault(); window.location.assign(chatUrl()) }}><MessageSquareText size={18} />AI chat assistant</a>
        </nav>
        <div className="sidebar-foot">
          <button className="btn ghost" onClick={toggleTheme}>
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            {theme === 'dark' ? 'Light mode' : 'Dark mode'}
          </button>
          <div className="user-card">
            <span className="avatar">{initials(user.name)}</span>
            <div><strong title={user.email}>{user.name}</strong><small>{label(user.role)}</small></div>
          </div>
          <button className="btn secondary" onClick={logout}><LogOut size={16} />Sign out</button>
        </div>
      </aside>
      <div className="main">
        <div className="topbar-mobile">
          <button className="btn secondary icon-btn" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={18} /></button>
          <strong>LoanDesk</strong>
        </div>
        <div className="content"><Outlet /></div>
      </div>
    </div>
  )
}
