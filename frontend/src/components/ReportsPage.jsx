import { useEffect, useState } from 'react'
import { api, fetchToDisk } from '../api'
import {
  ACTION_LABELS,
  PRIORITY_COLORS,
  PRIORITY_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
  fmtMoney,
} from '../labels'

/** شش وضعیت چرخه جاری — برای نمودار صف مراحل و میانگین توقف */
const CYCLE = ['initial', 'sales', 'warehouse', 'technical', 'finance', 'final_approval']

function fmtDwell(sec) {
  if (sec === null || sec === undefined) return '—'
  if (sec < 3600) return Math.max(1, Math.round(sec / 60)).toLocaleString('fa-IR') + ' دقیقه'
  if (sec < 172800) return (sec / 3600).toLocaleString('fa-IR', { maximumFractionDigits: 1 }) + ' ساعت'
  return (sec / 86400).toLocaleString('fa-IR', { maximumFractionDigits: 1 }) + ' روز'
}

function fmtCycle(sec) {
  if (sec === null || sec === undefined) return '—'
  if (sec < 86400) return fmtDwell(sec)
  return (sec / 86400).toLocaleString('fa-IR', { maximumFractionDigits: 1 }) + ' روز'
}

/** نمودار میله‌ای افقی با CSS خالص — بدون کتابخانه خارجی */
function Bars({ rows, empty }) {
  if (!rows.length || rows.every((r) => r.value === 0)) return <p className="muted">{empty || 'داده‌ای موجود نیست.'}</p>
  const max = Math.max(...rows.map((r) => r.value), 1)
  return (
    <div className="bars">
      {rows.map((r) => (
        <div key={r.label} className="barrow">
          <span className="barlabel">{r.label}</span>
          <div className="bartrack">
            <div className="barfill" style={{ width: `${Math.max((r.value / max) * 100, 1.5)}%`, background: r.color || 'var(--primary)' }} />
          </div>
          <span className="barval">{r.text ?? r.value.toLocaleString('fa-IR')}</span>
        </div>
      ))}
    </div>
  )
}

