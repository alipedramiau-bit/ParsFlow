import { useEffect, useState } from 'react'
import { api } from '../api'
import { PRIORITY_LABELS, fmtSize } from '../labels'
import { stageShort, useUnits } from '../units'

const DEFAULT_SECS = ['sales', 'warehouse', 'technical', 'finance']

/** پیش‌نمایش کوچک نوار مراحل یک گروه — درخواست اولیه و تائید نهایی همیشه ابتدا و انتها */
function FlowPreview({ sections, groupName, units }) {
  return (
    <div className="flowpreview" aria-label={`مراحل گروه ${groupName}`}>
      <span className="fprev">درخواست اولیه</span>
      {(sections || DEFAULT_SECS).map((s) => (
        <span key={s} className="fprev">
          <span className="fparrow">←</span> {stageShort(units, s)}
        </span>
      ))}
      <span className="fprev">
        <span className="fparrow">←</span> تائید نهایی
      </span>
    </div>
  )
}

export default function RequestForm({ user, onBack, onCreated }) {
  const units = useUnits()
  const [title, setTitle] = useState('')
  const [orgName, setOrgName] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState('normal')
  const [files, setFiles] = useState([])
  const [groups, setGroups] = useState(null)
  const [groupId, setGroupId] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // گروه‌های مراحل — تغییر گروه، نوار مراحل همان گروه را زیر فرم نشان می‌دهد
  useEffect(() => {
    api('/stage-groups')
      .then((list) => {
        setGroups(list)
        const def = list.find((g) => g.is_default) || list[0]
        if (def) setGroupId(String(def.id))
      })
      .catch(() => setGroups([]))
  }, [])

  const selected = (groups || []).find((g) => String(g.id) === groupId)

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
      if (groupId) fd.append('stage_group_id', groupId)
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
          <h1>ثبت درخواست اولیه</h1>
          <p className="muted">
            درخواست در بخش «درخواست اولیه» ثبت می‌شود و می‌تواند ناقص باشد؛ پس از ارسال به اولین مرحله گروه مراحل انتخابی ارجاع می‌یابد.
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

        <label>
          گروه مراحل چرخه کار <span className="muted">(ترتیب بخش‌هایی که درخواست طی می‌کند)</span>
        </label>
        <select value={groupId} onChange={(e) => setGroupId(e.target.value)}>
          {(groups || []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
              {g.is_default ? ' — پیش‌فرض سیستم' : ''}
            </option>
          ))}
        </select>
        {selected && (
          <div className="flowpreviewwrap">
            <FlowPreview sections={selected.sections} groupName={selected.name} units={units} />
          </div>
        )}
        {groups !== null && groups.length === 0 && <div className="muted small">هنوز گروه مراحلی تعریف نشده — جریان پیش‌فرض «گروه اصلی» استفاده می‌شود.</div>}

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
