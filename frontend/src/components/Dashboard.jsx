import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import {
  PRIORITY_COLORS,
  PRIORITY_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
  fmtDate,
  hasSection,
} from '../labels'
import DeadlineChip from './DeadlineChip'
import { isUnitKey, unitIdOf, unitName, useUnits } from '../units'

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
  const units = useUnits()
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')
  const [showSectionReport, setShowSectionReport] = useState(false)
  const fetchAtRef = useRef(Date.now()) // زمان آخرین دریافت داده — برای جبران تاخیر شمارش معکوس

  // تیک هر ثانیه — شمارش معکوس مهلت زمانی‌ها روی صفحه زنده به‌روز می‌شود
  const [, setTick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 1000)
    return () => clearInterval(t)
  }, [])

  useEffect(() => {
    api('/requests')
      .then((d) => {
        fetchAtRef.current = Date.now()
        setItems(d)
      })
      .catch((e) => setError(e.message))
  }, [])

  const isManager = user.role === 'manager'
  const canCreate = hasSection(user, 'initial')
  // فیلتر واحدهای سفارشی — منیجر همه واحدها، بقیه واحدهای دسترسی خودشان
  const myUnitKeys = isManager ? units.map((u) => u.key) : (user.sections || []).filter((s) => isUnitKey(s))
  const unitFilters = myUnitKeys.map((k) => ({ key: k, label: unitName(units, unitIdOf(k)) }))

  const visible = useMemo(() => {
    if (!items) return []
    if (!filter) return items
    if (isUnitKey(filter)) return items.filter((r) => r.status === 'custom_stage' && r.stage_unit_id === unitIdOf(filter))
    return items.filter((r) => r.status === filter)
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
        <div className="headbtns">
          <button className="btn" onClick={() => setShowSectionReport((v) => !v)}>
            {showSectionReport ? 'بستن گزارش باکس' : '📋 گزارش باکس من'}
          </button>
          {canCreate && (
            <button className="btn primary" onClick={onNew}>
              + ثبت درخواست جدید
            </button>
          )}
        </div>
      </div>

      {showSectionReport && <SectionReport />}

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
        {unitFilters.map((u) => (
          <button key={u.key} className={filter === u.key ? 'chip active' : 'chip'} onClick={() => setFilter(u.key)}>
            {u.label}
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
                <th>شماره</th>
                <th>عنوان پروژه</th>
                <th>سازمان</th>
                <th>اولویت</th>
                <th>وضعیت / بخش جاری</th>
                <th>مهلت زمانی مرحله جاری</th>
                <th>ثبت‌کننده</th>
                <th>آخرین تغییر</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr key={r.id} onClick={() => onOpen(r.id)}>
                  <td>{r.code ? r.code.toLocaleString('fa-IR') : '—'}</td>
                  <td className="strong">{r.title}</td>
                  <td>{r.org_name}</td>
                  <td>
                    <span className="badge" style={{ background: PRIORITY_COLORS[r.priority] }}>
                      {PRIORITY_LABELS[r.priority]}
                    </span>
                  </td>
                  <td>
                    <span className="badge" style={{ background: STATUS_COLORS[r.status] }}>
                      {r.status === 'custom_stage' ? unitName(units, r.stage_unit_id) : STATUS_LABELS[r.status]}
                    </span>
                  </td>
                  <td>
                    <DeadlineChip dl={r.current_deadline} fetchMs={fetchAtRef.current} />
                  </td>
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

/** گزارش باکس بخش‌ها — با یک دکمه در داشبورد: درخواست‌هایی که الان در صف هر بخش است
 * و درخواست‌هایی که به باکس آمده و به مرحله بعد ارسال شده است */
function SectionReport() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api('/reports/section')
      .then(setData)
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <div className="alert error">{error}</div>
  if (!data) return <div className="boot">در حال تهیه گزارش باکس…</div>

  return (
    <div className="card sectionreport">
      <p className="muted small">گزارش باکس هر بخش: «در باکس» یعنی درخواست اکنون منتظر اقدام این بخش است؛ «ارسال‌شده» یعنی به این باکس آمده بود و به مرحله بعد ارسال شده است.</p>
      {data.sections.map((sec) => (
        <div key={sec.section} className="secbox">
          <h3>
            {sec.section_label}
            <span className="seccounts">
              {sec.queue.length.toLocaleString('fa-IR')} در باکس — {sec.sent.length.toLocaleString('fa-IR')} ارسال‌شده
            </span>
          </h3>
          {sec.queue.length === 0 && sec.sent.length === 0 ? (
            <p className="muted small">هنوز درخواستی به این باکس نرسیده است.</p>
          ) : (
            <div className="tablewrap">
              <table className="grid">
                <thead>
                  <tr>
                    <th>شماره</th>
                    <th>عنوان</th>
                    <th>سازمان</th>
                    <th>وضعیت فعلی</th>
                    <th>برچسب</th>
                  </tr>
                </thead>
                <tbody>
                  {sec.queue.map((r) => (
                    <tr key={'q' + r.id}>
                      <td>{r.code ? r.code.toLocaleString('fa-IR') : '—'}</td>
                      <td className="strong">{r.title}</td>
                      <td>{r.org_name}</td>
                      <td>{r.status_label}</td>
                      <td>
                        <span className="tag-in">در باکس</span>
                      </td>
                    </tr>
                  ))}
                  {sec.sent.map((r) => (
                    <tr key={'s' + r.id}>
                      <td>{r.code ? r.code.toLocaleString('fa-IR') : '—'}</td>
                      <td className="strong">{r.title}</td>
                      <td>{r.org_name}</td>
                      <td>{r.status_label}</td>
                      <td>
                        <span className="tag-sent">ارسال‌شده</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