export default function ReportsPage({ user, onOpen }) {
  const [rep, setRep] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api('/reports/summary')
      .then(setRep)
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <div className="alert error">{error}</div>
  if (!rep) return <div className="boot">در حال محاسبه گزارش‌ها…</div>

  const isManager = user.role === 'manager'
  const activeCount = CYCLE.reduce((s, k) => s + (rep.by_status[k] || 0), 0)

  const statusRows = Object.entries(rep.by_status).map(([k, v]) => ({
    label: STATUS_LABELS[k] || k,
    value: v,
    color: STATUS_COLORS[k],
  }))
  const dwellRows = CYCLE.map((k) => ({
    label: STATUS_LABELS[k],
    value: rep.stage_dwell[k] || 0,
    color: STATUS_COLORS[k],
    text: fmtDwell(rep.stage_dwell[k]),
  }))
  const throughputRows = Object.entries(rep.throughput).map(([k, v]) => ({
    label: ACTION_LABELS[k] || k,
    value: v,
    color: '#2563eb',
  }))

  async function exportCsv() {
    setBusy(true)
    try {
      await fetchToDisk('/reports/requests.csv', 'wparsa-report.csv')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="reports">
      <div className="pagehead">
        <div>
          <h1>گزارشات</h1>
          <p className="muted">
            آمار زنده چرخه کار — {isManager ? 'کل سامانه از نگاه منیجر' : 'فقط درخواست‌های در دامنه دسترسی شما'} — به‌روزرسانی با هر بار بازکردن صفحه
          </p>
        </div>
        <button className="btn" onClick={exportCsv} disabled={busy}>
          ⬇ دریافت CSV
        </button>
      </div>

      {/* کارت‌های کلیدی */}
      <div className="stats">
        <div className="statcard">
          <span className="statnum">{rep.total.toLocaleString('fa-IR')}</span>
          <span className="statlabel">کل درخواست‌ها</span>
        </div>
        <div className="statcard blue">
          <span className="statnum">{activeCount.toLocaleString('fa-IR')}</span>
          <span className="statlabel">در جریان بخش‌ها</span>
        </div>
        <div className="statcard green">
          <span className="statnum">{(rep.by_status.completed || 0).toLocaleString('fa-IR')}</span>
          <span className="statlabel">تکمیل‌شده</span>
        </div>
        <div className="statcard red">
          <span className="statnum">{(rep.by_status.rejected || 0).toLocaleString('fa-IR')}</span>
          <span className="statlabel">ردشده</span>
        </div>
        <div className="statcard green">
          <span className="statnum strong">{fmtMoney(rep.cost.completed_total)}</span>
          <span className="statlabel">هزینه برآورد تکمیل‌شده‌ها</span>
        </div>
      </div>

      <div className="reportgrid">
        <div className="card">
          <h2>وضعیت درخواست‌ها</h2>
          <Bars rows={statusRows} />
        </div>

        <div className="card">
          <h2>میانگین توقف در هر مرحله</h2>
          <p className="muted small">میانگین زمانی که درخواست‌ها در صف هر بخش مانده‌اند — شاخص گلوگاه چرخه کار</p>
          <Bars rows={dwellRows} />
        </div>

        <div className="card">
          <h2>کارنامه اقدام بخش‌ها</h2>
          <p className="muted small">تعداد اقدام ثبت‌شده هر بخش در تاریخچه درخواست‌های قابل مشاهده</p>
          <Bars rows={throughputRows} />
        </div>

        <div className="card">
          <h2>روند ۳۰ روز اخیر</h2>
          <div className="trendchips">
            <div className="trendchip">
              <span className="num">{rep.recent_30d.created.toLocaleString('fa-IR')}</span>
              <span className="muted">درخواست ثبت‌شده</span>
            </div>
            <div className="trendchip green">
              <span className="num">{rep.recent_30d.completed.toLocaleString('fa-IR')}</span>
              <span className="muted">تکمیل‌شده</span>
            </div>
            <div className="trendchip red">
              <span className="num">{rep.recent_30d.rejected.toLocaleString('fa-IR')}</span>
              <span className="muted">ردشده</span>
            </div>
          </div>
          <p className="muted small" style={{ marginTop: 12 }}>
            میانگین مدت کل چرخه کار (از ثبت تا تائید نهایی): <strong>{fmtCycle(rep.avg_cycle_seconds)}</strong>
            {rep.cost.completed_avg > 0 && (
              <>
                {' '}— میانگین برآورد هزینه تکمیل‌شده‌ها: <strong>{fmtMoney(rep.cost.completed_avg)}</strong>
              </>
            )}
          </p>
        </div>
      </div>

      {/* کندترین درخواست‌های در جریان */}
      <div className="card">
        <h2>کندترین درخواست‌های در جریان</h2>
        <p className="muted small">درخواست‌های فعالی که بیشترین روز را بی‌جابه‌جایی در یک مرحله مانده‌اند — برای پیگیری سریع کلیک کنید</p>
        {rep.slowest.length === 0 ? (
          <p className="muted">درخواست فعالی برای نمایش وجود ندارد.</p>
        ) : (
          <div className="tablewrap">
            <table className="grid">
              <thead>
                <tr>
                  <th>#</th>
                  <th>عنوان پروژه</th>
                  <th>سازمان</th>
                  <th>مرحله جاری</th>
                  <th>اولویت</th>
                  <th>روزهای بدون جابه‌جایی</th>
                </tr>
              </thead>
              <tbody>
                {rep.slowest.map((x) => (
                  <tr key={x.id} onClick={() => onOpen(x.id)}>
                    <td>{x.id.toLocaleString('fa-IR')}</td>
                    <td className="strong">{x.title}</td>
                    <td>{x.org_name}</td>
                    <td>
                      <span className="badge" style={{ background: STATUS_COLORS[x.status] }}>
                        {STATUS_LABELS[x.status]}
                      </span>
                    </td>
                    <td>
                      <span className="badge" style={{ background: PRIORITY_COLORS[x.priority] }}>
                        {PRIORITY_LABELS[x.priority]}
                      </span>
                    </td>
                    <td className="strong">{x.days_stuck.toLocaleString('fa-IR', { maximumFractionDigits: 1 })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
