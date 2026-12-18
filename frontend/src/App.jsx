import { useEffect, useRef, useState } from 'react'
import { api, getToken, clearToken } from './api'
import { ROLE_LABELS } from './labels'
import ChangePasswordModal from './components/ChangePassword'
import { stageShort, useUnits } from './units'
import { AlarmBell, AlarmEntryModal } from './components/AlarmBox'
import LoginPage from './components/LoginPage'
import Dashboard from './components/Dashboard'
import RequestForm from './components/RequestForm'
import RequestDetail from './components/RequestDetail'
import UserManagement from './components/UserManagement'
import StageGroups from './components/StageGroups'
import ReportsPage from './components/ReportsPage'
import MessagesPage from './components/MessagesPage'
import TrashPage from './components/TrashPage'
import ErrorBoundary from './components/ErrorBoundary'

// طول نشست هر کاربر: پس از این مهلت خروج خودکار انجام می‌شود (بک‌اند هم توکن را منقضی می‌کند)
const SESSION_MINUTES = 15
const SESSION_MS = SESSION_MINUTES * 60 * 1000

export default function App() {
  const units = useUnits()
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(true)
  const [view, setView] = useState({ name: 'dashboard' })
  const [unread, setUnread] = useState(0)
  const [alarmList, setAlarmList] = useState([])          // آلارم‌های فعال من — باکس و مودال ورود
  const [alarmModalOpen, setAlarmModalOpen] = useState(false) // مودال آلارم در لحظه ورود
  const alarmEntrySeen = useRef(false)  // مودال ورود فقط یک‌بار در هر ورود باز می‌شود
  const alarmLastShown = useRef(0)      // آخرین لحظه نمایش مودال — مبنا برای بازه نمایش دوباره طبق تعریف ادمین
  const [sessionNotice, setSessionNotice] = useState('')
  const [pwOpen, setPwOpen] = useState(false) // مودال تغییر رمز توسط خود کاربر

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

  // باکس آلارم — آلارم‌های فعال کاربر؛ در لحظه ورود، اگر آلارم فعال داشت مودال آلارم قبل از
  // همه‌چیز روی صفحه نمایش داده می‌شود. بازه «نمایش دوباره مودال» از تعریف قاعده آلارم می‌آید
  // (کمترین بازه بین آلارم‌های فعال): در طول نشست تا وقتی آلارم فعال دارد، مودال هر بار پس از
  // آن بازه دوباره ظاهر می‌شود؛ بازه صفر یعنی فقط در لحظه ورود. بستن دستی کاربر شمارش را از نو شروع می‌کند
  useEffect(() => {
    if (!user) {
      alarmEntrySeen.current = false
      alarmLastShown.current = 0
      setAlarmList([])
      return
    }
    let stop = false
    const tick = () =>
      api('/alarms')
        .then((list) => {
          if (stop) return
          setAlarmList(list)
          const now = Date.now()
          if (!alarmEntrySeen.current) {
            alarmEntrySeen.current = true
            if (list.length > 0) {
              alarmLastShown.current = now
              setAlarmModalOpen(true)
            }
            return
          }
          const intervals = list.map((a) => Number(a.modal_interval_minutes) || 0).filter((v) => v > 0)
          const intervalMin = intervals.length ? Math.min(...intervals) : 0
          if (intervalMin && list.length > 0 && now - alarmLastShown.current >= intervalMin * 60000) {
            alarmLastShown.current = now
            setAlarmModalOpen(true)
          }
        })
        .catch(() => {})
    tick()
    const iv = setInterval(tick, 30000)
    return () => {
      stop = true
      clearInterval(iv)
    }
  }, [user])

  // توقف موقت/حذف آلارم — فهرست و باج بلافاصله تازه می‌شود
  async function reloadAlarms() {
    try {
      setAlarmList(await api('/alarms'))
    } catch {}
  }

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
  const myKeys = user.effective_sections || user.sections || []
  const sectionsText =
    isManager
      ? 'دسترسی به همه بخش‌ها'
      : myKeys.length > 0
        ? 'بخش‌ها: ' + myKeys.map((s) => stageShort(units, s)).join('، ')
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
  else if (view.name === 'stagegroups')
    page = <StageGroups onBack={() => setView({ name: 'dashboard' })} />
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
          <img className="logo" src="/brand-symbol.svg" alt="" />
          <div className="brandtext">
            <strong>پارس‌فلو</strong>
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
          <AlarmBell
            user={user}
            alarms={alarmList}
            reload={reloadAlarms}
            onChanged={reloadAlarms}
            onOpenRequest={(id) => setView({ name: 'detail', id })}
          />
          {isManager && (
            <button className={view.name === 'users' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'users' })}>
              مدیریت کاربران
            </button>
          )}
          {isManager && (
            <button className={view.name === 'stagegroups' ? 'navbtn active' : 'navbtn'} onClick={() => setView({ name: 'stagegroups' })}>
              گروه‌های مراحل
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
          <button className="logout" title="تغییر رمز عبور من" onClick={() => setPwOpen(true)}>
            🔑
          </button>
          <button
            className="logout"
            onClick={() => endSession('')}
          >
            خروج
          </button>
        </div>
      </header>
      {/* مرز خطا با کلید نام نما — کرش رندر هر صفحه فقط همان بخش را می‌گیرد، نه کل سامانه را */}
      <main className="content">
        <ErrorBoundary key={view.name + (view.id || '')}>{page}</ErrorBoundary>
      </main>
      {/* تغییر رمز عبور توسط خود کاربر — هر نقشی */}
      {pwOpen && <ChangePasswordModal onClose={() => setPwOpen(false)} />}
      {/* مودال آلارم فعال — در لحظه ورود و سپس طبق بازه تعریف‌شده در قاعده ادمین روی صفحه می‌آید */}
      {alarmModalOpen && alarmList.length > 0 && (
        <AlarmEntryModal
          alarms={alarmList}
          onChanged={reloadAlarms}
          onClose={() => {
            setAlarmModalOpen(false)
            alarmLastShown.current = Date.now() // بستن دستی کاربر — شمارش بازه از نو
          }}
          onOpenRequest={(id) => {
            setAlarmModalOpen(false)
            alarmLastShown.current = Date.now()
            setView({ name: 'detail', id })
          }}
        />
      )}
    </div>
  )
}
