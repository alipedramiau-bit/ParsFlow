import { useEffect, useState } from 'react'
import { api } from '../api'
import { STATUS_LABELS, fmtDate } from '../labels'

/** سطل درخواست‌های حذف‌شده — فقط منیجر؛ هر درخواست با یک کلیک به چرخه کار برمی‌گردد */
export default function TrashPage({ onBack }) {
  const [rows, setRows] = useState(null)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      setRows(await api('/requests/deleted'))
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function restore(r) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/requests/${r.id}/restore`, { method: 'POST' })
      setMsg(`درخواست شماره ${(r.code || r.id).toLocaleString('fa-IR')} «${r.title}» به چرخه کار بازیابی شد`)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="pagehead">
        <div>
          <button className="btn ghost back" onClick={onBack}>
            ← داشبورد
          </button>
          <h1>درخواست‌های حذف‌شده</h1>
          <p className="muted">سطل بازیابی منیجر — درخواست‌های حذف‌شده از همه فهرست‌ها کنار گذاشته شده‌اند و با «بازیابی» به چرخه کار برمی‌گردند</p>
        </div>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      {rows === null ? (
        <div className="boot">در حال دریافت فهرست…</div>
      ) : rows.length === 0 ? (
        <p className="muted card">سطل خالی است — هیچ درخواستی حذف نشده است.</p>
      ) : (
        <div className="tablewrap">
          <table className="grid">
            <thead>
              <tr>
                <th>شماره</th>
                <th>عنوان پروژه</th>
                <th>سازمان</th>
                <th>وضعیت</th>
                <th>تاریخ حذف</th>
                <th>حذف‌کننده</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>{r.code ? r.code.toLocaleString('fa-IR') : '—'}</td>
                  <td className="strong">{r.title}</td>
                  <td>{r.org_name}</td>
                  <td>{STATUS_LABELS[r.status] || r.status}</td>
                  <td className="muted nowrap">{fmtDate(r.deleted_at)}</td>
                  <td>{r.deleted_by ? r.deleted_by.full_name : '—'}</td>
                  <td>
                    <button className="btn small primary" disabled={busy} onClick={() => restore(r)}>
                      بازیابی
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
