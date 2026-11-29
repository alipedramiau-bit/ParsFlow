import { useEffect, useState } from 'react'
import { api, getToken, setToken, clearToken } from './api'
import { ROLE_LABELS, SECTION_SHORT } from './labels'
import LoginPage from './components/LoginPage'
import Dashboard from './components/Dashboard'
import RequestForm from './components/RequestForm'
import RequestDetail from './components/RequestDetail'
import UserManagement from './components/UserManagement'
import ReportsPage from './components/ReportsPage'

export default function App() {
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(true)
  const [view, setView] = useState({ name: 'dashboard' })

  useEffect(() => {
    if (!getToken()) {
      setBooting(false)
      return
    }
    api('/auth/me')
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setBooting(false))
  }, [])

  if (booting) return <div className="boot">در حال بارگذاری…</div>

  if (!user)
    return (
      <LoginPage
        onLogin={(u) => {
          // توکن در LoginPage ذخیره شده است
          setUser(u)
          setView({ name: 'dashboard' })
        }}
      />
    )

  const isManager = user.role === 'manager'
  const canCreate = isManager || (user.sections || []).includes('initial')
  const sectionsText =
    isManager
      ? 'دسترسی به همه بخش‌ها'
      : (user.sections || []).length > 0
        ? 'بخش‌ها: ' + (user.sections || []).map((s) => SECTION_SHORT[s] || s).join('، ')
        : 'بدون دسترسی به بخش‌ها'

  let page
  if (view.name === 'new')
    page = (
      <RequestForm
        user={user}
        onBack={() => setView({ name: 'dashboard' })}
        onCreated={(id) => setView({ name: 'detail', id })}
      />
    )
  else if (view.name === 'detail')
    page = <RequestDetail user={user} id={view.id} onBack={() => setView({ name: 'dashboard' })} />
  else if (view.name === 'users')
    page = <UserManagement user={user} onBack={() => setView({ name: 'dashboard' })} />
  else if (view.name === 'reports')
    page = <ReportsPage user={user} onOpen={(id) => setView({ name: 'detail', id })} />
  else page = <Dashboard user={user} onOpen={(id) => setView({ name: 'detail', id })} onNew={() => setView({ name: 'new' })} />

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">و</span>
          <div className="brandtext">
            <strong>وپارسا</strong>
            <small>مدیریت چرخه کار پروژه‌های زیرساختی</small>
          </div>
        </div>
        <nav className="topnav">
          <button className={view.name === 'dashboard' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'dashboard' })}>
            داشبورد
          </button>
          <button className={view.name === 'reports' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'reports' })}>
            گزارشات
          </button>
          {isManager && (
            <button className={view.name === 'users' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'users' })}>
              مدیریت کاربران
            </button>
          )}
          {canCreate && (
            <button className={view.name === 'new' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'new' })}>
              + درخواست جدید
            </button>
          )}
        </nav>
        <div className="userchip">
          <div className="avatar">{(user.full_name || '؟').trim()[0]}</div>
          <div className="usermeta">
            <div className="uname">{user.full_name}</div>
            <div className="urole">
              {ROLE_LABELS[user.role]} — {sectionsText}
            </div>
          </div>
          <button
            className="logout"
            onClick={() => {
              clearToken()
              setUser(null)
              setView({ name: 'dashboard' })
            }}
          >
            خروج
          </button>
        </div>
      </header>
      <main className="content">{page}</main>
    </div>
  )
}
