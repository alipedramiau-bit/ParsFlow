import { useEffect, useState } from 'react'
import { api } from '../api'
import { SECTION_LABELS, SECTION_SHORT, faDigits } from '../labels'

const MIDDLE = [
  { key: 'sales', label: 'فروش' },
  { key: 'warehouse', label: 'انبار' },
  { key: 'technical', label: 'فنی' },
  { key: 'finance', label: 'مالی' },
]

// کلید استپر تائید نهایی در SECTION_SHORT با نام final آمده — اینجا با کلید وضعیت هم پوشش داده می‌شود
const STEP_SHORT = { ...SECTION_SHORT, final_approval: 'تائید نهایی' }

const EMPTY = { name: '', sections: [] }

/** نوار مراحل یک گروه به شکل نوار چرخه کار — درخواست اولیه و تائید نهایی همیشه ابتدا و انتها */
function GroupFlow({ sections }) {
  const keys = ['initial', ...(sections || []), 'final_approval']
  return (
    <div className="miniflow">
      {keys.map((s, i) => (
        <span key={s} className="mfstep">
          <span className={`mfdot ${i === 0 || i === keys.length - 1 ? 'mfedge' : ''}`}>{faDigits(i + 1)}</span>
          <span className="mflabel">{STEP_SHORT[s] || s}</span>
          {i < keys.length - 1 && <span className="mfline" />}
        </span>
      ))}
    </div>
  )
}

/** راهبری گروه‌های مراحل — فقط ادمین سامانه (منیجر): ترتیب بخش‌های میانی چرخه کار را
    به‌صورت گروه نام‌دار تعریف می‌کند و می‌تواند مراحل هر گروه را اضافه/کم کند و جابه‌جا نماید؛
    «گروه اصلی» پیش‌فرض سیستم است — حذف آن ممکن نیست ولی مراحلش قابل ویرایش است */
