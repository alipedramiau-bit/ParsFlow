import { useState } from 'react'
import { api, setToken } from '../api'

const DEMO_ACCOUNTS = [
  { username: 'manager', password: 'WparsA', label: 'منیجر سامانه', name: 'مدیریت کاربران' },
  { username: 'requester', password: '123456', label: 'درخواست اولیه', name: 'رضا محمدی' },
  { username: 'sales', password: '123456', label: 'دپارتمان فروش', name: 'نازگل هدایتی' },
  { username: 'warehouse', password: '123456', label: 'دپارتمان انبار', name: 'علی اکبری' },
  { username: 'technical', password: '123456', label: 'دپارتمان فنی', name: 'سمیرا کریمی' },
  { username: 'finance', password: '123456', label: 'دپارتمان مالی', name: 'محسن رضایی' },
  { username: 'approver', password: '123456', label: 'تائید نهایی', name: 'مریم صادقی' },
  { username: 'multitask', password: '123456', label: 'کاربر چندبخشی', name: 'فروش + مالی' },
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
          <li>۱. درخواست اولیه</li>
          <li>۲. دپارتمان فروش</li>
          <li>۳. دپارتمان انبار</li>
          <li>۴. دپارتمان فنی</li>
          <li>۵. دپارتمان مالی</li>
          <li>۶. تائید نهایی</li>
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
                <span className="dname">{a.name}</span>
                <span className="duser">{a.username} / {a.password}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
