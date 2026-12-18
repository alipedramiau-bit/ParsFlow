import { useState } from 'react'
import { api, setToken } from '../api'

export default function LoginPage({ onLogin, notice }) {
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
        <img className="loginbrand-logo" src="/pension-fund-logo.svg" alt="صندوق‌های بازنشستگی، پس‌انداز و رفاه کارکنان صنعت نفت" />
        <h1>پارس‌فلو</h1>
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
        {notice && <div className="alert notice">{notice}</div>}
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
      </div>
    </div>
  )
}
