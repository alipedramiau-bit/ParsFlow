import { useEffect, useState } from 'react'
import { api, fetchToDisk } from '../api'
import { fmtDate } from '../labels'
import { stageLabel, stageShort, useUnits } from '../units'
import AlarmRules from './AlarmRules'

const SECTION_KEYS = ['initial', 'sales', 'warehouse', 'technical', 'finance', 'final']
const EMPTY_FORM = { username: '', full_name: '', password: '', phone: '', email: '', role: 'user', sections: [], groups: [] }

export default function UserManagement({ user, onBack }) {
  const units = useUnits()
  const [items, setItems] = useState(null)
  const [groups, setGroups] = useState([]) // گروه‌های کاری برای assign به کاربران
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [editingId, setEditingId] = useState(null)
  const [restoreFile, setRestoreFile] = useState(null)
  const [showDeleted, setShowDeleted] = useState(false)
  const [deletedItems, setDeletedItems] = useState(null)

  async function load() {
    try {
      setItems(await api('/users'))
    } catch (e) {
      setError(e.message)
    }
  }

  async function loadGroups() {
    try {
      setGroups(await api('/stage-groups'))
    } catch (e) {
      setError(e.message)
    }
  }

  async function loadDeleted() {
    try {
      setDeletedItems(await api('/users/deleted'))
    } catch (e) {
      setError(e.message)
    }
  }

  function toggleDeleted() {
    const next = !showDeleted
    setShowDeleted(next)
    if (next && deletedItems === null) loadDeleted()
  }

  async function restoreUser(u) {
    if (!window.confirm(`بازگرداندن حساب «${u.username}» و فعال‌سازی دوباره آن؟`)) return
    setError('')
    setMsg('')
    try {
      await api(`/users/${u.id}/restore`, { method: 'POST' })
      setMsg(`کاربر «${u.username}» بازگردانده شد و فعال است`)
      await Promise.all([load(), loadDeleted()])
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
    loadGroups()
  }, [])

  function toggleSection(k) {
    setForm((f) => ({
      ...f,
      sections: f.sections.includes(k) ? f.sections.filter((s) => s !== k) : [...f.sections, k],
    }))
  }

  function toggleGroup(id) {
    setForm((f) => ({
      ...f,
      groups: f.groups.includes(id) ? f.groups.filter((g) => g !== id) : [...f.groups, id],
    }))
  }

  // دسترسی مؤثر پیش‌نمایش فرم: دسترسی مستقیم + مراحل همه گروه‌های کاری تیک‌خورده
  const effectiveKeys = (() => {
    const keys = [...form.sections]
    for (const g of groups) {
      if (form.groups.includes(g.id)) {
        for (const k of g.sections || []) {
          if (!keys.includes(k)) keys.push(k)
        }
      }
    }
    return keys
  })()

  function startEdit(u) {
    setEditingId(u.id)
    setForm({ username: u.username, full_name: u.full_name, password: '', phone: u.phone || '', email: u.email || '', role: u.role, sections: [...(u.sections || [])], groups: [...(u.groups || [])] })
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
    if (form.role !== 'manager' && form.sections.length === 0 && form.groups.length === 0 && !window.confirm('این کاربر بدون دسترسی به هیچ بخشی یا گروه کاری ساخته می‌شود. ادامه می‌دهید؟')) return
    setBusy(true)
    setError('')
    setMsg('')
    try {
      if (editingId) {
        const body = { full_name: form.full_name, role: form.role, sections: form.role === 'manager' ? [] : form.sections, groups: form.role === 'manager' ? [] : form.groups, phone: form.phone, email: form.email }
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
            role: form.role,
            phone: form.phone,
            email: form.email,
            sections: form.role === 'manager' ? [] : form.sections,
            groups: form.role === 'manager' ? [] : form.groups,
          },
        })
        setMsg(
          form.role === 'manager'
            ? `مدیر سامانه «${form.username}» با دسترسی کامل به همه بخش‌ها ساخته شد`
            : `کاربر «${form.username}» با ${((form.sections.length || 0) + (form.groups.length || 0)).toLocaleString('fa-IR')} بخش/گروه دسترسی ساخته شد`
        )
      }
      cancelEdit()
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function downloadBackup() {
    setBusy(true)
    setError('')
    try {
      await fetchToDisk('/admin/backup', 'wparsa-backup.zip')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function doRestore() {
    if (!restoreFile) {
      setError('ابتدا فایل پشتیبان (ZIP) را انتخاب کنید')
      return
    }
    if (!window.confirm('بازیابی، همه داده‌های فعلی (دیتابیس و ضمیمه‌ها) را با محتوای فایل پشتیبان جایگزین می‌کند. مطمئن هستید؟')) return
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const fd = new FormData()
      fd.append('file', restoreFile)
      const res = await api('/admin/restore', { method: 'POST', formData: fd })
      setMsg(
        `بازیابی کامل شد — ${res.counts.requests.toLocaleString('fa-IR')} درخواست و ${res.counts.users.toLocaleString('fa-IR')} کاربر بازیابی شد. اگر ورود شما کار نکرد، دوباره وارد شوید.`
      )
      setRestoreFile(null)
      await load()
    } catch (e) {
      setError(e.message)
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
    if (!window.confirm(`حذف حساب «${u.username}»؟ درخواست‌ها، اقدام‌ها، پیام‌ها و امتیازهای ثبت‌شده او حذف نمی‌شوند و با نام خودش حفظ می‌مانند؛ بعداً از بخش «کاربران حذف‌شده» قابل بازگشت است. ادامه می‌دهید؟`)) return
    setError('')
    setMsg('')
    try {
      const res = await api(`/users/${u.id}`, { method: 'DELETE' })
      setMsg(
        res && res.soft_deleted
          ? `کاربر «${res.username}» حذف شد — ${(res.preserved.requests || 0).toLocaleString('fa-IR')} درخواست، ${(res.preserved.logs || 0).toLocaleString('fa-IR')} اقدام و ${(res.preserved.messages || 0).toLocaleString('fa-IR')} پیام او با نامش حفظ شد`
          : `کاربر «${u.username}» به‌طور کامل حذف شد`
      )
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
          <p className="muted">تعریف کاربران و تعیین دسترسی آن‌ها با «گروه‌های کاری» (دسترسی به همه مراحل هر گروه) و دسترسی مستقیم به بخش‌ها — فقط منیجر</p>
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
          <div>
            <label>نقش کاربر</label>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="user">کاربر عادی — دسترسی با انتخاب بخش‌ها</option>
              <option value="manager">مدیر سامانه — دسترسی کامل</option>
            </select>
          </div>
        </div>

        {form.role === 'manager' ? (
          <p className="muted small">
            نقش «مدیر سامانه» به این حساب دسترسی کامل می‌دهد: همه بخش‌های چرخه کار + امتیازدهی کیفیت + گزارش تحلیل + پشتیبان‌گیری/بازیابی و مدیریت کاربران — نیازی به انتخاب بخش نیست.
          </p>
        ) : (
          <>
            <label>گروه‌های کاری کاربر (دسترسی به همه مراحل هر گروه)</label>
            <div className="secgrid">
              {groups.map((g) => (
                <label key={g.id} className="seccheck">
                  <input type="checkbox" checked={form.groups.includes(g.id)} onChange={() => toggleGroup(g.id)} />
                  <span>
                    {g.name} <span className="muted small">({(g.sections || []).map((k) => stageShort(units, k)).join(' ← ') || '—'})</span>
                  </span>
                </label>
              ))}
            </div>
            {groups.length === 0 && <p className="muted small">هنوز گروه کاری‌ای تعریف نشده — در بخش «گروه‌های مراحل» می‌توانید گروه بسازید.</p>}
            <label style={{ marginTop: 12 }}>دسترسی مستقیم به بخش‌ها و واحدهای سفارشی (اختیاری — برای درخواست اولیه، تائید نهایی و حالت‌های خاص)</label>
            <div className="secgrid">
              {[...SECTION_KEYS, ...units.map((u) => u.key)].map((k) => (
                <label key={k} className="seccheck">
                  <input type="checkbox" checked={form.sections.includes(k)} onChange={() => toggleSection(k)} />
                  <span>{stageLabel(units, k)}</span>
                </label>
              ))}
            </div>
            <p className="muted small">
              دسترسی مؤثر این کاربر: {effectiveKeys.length > 0 ? effectiveKeys.map((k) => stageShort(units, k)).join('، ') : '—'} — هر مرحله‌ای که در گروه‌های کاری تیک‌خورده باشد یا مستقیم انتخاب شود فعال است؛ ویرایش مراحل یک گروه، دسترسی همه کاربرانِ آن گروه را بلافاصله به‌روز می‌کند.
            </p>
          </>
        )}

        <div className="formactions">
          <button className="btn primary" disabled={busy}>
            {editingId ? 'ذخیره تغییرات' : form.role === 'manager' ? 'ساخت مدیر سامانه' : 'ساخت کاربر'}
          </button>
          {editingId && (
            <button type="button" className="btn ghost" onClick={cancelEdit} disabled={busy}>
              انصراف از ویرایش
            </button>
          )}
        </div>
      </form>

      {/* پشتیبان‌گیری و بازیابی دیتابیس */}
      <div className="card">
        <h2>پشتیبان‌گیری و بازیابی دیتابیس</h2>
        <p className="muted small">
          نسخه پشتیبان یک فایل ZIP شامل دیتابیس کامل + همه فایل‌های ضمیمه است. برای بازیابی، فایل پشتیبان را انتخاب کنید — همه داده‌های فعلی با نسخه پشتیبان جایگزین می‌شود؛ پیش از بازیابی، پشتیبان خودکار وضعیت فعلی روی سرور در پوشه backups/ نگه داشته می‌شود.
        </p>
        <div className="btngroup">
          <button className="btn primary" onClick={downloadBackup} disabled={busy}>
            ⬇ دریافت نسخه پشتیبان
          </button>
          <input
            type="file"
            accept=".zip"
            className="fileinput"
            onChange={(e) => setRestoreFile(e.target.files[0] || null)}
          />
          <button className="btn danger" onClick={doRestore} disabled={busy || !restoreFile}>
            ♻ بازیابی از این فایل
          </button>
        </div>
        {restoreFile && (
          <p className="muted small">
            فایل انتخاب‌شده: <strong>{restoreFile.name}</strong> ({restoreFile.size.toLocaleString('fa-IR')} بایت)
          </p>
        )}
      </div>

      {/* بخش تعریف آلارم — ادمین گروه‌های آلارم را تعریف می‌کند */}
      <AlarmRules />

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
                  ) : (u.sections || []).length === 0 && (u.groups || []).length === 0 ? (
                    <span className="sbadge off">بدون دسترسی</span>
                  ) : (
                    [
                      ...(u.groups || []).map((gid) => {
                        const g = groups.find((x) => x.id === gid)
                        return (
                          <span key={`g${gid}`} className="sbadge groupbadge">
                            🗂 {g ? g.name : `گروه ${gid}`}
                          </span>
                        )
                      }),
                      ...(u.sections || []).map((s) => (
                        <span key={s} className="sbadge">
                          {stageShort(units, s)}
                        </span>
                      )),
                    ]
                  )}
                </td>
                <td>
                  <span className={`badge ${u.is_active ? '' : 'offbadge'}`} style={{ background: u.is_active ? '#16a34a' : '#94a3b8' }}>
                    {u.is_active ? 'فعال' : 'غیرفعال'}
                  </span>
                </td>
                <td>{u.id === user.id ? 'منیجر (حساب شما)' : u.role === 'manager' ? 'منیجر' : 'کاربر'}</td>
                <td className="nowrap">
                  {u.id === user.id ? (
                    <span className="muted">— حساب شما —</span>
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

      {/* کاربران حذف‌شده (حذف نرم) — رکوردهای آن‌ها با نامشان حفظ شده و قابل بازگشت است */}
      <div className="card">
        <button type="button" className="btn ghost" onClick={toggleDeleted} disabled={busy}>
          {showDeleted ? '▲ بستن کاربران حذف‌شده' : '▼ کاربران حذف‌شده'}
        </button>
        <p className="muted small">
          کاربر حذف‌شده از ورود، فهرست کاربران و گیرندگان پیام خارج می‌شود ولی همه رکوردهای ثبت‌شده او با نام خودش در سامانه باقی می‌ماند.
        </p>
        {showDeleted && (
          <div className="tablewrap">
            <table className="grid">
              <thead>
                <tr>
                  <th>#</th>
                  <th>نام کاربری</th>
                  <th>نام کامل</th>
                  <th>نقش</th>
                  <th>وضعیت</th>
                  <th>اقدام</th>
                </tr>
              </thead>
              <tbody>
                {(deletedItems || []).map((u) => (
                  <tr key={u.id} className="inactiverow">
                    <td>{u.id.toLocaleString('fa-IR')}</td>
                    <td className="strong ltr">{u.username}</td>
                    <td>{u.full_name}</td>
                    <td>{u.role === 'manager' ? 'منیجر' : 'کاربر'}</td>
                    <td>
                      <span className="badge offbadge" style={{ background: '#94a3b8' }}>
                        حذف‌شده
                      </span>
                    </td>
                    <td>
                      <button className="btn small" onClick={() => restoreUser(u)}>
                        بازگرداندن
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {deletedItems !== null && deletedItems.length === 0 && <div className="muted small">هیچ کاربر حذف‌شده‌ای وجود ندارد</div>}
            {deletedItems === null && <div className="boot">در حال دریافت…</div>}
          </div>
        )}
      </div>
      <p className="muted usershint">
        نکته‌ها: غیرفعال‌سازی کاربر هیچ داده‌ای حذف نمی‌کند. حذف کاربر دارای داده «حذف نرم» است — رکوردهای ثبت‌شده او با نام خودش حفظ می‌شوند و از بخش «کاربران حذف‌شده» قابل بازگشت است؛ حذف کامل فقط برای کاربران بدون هیچ داده ثبت‌شده انجام می‌شود. نام کاربری کاربر حذف‌شده برای حفظ یکپارچگی تاریخچه آزاد نمی‌شود. کاربر غیرفعال نمی‌تواند وارد شود و همیشه حداقل یک مدیر فعال باید باقی بماند.
      </p>
    </div>
  )
}
