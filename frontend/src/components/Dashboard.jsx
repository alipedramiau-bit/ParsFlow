import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { PRIORITY_COLORS, PRIORITY_LABELS, STATUS_COLORS, STATUS_LABELS, fmtDate, fmtMoney } from '../labels'

const IN_PROGRESS = ['pending_approval', 'warehouse', 'technical', 'finance', 'executing', 'office_review']

const FILTERS = [
  { key: '', label: 'همه' },
  { key: 'draft', label: STATUS_LABELS.draft },
  { key: 'pending_approval', label: STATUS_LABELS.pending_approval },
  { key: 'warehouse', label: 'انبار' },
  { key: 'technical', label: 'واحد فنی' },
  { key: 'finance', label: 'واحد مالی' },
  { key: 'executing', label: 'در دست اجرا' },
  { key: 'office_review', label: 'بررسی دفتر' },
  { key: 'completed', label: 'تحویل‌شده' },
  { key: 'rejected', label: 'رد‌شده' },
]

export default function Dashboard({ user, onOpen, onNew }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')

  useEffect(() => {
    api('/requests')
      .then(setItems)
      .catch((e) => setError(e.message))
  }, [])

  const visible = useMemo(() => {
    if (!items) return []
    if (user.role === 'admin' && filter) return items.filter((r) => r.status === filter)
    return items
  }, [items, filter, user.role])

  const stats = useMemo(() => {
    if (!items) return null
    const by = (keys) => items.filter((r) => keys.includes(r.status)).length
    return {
      total: items.length,
      active: by(IN_PROGRESS),
      done: by(['completed']),
      rejected: by(['rejected']),
    }
  }, [items])

  if (error) return <div className="alert error">{error}</div>
  if (!items) return <div className="boot">در حال دریافت درخواست‌ها…</div>

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>داشبورد</h1>
          <p className="muted">
            {user.role === 'admin'
              ? 'همه درخواست‌های سامانه'
              : user.role === 'requester'
                ? 'درخواست‌های ثبت‌شده توسط شما'
                : 'صف کاری واحد شما — درخواست‌هایی که اکنون نوبت اقدام شماست'}
          </p>
        </div>
        {(user.role === 'requester' || user.role === 'admin') && (
          <button className="btn primary" onClick={onNew}>
            + ثبت درخواست جدید
          </button>
        )}
      </div>

      <div className="stats">
        <div className="statcard">
          <span className="statnum">{stats.total.toLocaleString('fa-IR')}</span>
          <span className="statlabel">کل درخواست‌ها</span>
        </div>
        <div className="statcard blue">
          <span className="statnum">{stats.active.toLocaleString('fa-IR')}</span>
          <span className="statlabel">در جریان</span>
        </div>
        <div className="statcard green">
          <span className="statnum">{stats.done.toLocaleString('fa-IR')}</span>
          <span className="statlabel">تحویل نهایی‌شده</span>
        </div>
        <div className="statcard red">
          <span className="statnum">{stats.rejected.toLocaleString('fa-IR')}</span>
          <span className="statlabel">رد‌شده</span>
        </div>
      </div>

      {user.role === 'admin' && (
        <div className="chips">
          {FILTERS.map((f) => (
            <button key={f.key} className={filter === f.key ? 'chip active' : 'chip'} onClick={() => setFilter(f.key)}>
              {f.label}
            </button>
          ))}
        </div>
      )}

      {visible.length === 0 ? (
        <div className="empty">
          <p>درخواستی برای نمایش وجود ندارد.</p>
          {user.role === 'requester' && (
            <p className="muted">برای شروع، از دکمه «ثبت درخواست جدید» استفاده کنید — ثبت اولیه می‌تواند ناقص باشد و بعداً ضمیمه اضافه شود.</p>
          )}
        </div>
      ) : (
        <div className="tablewrap">
          <table className="grid">
            <thead>
              <tr>
                <th>#</th>
                <th>عنوان پروژه</th>
                <th>سازمان</th>
                <th>اولویت</th>
                <th>وضعیت</th>
                <th>پیشرفت</th>
                <th>برآورد هزینه</th>
                <th>آخرین تغییر</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr key={r.id} onClick={() => onOpen(r.id)}>
                  <td>{r.id.toLocaleString('fa-IR')}</td>
                  <td className="strong">{r.title}</td>
                  <td>{r.org_name}</td>
                  <td>
                    <span className="badge" style={{ background: PRIORITY_COLORS[r.priority] }}>
                      {PRIORITY_LABELS[r.priority]}
                    </span>
                  </td>
                  <td>
                    <span className="badge" style={{ background: STATUS_COLORS[r.status] }}>
                      {STATUS_LABELS[r.status]}
                    </span>
                  </td>
                  <td>
                    <div className="mini-progress">
                      <div className="mini-fill" style={{ width: r.progress_pct + '%' }} />
                    </div>
                    <span className="pct">{Math.round(r.progress_pct).toLocaleString('fa-IR')}٪</span>
                  </td>
                  <td>{fmtMoney(r.estimated_cost)}</td>
                  <td className="muted nowrap">{fmtDate(r.updated_at)}</td>
                  <td>
                    <button className="btn small" onClick={(e) => { e.stopPropagation(); onOpen(r.id) }}>
                      مشاهده
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
