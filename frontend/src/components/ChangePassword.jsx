import { useState } from 'react'
import { api } from '../api'

/** مودال «تغییر رمز عبور من» — هر کاربر با هر نقشی از نوار بالا رمز خودش را عوض می‌کند؛
    رمز فعلی برای تأیید هویت الزامی است و رمز جدید باید ۶ نویسه یا بیشتر باشد و
    با تکرارش مطابقت داشته باشد. پس از ثبت موفق، نشست با همان توکن ادامه می‌یابد. */
export default function ChangePasswordModal({ onClose }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (next.length < 6) {
      setError('رمز جدید باید حداقل ۶ نویسه باشد')
      return
    }
    if (next !== confirm) {
      setError('تکرار رمز جدید با رمز جدید یکسان نیست')
      return
    }
    setBusy(true)
    try {
      await api('/auth/change-password', { method: 'POST', body: { current_password: current, new_password: next } })
      setDone('رمز عبور شما با موفقیت تغییر کرد — از این پس با رمز جدید وارد شوید')
    } catch (e2) {
      setError(e2.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="pwoverlay" role="dialog" aria-modal="true">
      <div className="pwmodal">
        <div className="pwhead">
          <h2>🔑 تغییر رمز عبور</h2>
          <button className="pwclose" onClick={onClose} title="بستن">
            ✕
          </button>
        </div>
        {done ? (
          <>
            <div className="alert success">{done}</div>
            <div className="formactions">
              <button className="btn primary" onClick={onClose}>
                بستن
              </button>
            </div>
          </>
        ) : (
          <form className="form" onSubmit={submit}>
            <label>
              رمز عبور فعلی <span className="req">*</span>
            </label>
            <input
              type="password"
              required
              autoComplete="current-password"
              placeholder="رمز فعلی‌تان را وارد کنید"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
            <label>
              رمز عبور جدید <span className="req">*</span>
            </label>
            <input
              type="password"
              required
              minLength={6}
              maxLength={128}
              autoComplete="new-password"
              placeholder="حداقل ۶ نویسه"
              value={next}
              onChange={(e) => setNext(e.target.value)}
            />
            <label>
              تکرار رمز جدید <span className="req">*</span>
            </label>
            <input
              type="password"
              required
              minLength={6}
              maxLength={128}
              autoComplete="new-password"
              placeholder="همان رمز جدید"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
            {error && <div className="alert error">{error}</div>}
            <div className="formactions">
              <button className="btn primary" disabled={busy}>
                ثبت رمز جدید
              </button>
              <button type="button" className="btn ghost" disabled={busy} onClick={onClose}>
                انصراف
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
