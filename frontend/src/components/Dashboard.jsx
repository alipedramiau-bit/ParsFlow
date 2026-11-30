import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import {
  PRIORITY_COLORS,
  PRIORITY_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
  fmtDate,
  fmtMoney,
  hasSection,
} from '../labels'

const IN_PROGRESS = ['sales', 'warehouse', 'technical', 'finance', 'final_approval']

const FILTERS = [
  { key: '', label: 'همه' },
  { key: 'initial', label: 'درخواست اولیه' },
  { key: 'sales', label: 'دپارتمان فروش' },
  { key: 'warehouse', label: 'دپارتمان انبار' },
  { key: 'technical', label: 'دپارتمان فنی' },
  { key: 'finance', label: 'دپارتمان مالی' },
  { key: 'final_approval', label: 'تائید نهایی' },
  { key: 'completed', label: 'تکمیل‌شده' },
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

  const isManager = user.role === 'manager'
  const canCreate = hasSection(user, 'initial')

  const visible = useMemo(() => {
    if (!items) return []
    if (filter) return items.filter((r) => r.status === filter)
    return items
  }, [items, filter])

  const stats = useMemo(() => {
    if (!items) return null
    const by = (keys) => items.filter((r) => keys.includes(r.status)).length
    return {
      total: items.length,
      active: by(IN_PROGRESS),
      initial: by(['initial']),
      done: by(['completed']),
      rejected: by(['rejected']),
    }
  }, [items])

  if (error) return <div className="alert error">{error}</div>
  if (!items) return <div className="boot">در حال دریافت درخواست‌ها…</div>

  const subtitle = isManager
    ? 'همه درخواست‌های سامانه — کل چرخه کار از نگاه منیجر'
    : (user.sections || []).some((s) => s !== 'initial')
      ? 'درخواست‌های خود شما + صف بخش‌هایی که منیجر به شما دسترسی داده است'
      : 'درخواست‌های ثبت‌شده توسط شما'

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>داشبورد</h1>
          <p className="muted">{subtitle}</p>
        </div>
        {canCreate && (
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
          <span className="statnum">{stats.initial.toLocaleString('fa-IR')}</span>
          <span className="statlabel">درخواست اولیه</span>
        </div>
        <div className="statcard blue">
          <span className="statnum">{stats.active.toLocaleString('fa-IR')}</span>
          <span className="statlabel">در جریان بخش‌ها</span>
        </div>
        <div className="statcard green">
          <span className="statnum">{stats.done.toLocaleString('fa-IR')}</span>
          <span className="statlabel">تائید و تکمیل‌شده</span>
        </div>
        <div className="statcard red">
          <span className="statnum">{stats.rejected.toLocaleString('fa-IR')}</span>
          <span className="statlabel">رد‌شده</span>
        </div>
      </div>

      <div className="chips">
        {FILTERS.map((f) => (
          <button key={f.key} className={filter === f.key ? 'chip active' : 'chip'} onClick={() => setFilter(f.key)}>
            {f.label}
          </button>
        ))}
      </div>

      {visible.length === 0 ? (
        <div className="empty">
          <p>درخواستی برای نمایش وجود ندارد.</p>
          {canCreate && (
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
                <th>وضعیت / بخش جاری</th>
                <th>برآورد هزینه</th>
                <th>ثبت‌کننده</th>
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
                  <td>{fmtMoney(r.estimated_cost)}</td>
                  <td>{r.creator ? r.creator.full_name : 'کاربر حذف‌شده'}</td>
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