export default function StageGroups({ onBack }) {
  const [groups, setGroups] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [editingId, setEditingId] = useState(null)
  const [editingDefault, setEditingDefault] = useState(false)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      setGroups(await api('/stage-groups'))
    } catch (e) {
      setError(e.message)
    }
  }
  useEffect(() => {
    load()
  }, [])

  function addSection(key) {
    if (form.sections.includes(key)) return
    setForm({ ...form, sections: [...form.sections, key] })
  }
  function move(idx, dir) {
    const arr = [...form.sections]
    const j = idx + dir
    if (j < 0 || j >= arr.length) return
    ;[arr[idx], arr[j]] = [arr[j], arr[idx]]
    setForm({ ...form, sections: arr })
  }
  function removeSection(key) {
    setForm({ ...form, sections: form.sections.filter((s) => s !== key) })
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const body = { name: editingDefault ? 'گروه اصلی' : form.name, sections: form.sections }
      if (editingId) {
        await api(`/stage-groups/${editingId}`, { method: 'PATCH', body })
        setMsg(`گروه مراحل «${editingDefault ? 'گروه اصلی' : form.name}» ویرایش شد`)
      } else {
        await api('/stage-groups', { method: 'POST', body })
        setMsg(`گروه مراحل «${form.name}» تعریف شد — درخواست‌های جدید می‌توانند از آن استفاده کنند`)
      }
      setForm(EMPTY)
      setEditingId(null)
      setEditingDefault(false)
      await load()
    } catch (e2) {
      setError(e2.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(grp) {
    if (!window.confirm(`گروه مراحل «${grp.name}» حذف شود؟ گروه در حال استفاده در درخواست‌ها حذف نمی‌شود.`)) return
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/stage-groups/${grp.id}`, { method: 'DELETE' })
      setMsg(`گروه مراحل «${grp.name}» حذف شد`)
      if (editingId === grp.id) {
        setEditingId(null)
        setEditingDefault(false)
        setForm(EMPTY)
      }
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="narrow wide">
      <div className="pagehead">
        <div>
          <h1>گروه‌های مراحل</h1>
          <p className="muted">
            هر گروه، ترتیب بخش‌های میانی چرخه کار را تعیین می‌کند — درخواست اولیه و تائید نهایی همیشه ابتدا و انتهای جریان‌اند. ادمین می‌تواند در هر گروه مرحله اضافه یا کم کند و ترتیب را عوض کند. در فرم ثبت درخواست، با تغییر گروه، مراحل همان گروه دیده می‌شود و درخواست روی جریان گروه خودش پیش می‌رود. «گروه اصلی» پیش‌فرض سیستم است — حذف آن ممکن نیست ولی مراحلش قابل ویرایش است.
          </p>
        </div>
        <button className="btn ghost back" onClick={onBack}>
          ← داشبورد
        </button>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      <div className="card">
        <h2>{editingId ? (editingDefault ? 'ویرایش مراحل گروه اصلی' : 'ویرایش گروه مراحل') : 'تعریف گروه مراحل جدید'}</h2>
        <form className="form" onSubmit={submit}>
          <label>
            نام گروه <span className="req">*</span>
          </label>
          <input
            required
            minLength={2}
            maxLength={120}
            disabled={editingDefault}
            title={editingDefault ? 'نام گروه اصلی پیش‌فرض سیستم ثابت است — فقط مراحل قابل تغییرند' : undefined}
            placeholder="مثلاً: فرآیند سبک، چرخه تامین سریع"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          {editingDefault && <p className="muted small">نام «گروه اصلی» ثابت است؛ فقط مراحل جریان را اضافه/کم کنید یا جابه‌جا کنید.</p>}
          <label>
            مراحل جریان <span className="muted">(به‌ترتیب — کلیک روی نام برای افزودن)</span>
          </label>
          <div className="stageadder">
            {MIDDLE.filter((m) => !form.sections.includes(m.key)).map((m) => (
              <button key={m.key} type="button" className="btn small ghost" disabled={busy} onClick={() => addSection(m.key)}>
                + {m.label}
              </button>
            ))}
            {form.sections.length >= MIDDLE.length && <span className="muted small">همه بخش‌ها اضافه شده‌اند</span>}
          </div>
          <div className="stageorder">
            {form.sections.length === 0 && <div className="muted small">هنوز مرحله‌ای اضافه نشده — حداقل یک بخش لازم است. ابتدا و انتهای جریان خودکار «درخواست اولیه» و «تائید نهایی» است.</div>}
            {form.sections.map((s, i) => (
              <span key={s} className="orderchip">
                {faDigits(i + 1)}. {SECTION_SHORT[s]}
                <button type="button" title="بالا" disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                <button type="button" title="پایین" disabled={i === form.sections.length - 1} onClick={() => move(i, 1)}>↓</button>
                <button type="button" title="حذف" onClick={() => removeSection(s)}>✕</button>
              </span>
            ))}
          </div>
          {form.sections.length > 0 && (
            <div className="flowpreviewwrap">
              <div className="muted small">پیش‌نمایش جریان:</div>
              <GroupFlow sections={form.sections} />
            </div>
          )}
          <div className="formactions">
            <button className="btn primary" disabled={busy || form.sections.length === 0}>
              {editingId ? 'ثبت ویرایش' : 'تعریف گروه'}
            </button>
            {editingId && (
              <button
                type="button"
                className="btn ghost"
                disabled={busy}
                onClick={() => {
                  setEditingId(null)
                  setEditingDefault(false)
                  setForm(EMPTY)
                }}
              >
                انصراف از ویرایش
              </button>
            )}
          </div>
        </form>
      </div>

      {(groups || []).map((g) => (
        <div key={g.id} className={`card groupcard ${g.is_default ? 'defaultgroup' : ''}`}>
          <div className="grouphead">
            <h2>{g.name}</h2>
            {g.is_default && <span className="badge onbadge">پیش‌فرض سیستم</span>}
            <span className="muted small">{faDigits(g.sections.length)} مرحله میانی</span>
            <span className="groupactions">
              <button
                className="btn small"
                disabled={busy}
                onClick={() => {
                  setEditingId(g.id)
                  setEditingDefault(g.is_default)
                  setForm({ name: g.name, sections: [...g.sections] })
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
              >
                {g.is_default ? 'ویرایش مراحل' : 'ویرایش'}
              </button>
              {!g.is_default && (
                <button className="btn small danger" disabled={busy} onClick={() => remove(g)}>
                  حذف
                </button>
              )}
            </span>
          </div>
          <GroupFlow sections={g.sections} />
          <div className="muted small">
            جریان: درخواست اولیه ← {g.sections.map((s) => SECTION_SHORT[s] || s).join(' ← ') || '—'} ← تائید نهایی
          </div>
        </div>
      ))}
      {groups !== null && groups.length === 0 && <div className="muted small">هنوز گروهی تعریف نشده است.</div>}
      {groups === null && <div className="boot">در حال دریافت…</div>}
    </div>
  )
}
