import { useEffect, useState } from 'react'
import { api, getToken, clearToken } from './api'
import { ROLE_LABELS, SECTION_SHORT } from './labels'
import LoginPage from './components/LoginPage'
import Dashboard from './components/Dashboard'
import RequestForm from './components/RequestForm'
import RequestDetail from './components/RequestDetail'
import UserManagement from './components/UserManagement'
import ReportsPage from './components/ReportsPage'
import MessagesPage from './components/MessagesPage'
import TrashPage from './components/TrashPage'

// طول نشست هر کاربر: پس از این مهلت خروج خودکار انجام می‌شود (بک‌اند هم توکن را منقضی می‌کند)
const SESSION_MINUTES = 15
const SESSION_MS = SESSION_MINUTES * 60 * 1000

export default function App() {
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(true)
  const [view, setView] = useState({ name: 'dashboard' })
  const [unread, setUnread] = useState(0)
  const [sessionNotice, setSessionNotice] = useState('')

  // خروج با پیام روی صفحه ورود
  function endSession(notice) {
    clearToken()
    setUser(null)
    setView({ name: 'dashboard' })
    setSessionNotice(notice || '')
  }

  // انقضای توکن از سمت سرور (401) — رویداد از api.js می‌آید
  useEffect(() => {
    const onExpired = () => endSession('نشست شما منقضی شده است؛ لطفاً دوباره وارد شوید')
    window.addEventListener('wparsa:session-expired', onExpired)
    return () => window.removeEventListener('wparsa:session-expired', onExpired)
  }, [])

  useEffect(() => {
    if (!getToken()) {
      setBooting(false)
      return
    }
    api('/auth/me')
      .then((u) => {
        localStorage.setItem('wparsa_login_at', String(Date.now()))
        setUser(u)
      })
      .catch(() => clearToken())
      .finally(() => setBooting(false))
  }, [])

  // تایمر خروج خودکار پس از ۱۵ دقیقه از ورود
  useEffect(() => {
    if (!user) return
    const iv = setInterval(() => {
      const loginAt = Number(localStorage.getItem('wparsa_login_at') || 0)
      if (loginAt && Date.now() - loginAt >= SESSION_MS) {
        endSession(`به دلیل پایان مهلت ${SESSION_MINUTES.toLocaleString('fa-IR')} دقیقه‌ای نشست، از سامانه خارج شدید — لطفاً دوباره وارد شوید`)
      }
    }, 15000)
    return () => clearInterval(iv)
  }, [user])

  // باج پیام‌های خوانده‌نشده — با هر تغییر نما و هر ۳۰ ثانیه تازه می‌شود
  useEffect(() => {
    if (!user) return
    let stop = false
    const tick = () => api('/messages/unread-count').then((d) => !stop && setUnread(d.count)).catch(() => {})
    tick()
    const iv = setInterval(tick, 30000)
    return () => {
      stop = true
      clearInterval(iv)
    }
  }, [user, view])

  if (booting) return <div className="boot">در حال بارگذاری…</div>

  if (!user)
    return (
      <LoginPage
        notice={sessionNotice}
        onLogin={(u) => {
          // توکن در LoginPage ذخیره شده است
          localStorage.setItem('wparsa_login_at', String(Date.now()))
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
  else if (view.name === 'trash')
    page = <TrashPage onBack={() => setView({ name: 'dashboard' })} />
  else if (view.name === 'reports')
    page = <ReportsPage user={user} onOpen={(id) => setView({ name: 'detail', id })} />
  else if (view.name === 'messages')
    page = <MessagesPage user={user} onRead={() => setUnread((n) => Math.max(0, n - 1))} />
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
          <button className={view.name === 'messages' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'messages' })}>
            پیام‌ها{unread > 0 && <span className="navbadge">{unread.toLocaleString('fa-IR')}</span>}
          </button>
          {isManager && (
            <button className={view.name === 'users' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'users' })}>
              مدیریت کاربران
            </button>
          )}
          {isManager && (
            <button className={view.name === 'trash' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'trash' })}>
              🗑 حذف‌شده‌ها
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
            onClick={() => endSession('')}
          >
            خروج
          </button>
        </div>
      </header>
      <main className="content">{page}</main>
    </div>
  )
}
