import { useEffect, useState } from 'react'
import { api } from '../api'
import { SECTION_LABELS, SECTION_SHORT, fmtDate } from '../labels'

const SECTION_KEYS = ['initial', 'sales', 'warehouse', 'technical', 'finance', 'final']
const EMPTY_FORM = { username: '', full_name: '', password: '', phone: '', email: '', sections: [] }

export default function UserManagement({ user, onBack }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [editingId, setEditingId] = useState(null)

  async function load() {
    try {
      setItems(await api('/users'))
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  function toggleSection(k) {
    setForm((f) => ({
      ...f,
      sections: f.sections.includes(k) ? f.sections.filter((s) => s !== k) : [...f.sections, k],
    }))
  }

  function startEdit(u) {
    setEditingId(u.id)
    setForm({ username: u.username, full_name: u.full_name, password: '', phone: u.phone || '', email: u.email || '', sections: [...(u.sections || [])] })
    setError('')
    setMsg('')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function cancelEdit() {
    setEditingId(null)
    setForm(EMPTY_FORM)
  }

  async function submit(e) {
    e.preventDefault()
    if (form.sections.length === 0 && !window.confirm('این کاربر بدون دسترسی به هیچ بخشی ساخته می‌شود. ادامه می‌دهید؟')) return
    setBusy(true)
    setError('')
    setMsg('')
    try {
      if (editingId) {
        const body = { full_name: form.full_name, sections: form.sections, phone: form.phone, email: form.email }
        if (form.password) body.password = form.password
        await api(`/users/${editingId}`, { method: 'PUT', body })
        setMsg(`کاربر «${form.username}» به‌روزرسانی شد`)
      } else {
        await api('/users', {
          method: 'POST',
          body: {
            username: form.username.trim(),
            password: form.password,
            full_name: form.full_name,
            phone: form.phone,
            email: form.email,
            sections: form.sections,
          },
        })
        setMsg(`کاربر «${form.username}» با ${(form.sections.length || 0).toLocaleString('fa-IR')} بخش دسترسی ساخته شد`)
      }
      cancelEdit()
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function toggleActive(u) {
    if (!window.confirm(`${u.is_active ? 'غیرفعال' : 'فعال'}‌سازی حساب «${u.username}»؟`)) return
    setError('')
    setMsg('')
    try {
      await api(`/users/${u.id}`, { method: 'PUT', body: { is_active: !u.is_active } })
      setMsg(`حساب «${u.username}» ${u.is_active ? 'غیرفعال' : 'فعال'} شد`)
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  async function remove(u) {
    if (!window.confirm(`حذف حساب «${u.username}» قابل بازگشت نیست. مطمئن هستید؟`)) return
    setError('')
    setMsg('')
    try {
      await api(`/users/${u.id}`, { method: 'DELETE' })
      setMsg(`کاربر «${u.username}» حذف شد`)
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <div className="pagehead">
        <div>
          <button className="btn ghost back" onClick={onBack}>
            ← داشبورد
          </button>
          <h1>مدیریت کاربران</h1>
          <p className="muted">تعریف کاربران و تعیین دسترسی آن‌ها به یک یا چند بخش از چرخه کار — فقط منیجر</p>
        </div>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      {/* فرم ساخت/ویرایش کاربر */}
      <form className="card form" onSubmit={submit}>
        <h2>{editingId ? `ویرایش کاربر «${form.username}»` : 'تعریف کاربر جدید'}</h2>
        <div className="userform">
          <div>
            <label>نام کاربری {editingId ? '(غیرقابل تغییر)' : <span className="req">*</span>}</label>
            <input
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              required={!editingId}
              disabled={!!editingId}
              placeholder="مثال: warehouse2"
              className="ltr"
            />
          </div>
          <div>
            <label>نام و نام خانوادگی <span className="req">*</span></label>
            <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required placeholder="مثال: علی اکبری — انبار" />
          </div>
          <div>
            <label>{editingId ? 'رمز عبور جدید (خالی = بدون تغییر)' : 'رمز عبور *'}</label>
            <input
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required={!editingId}
              placeholder="حداقل ۶ کاراکتر"
              className="ltr"
            />
          </div>
          <div>
            <label>شماره موبایل</label>
            <input
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
              placeholder="مثال: 09121234567"
              className="ltr"
            />
          </div>
          <div>
            <label>ایمیل</label>
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="مثال: user@company.ir"
              className="ltr"
            />
          </div>
        </div>

        <label>دسترسی به بخش‌ها (یک یا چند بخش)</label>
        <div className="secgrid">
          {SECTION_KEYS.map((k) => (
            <label key={k} className="seccheck">
              <input type="checkbox" checked={form.sections.includes(k)} onChange={() => toggleSection(k)} />
              <span>{SECTION_LABELS[k]}</span>
            </label>
          ))}
        </div>

        <div className="formactions">
          <button className="btn primary" disabled={busy}>
            {editingId ? 'ذخیره تغییرات' : 'ساخت کاربر'}
          </button>
          {editingId && (
            <button type="button" className="btn ghost" onClick={cancelEdit} disabled={busy}>
              انصراف از ویرایش
            </button>
          )}
        </div>
      </form>

      {/* فهرست کاربران */}
      <div className="tablewrap">
        <table className="grid">
          <thead>
            <tr>
              <th>#</th>
              <th>نام کاربری</th>
              <th>نام کامل</th>
              <th>تماس</th>
              <th>بخش‌های مجاز</th>
              <th>وضعیت حساب</th>
              <th>نقش</th>
              <th>اقدام</th>
            </tr>
          </thead>
          <tbody>
            {(items || []).map((u) => (
              <tr key={u.id} className={u.is_active ? '' : 'inactiverow'}>
                <td>{u.id.toLocaleString('fa-IR')}</td>
                <td className="strong ltr">{u.username}</td>
                <td>{u.full_name}</td>
                <td className="small ltr nowrap">
                  {u.phone || u.email ? (
                    <div>
                      {u.phone && <div>{u.phone}</div>}
                      {u.email && <div className="muted">{u.email}</div>}
                    </div>
                  ) : (
                    <span className="muted">—</span>
                  )}
                </td>
                <td>
                  {u.role === 'manager' ? (
                    <span className="sbadge all">همه بخش‌ها + مدیریت کاربران</span>
                  ) : (u.sections || []).length > 0 ? (
                    (u.sections || []).map((s) => (
                      <span key={s} className="sbadge">
                        {SECTION_SHORT[s] || s}
                      </span>
                    ))
                  ) : (
                    <span className="sbadge off">بدون دسترسی</span>
                  )}
                </td>
                <td>
                  <span className={`badge ${u.is_active ? '' : 'offbadge'}`} style={{ background: u.is_active ? '#16a34a' : '#94a3b8' }}>
                    {u.is_active ? 'فعال' : 'غیرفعال'}
                  </span>
                </td>
                <td>{u.role === 'manager' ? 'منیجر' : 'کاربر'}</td>
                <td className="nowrap">
                  {u.role === 'manager' ? (
                    <span className="muted">— حساب سیستم —</span>
                  ) : (
                    <div className="rowbtns">
                      <button className="btn small" onClick={() => startEdit(u)}>
                        ویرایش
                      </button>
                      <button className="btn small warn" onClick={() => toggleActive(u)}>
                        {u.is_active ? 'غیرفعال‌سازی' : 'فعال‌سازی'}
                      </button>
                      <button className="btn small danger" onClick={() => remove(u)}>
                        حذف
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {items === null && <div className="boot">در حال دریافت کاربران…</div>}
      </div>
      <p className="muted usershint">نکته: کاربر غیرفعال نمی‌تواند وارد شود و توکن‌های فعلی او بی‌اعتبار می‌شوند. حساب منیجر قابل ویرایش/حذف نیست.</p>
    </div>
  )
}
