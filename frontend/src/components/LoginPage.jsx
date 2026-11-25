import { useState } from 'react'
import { api, setToken } from '../api'

const DEMO_ACCOUNTS = [
  { username: 'requester', password: '123456', label: 'درخواست‌کننده', name: 'رضا محمدی' },
  { username: 'warehouse', password: '123456', label: 'انبار', name: 'علی اکبری' },
  { username: 'technical', password: '123456', label: 'واحد فنی', name: 'سمیرا کریمی' },
  { username: 'finance', password: '123456', label: 'واحد مالی', name: 'محسن رضایی' },
  { username: 'executor', password: '123456', label: 'مجری', name: 'حسین نادری' },
  { username: 'office', password: '123456', label: 'دفتر شرکت', name: 'مریم صادقی' },
  { username: 'admin', password: 'admin123', label: 'مدیر سیستم', name: 'مدیر' },
]

export default function LoginPage({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const fd = new FormData()
      fd.append('username', username.trim())
      fd.append('password', password)
      const res = await api('/auth/login', { method: 'POST', formData: fd })
      setToken(res.access_token)
      onLogin(res.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="loginwrap">
      <div className="loginhero">
        <div className="logomark">و</div>
        <h1>وپارسا</h1>
        <p>سامانه مدیریت چرخه کار پروژه‌های زیرساختی</p>
        <ul className="flowchips">
          <li>ثبت درخواست با ضمیمه</li>
          <li>انبار</li>
          <li>واحد فنی</li>
          <li>واحد مالی</li>
          <li>مجریان</li>
          <li>تحویل نهایی</li>
        </ul>
      </div>

      <div className="logincard">
        <h2>ورود به سامانه</h2>
        {error && <div className="alert error">{error}</div>}
        <form onSubmit={submit}>
          <label>نام کاربری</label>
          <input value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus />
          <label>رمز عبور</label>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button className="btn primary block" disabled={busy}>
            {busy ? 'در حال ورود…' : 'ورود'}
          </button>
        </form>

        <div className="demo">
          <h3>حساب‌های نمونه (برای کلیک، فرم پر می‌شود)</h3>
          <div className="demogrid">
            {DEMO_ACCOUNTS.map((a) => (
              <button
                key={a.username}
                type="button"
                className="demobtn"
                onClick={() => {
                  setUsername(a.username)
                  setPassword(a.password)
                }}
              >
                <span className="drole">{a.label}</span>
                <span className="duser">{a.username} / {a.password}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
