import { useState } from 'react'
import { api } from '../api'
import { PRIORITY_LABELS, fmtSize } from '../labels'

export default function RequestForm({ user, onBack, onCreated }) {
  const [title, setTitle] = useState('')
  const [orgName, setOrgName] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState('normal')
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function pickFiles(e) {
    const picked = Array.from(e.target.files || [])
    const tooBig = picked.find((f) => f.size > 20 * 1024 * 1024)
    if (tooBig) {
      setError(`فایل «${tooBig.name}» بزرگ‌تر از ۲۰ مگابایت است`)
      e.target.value = ''
      return
    }
    setError('')
    setFiles(picked)
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const fd = new FormData()
      fd.append('title', title)
      fd.append('org_name', orgName)
      fd.append('description', description)
      fd.append('priority', priority)
      files.forEach((f) => fd.append('files', f))
      const created = await api('/requests', { method: 'POST', formData: fd })
      onCreated(created.id)
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <div className="narrow">
      <div className="pagehead">
        <div>
          <h1>ثبت درخواست شروع چرخه کار</h1>
          <p className="muted">
            درخواست سازمان می‌تواند در این مرحله ناقص باشد؛ پس از تایید درخواست‌کننده، چرخه واقعی با ارجاع به انبار آغاز می‌شود.
          </p>
        </div>
        <button className="btn ghost" onClick={onBack}>
          ← بازگشت به داشبورد
        </button>
      </div>

      {error && <div className="alert error">{error}</div>}

      <form className="card form" onSubmit={submit}>
        <label>
          عنوان پروژه <span className="req">*</span>
        </label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={3} placeholder="مثال: ایجاد شبکه زیرساختی ساختمان مرکزی" />

        <label>
          سازمان درخواست‌دهنده <span className="req">*</span>
        </label>
        <input value={orgName} onChange={(e) => setOrgName(e.target.value)} required minLength={2} placeholder="مثال: شهرداری منطقه ۵" />

        <label>اولویت</label>
        <select value={priority} onChange={(e) => setPriority(e.target.value)}>
          {Object.entries(PRIORITY_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>

        <label>شرح درخواست</label>
        <textarea rows={5} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="شرح کار، محدوده، هرگونه اطلاعات موجود (می‌تواند ناقص باشد)…" />

        <label>ضمیمه‌ها (مستندات، نقشه، صورت‌مجلس و…)</label>
        <input type="file" multiple onChange={pickFiles} className="fileinput" />
        {files.length > 0 && (
          <ul className="filelist">
            {files.map((f) => (
              <li key={f.name}>
                <span>📎 {f.name}</span>
                <span className="muted">{fmtSize(f.size)}</span>
              </li>
            ))}
          </ul>
        )}

        <div className="formactions">
          <button className="btn primary" disabled={busy}>
            {busy ? 'در حال ثبت…' : 'ثبت درخواست'}
          </button>
          <button type="button" className="btn ghost" onClick={onBack} disabled={busy}>
            انصراف
          </button>
        </div>
      </form>
    </div>
  )
}
