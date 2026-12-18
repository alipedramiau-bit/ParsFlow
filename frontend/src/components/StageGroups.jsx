import { useEffect, useState } from 'react'
import { api } from '../api'
import { faDigits } from '../labels'
import { invalidateUnits, isUnitKey, stageShort, useUnits, unitIdOf } from '../units'

// بخش‌های ثابت قابل انتخاب در گروه — واحدهای سفارشی کنارشان از دراپ‌داون اضافه می‌شوند
const MIDDLE = [
  { key: 'sales', label: 'فروش' },
  { key: 'warehouse', label: 'انبار' },
  { key: 'technical', label: 'فنی' },
  { key: 'finance', label: 'مالی' },
]

const EMPTY = { name: '', sections: [], parents: {} }

// کلید استپر تائید نهایی در نوار مراحل با کلید وضعیت final_approval آمده
const STEP_EDGE = { initial: 'درخواست اولیه', final_approval: 'تائید نهایی' }

/** پیش‌نمایش درخت جریان یک گروه — ریشه‌ها بعد از «درخواست اولیه» و هر فرزند تودرتوی زیر والد؛
    گره‌های چندفرزندی با نشان انشا مشخص می‌شوند و تائید نهایی پایان مشترک همه برگ‌هاست */
function TreeFlow({ nodes, units }) {
  const kids = {}
  ;(nodes || []).forEach((n) => {
    const p = n.parent || 'initial'
    ;(kids[p] = kids[p] || []).push(n.key)
  })
  const rows = []
  const walk = (key, depth) =>
    (kids[key] || []).forEach((k) => {
      rows.push({ key: k, depth })
      walk(k, depth + 1)
    })
  walk('initial', 0)
  const parentOf = Object.fromEntries((nodes || []).map((n) => [n.key, n.parent]))
  return (
    <div className="treepreview">
      {rows.map((r) => (
        <div key={r.key} className="treenode" style={{ marginInlineStart: `${r.depth * 1.8}rem` }}>
          <span className="treenum">{faDigits(rows.indexOf(r) + 1)}</span>
          <span className="treelabel">{STEP_EDGE[r.key] || stageShort(units, r.key)}</span>
          <span className="treelevel" title="سطح این مرحله در درخت جریان — ریشه سطح ۱ و هر زیرمجموعه یک سطح پایین‌تر است">
            سطح {faDigits(r.depth + 1)}
          </span>
          <span className="muted small">
            {r.depth === 0 ? 'پس از «درخواست اولیه»' : `↳ زیرمجموعهٔ «${STEP_EDGE[parentOf[r.key]] || stageShort(units, parentOf[r.key])}»`}
          </span>
          {(kids[r.key] || []).length > 1 && (
            <span className="treefork">⎇ انشا به {(kids[r.key] || []).length.toLocaleString('fa-IR')} شاخه — ارسال مجزا به هر فرزند</span>
          )}
        </div>
      ))}
      <div className="treenode finalrow">
        <span className="treenum">✓</span>
        <span className="treelabel">تائید نهایی</span>
        <span className="muted small">پایان مشترک همه شاخه‌ها</span>
      </div>
    </div>
  )
}

/** راهبری گروه‌های مراحل و واحدهای سفارشی — فقط ادمین سامانه (منیجر):
    واحدهای سازمانی دلخواه (کارگاه، خرید و…) را تعریف، ویرایش و حذف می‌کند و کنار بخش‌های
    ثابت در جریان هر گروه می‌گنجاند؛ ترتیب مراحل هر گروه را جابه‌جا می‌کند؛
    «گروه اصلی» پیش‌فرض سیستم است — حذف آن ممکن نیست ولی مراحلش قابل ویرایش است */
export default function StageGroups({ onBack }) {
  const [groups, setGroups] = useState(null)
  const units = useUnits()
  const [form, setForm] = useState(EMPTY)
  const [editingId, setEditingId] = useState(null)
  const [editingDefault, setEditingDefault] = useState(false)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  // مدیریت واحدهای سفارشی: فرم ساخت و ویرایش نام واحد
  const [unitForm, setUnitForm] = useState({ id: null, name: '' })
  const [unitBusy, setUnitBusy] = useState(false)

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
    setForm({ ...form, sections: [...form.sections, key], parents: { ...form.parents, [key]: null } })
  }
  function move(idx, dir) {
    const arr = [...form.sections]
    const j = idx + dir
    if (j < 0 || j >= arr.length) return
    ;[arr[idx], arr[j]] = [arr[j], arr[idx]]
    // اگر با جابه‌جایی، والدی بعد از فرزندش قرار گرفت پیوند والد قطع می‌شود تا ساختار معتبر بماند
    const parents = { ...form.parents }
    arr.forEach((k, i) => {
      if (parents[k] && arr.indexOf(parents[k]) > i) parents[k] = null
    })
    setForm({ ...form, sections: arr, parents })
  }
  function removeSection(key) {
    const parents = { ...form.parents }
    delete parents[key]
    // فرزندان مرحله حذف‌شده به شروع جریان برمی‌گردند تا والد ناموجود نمانند
    form.sections.forEach((k) => {
      if (k !== key && parents[k] === key) parents[k] = null
    })
    setForm({ ...form, sections: form.sections.filter((s) => s !== key), parents })
  }

  // ---------- واحدهای سفارشی ----------
  async function saveUnit(e) {
    e.preventDefault()
    if (unitForm.name.trim().length < 2) {
      setError('نام واحد باید حداقل ۲ نویسه باشد')
      return
    }
    setUnitBusy(true)
    setError('')
    setMsg('')
    try {
      if (unitForm.id) {
        await api(`/stage-units/${unitForm.id}`, { method: 'PATCH', body: { name: unitForm.name.trim() } })
        setMsg(`نام واحد به «${unitForm.name.trim()}» ویرایش شد — همه نمایش‌ها و سابقه درخواست‌ها با نام جدید دیده می‌شود`)
      } else {
        await api('/stage-units', { method: 'POST', body: { name: unitForm.name.trim() } })
        setMsg(`واحد «${unitForm.name.trim()}» ساخته شد — می‌توانید آن را در جریان گروه‌ها اضافه کنید`)
      }
      setUnitForm({ id: null, name: '' })
      await invalidateUnits()
      await load()
    } catch (e2) {
      setError(e2.message)
    } finally {
      setUnitBusy(false)
    }
  }

  async function removeUnit(u) {
    if (!window.confirm(`واحد «${u.name}» حذف شود؟ واحدی که در مراحل گروهی استفاده شده حذف نمی‌شود — ابتدا از مراحل گروه‌ها کمش کنید.`)) return
    setUnitBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/stage-units/${u.id}`, { method: 'DELETE' })
      setMsg(`واحد «${u.name}» حذف شد`)
      if (unitForm.id === u.id) setUnitForm({ id: null, name: '' })
      setForm((f) => ({ ...f, sections: f.sections.filter((s) => s !== u.key) }))
      await invalidateUnits()
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setUnitBusy(false)
    }
  }

  function startUnitEdit(u) {
    setUnitForm({ id: u.id, name: u.name })
    document.getElementById('unitname')?.focus()
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const body = {
        name: editingDefault ? 'گروه اصلی' : form.name,
        tree: form.sections.map((k) => ({ key: k, parent: form.parents[k] || null })),
      }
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

  // کپی گروه با نام جدید — ساختار درختی و ترتیب مراحل عیناً تکرار می‌شود؛
  // گروه کپی مستقل است (حتی اگر نسخه اصلی در حال استفاده باشد هم کپی مجاز است)
  async function copyGroup(grp) {
    const suggested = `${grp.name} (کپی)`
    const entered = window.prompt(`نام گروه جدید برای کپی «${grp.name}»:`, suggested)
    if (entered === null) return
    const name = entered.trim()
    if (name.length < 2) {
      setError('نام گروه باید حداقل ۲ نویسه باشد')
      return
    }
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/stage-groups/${grp.id}/copy`, { method: 'POST', body: { name } })
      setMsg(`گروه «${grp.name}» با نام «${name}» کپی شد — ساختار و ترتیب مراحل مثل نسخه اصلی است و می‌توانید مستقل ویرایشش کنید`)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const availableUnits = units.filter((u) => !form.sections.includes(u.key))

  return (
    <div className="narrow wide">
      <div className="pagehead">
        <div>
          <h1>گروه‌های مراحل و واحدهای سفارشی</h1>
          <p className="muted">
            هر گروه، ساختار چرخه کار را تعیین می‌کند — از نسخه ۱٫۱۷ ساختار می‌تواند <strong>درختی</strong> باشد: برای هر مرحله والدش را انتخاب کنید و اگر گره‌ای چند فرزند داشته باشد، درخواست می‌تواند به‌طور همزمان و مجزا به هر فرزند ارسال شود (شاخه‌های موازی که هر کدام مستقل تایید/رد می‌شوند) و تائید نهایی پایان مشترک همه شاخه‌هاست. علاوه بر بخش‌های ثابت (فروش، انبار، فنی، مالی) می‌توانید واحدهای سفارشی بسازید (مثل واحد خرید یا کارگاه) و در درخت هر گروه بگذارید. «گروه اصلی» پیش‌فرض سیستم است — حذف آن ممکن نیست ولی مراحلش قابل ویرایش است.
          </p>
        </div>
        <button className="btn ghost back" onClick={onBack}>
          ← داشبورد
        </button>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      {/* مدیریت واحدهای سفارشی */}
      <div className="card">
        <h2>واحدهای سفارشی مراحل</h2>
        <p className="muted small">
          واحد، یک مرحله سازمانی دلخواه است که مثل فروش و انبار در جریان درخواست می‌نشیند؛ کاربرانِ همان واحد (که منیجر در «مدیریت کاربران» تعیین می‌کند) درخواست‌ها را می‌بینند، گزارش ثبت می‌کنند و به مرحله بعد می‌فرستند.
        </p>
        <form className="form" onSubmit={saveUnit}>
          <label>{unitForm.id ? 'ویرایش نام واحد' : 'ساخت واحد جدید'}</label>
          <div className="unitformrow">
            <input
              id="unitname"
              required
              minLength={2}
              maxLength={60}
              placeholder="مثلاً: واحد خرید، کارگاه نصب، کنترل کیفیت"
              value={unitForm.name}
              onChange={(e) => setUnitForm({ ...unitForm, name: e.target.value })}
            />
            <button className="btn primary" disabled={unitBusy}>
              {unitForm.id ? 'ثبت ویرایش نام' : '+ ساخت واحد'}
            </button>
            {unitForm.id && (
              <button type="button" className="btn ghost" disabled={unitBusy} onClick={() => setUnitForm({ id: null, name: '' })}>
                انصراف
              </button>
            )}
          </div>
        </form>
        {units.length > 0 ? (
          <div className="unitlist">
            {units.map((u) => (
              <span key={u.id} className="unitrow">
                <span className="unitname">{u.name}</span>
                <span className="muted small ltr">{u.key}</span>
                <button type="button" className="btn small" disabled={unitBusy} onClick={() => startUnitEdit(u)} title="ویرایش نام">
                  ✏️ ویرایش
                </button>
                <button type="button" className="btn small danger" disabled={unitBusy} onClick={() => removeUnit(u)} title="حذف واحد">
                  ✕ حذف
                </button>
              </span>
            ))}
          </div>
        ) : (
          <p className="muted small">هنوز واحد سفارشی‌ای ساخته نشده — بخش‌های ثابت سیستم همیشه در دسترس‌اند و ساخت واحد اختیاری است.</p>
        )}
      </div>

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
            مراحل جریان <span className="muted">(به‌ترتیب — کلیک روی نام برای افزودن؛ برای هر مرحله والدش را انتخاب کنید تا درخت ساخته شود)</span>
          </label>
          <div className="stageadder">
            {MIDDLE.filter((m) => !form.sections.includes(m.key)).map((m) => (
              <button key={m.key} type="button" className="btn small ghost" disabled={busy} onClick={() => addSection(m.key)}>
                + {m.label}
              </button>
            ))}
            {availableUnits.length > 0 && (
              <select
                className="unitadder"
                value=""
                disabled={busy}
                onChange={(e) => {
                  if (e.target.value) addSection(e.target.value)
                }}
              >
                <option value="">+ واحد سفارشی…</option>
                {availableUnits.map((u) => (
                  <option key={u.id} value={u.key}>
                    {u.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="stageorder">
            {form.sections.length === 0 && <div className="muted small">هنوز مرحله‌ای اضافه نشده — حداقل یک بخش لازم است. ابتدای جریان خودکار «درخواست اولیه» و پایان مشترک همه شاخه‌ها «تائید نهایی» است.</div>}
            {form.sections.map((s, i) => (
              <span key={s} className={`orderchip ${isUnitKey(s) ? 'unitchip' : ''}`}>
                {faDigits(i + 1)}. {stageShort(units, s)}
                {isUnitKey(s) && (
                  <button
                    type="button"
                    title="ویرایش نام این واحد"
                    onClick={() => {
                      const u = units.find((x) => x.id === unitIdOf(s))
                      if (u) startUnitEdit(u)
                    }}
                  >
                    ✏️
                  </button>
                )}
                <select
                  className="parentsel"
                  title="والد این مرحله در درخت جریان"
                  value={form.parents[s] || ''}
                  disabled={busy}
                  onChange={(e) => setForm({ ...form, parents: { ...form.parents, [s]: e.target.value || null } })}
                >
                  <option value="">شروع جریان</option>
                  {form.sections
                    .slice(0, i)
                    .filter((p) => p !== s)
                    .map((p) => (
                      <option key={p} value={p}>
                        زیرمجموعهٔ {stageShort(units, p)}
                      </option>
                    ))}
                </select>
                <button type="button" title="بالا" disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                <button type="button" title="پایین" disabled={i === form.sections.length - 1} onClick={() => move(i, 1)}>↓</button>
                <button type="button" title="حذف" onClick={() => removeSection(s)}>✕</button>
              </span>
            ))}
          </div>
          {form.sections.length > 0 && (
            <div className="flowpreviewwrap">
              <div className="muted small">پیش‌نمایش درخت جریان:</div>
              <TreeFlow nodes={form.sections.map((k) => ({ key: k, parent: form.parents[k] || null }))} units={units} />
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
              <button className="btn small ghost" disabled={busy} onClick={() => copyGroup(g)} title="کپی ساختار و ترتیب مراحل این گروه با نام جدید">
                کپی با نام جدید
              </button>
              <button
                className="btn small"
                disabled={busy}
                onClick={() => {
                  setEditingId(g.id)
                  setEditingDefault(g.is_default)
                  setForm({
                    name: g.name,
                    sections: [...g.sections],
                    parents: Object.fromEntries((g.tree || g.sections.map((k) => ({ key: k, parent: null }))).map((n) => [n.key, n.parent])),
                  })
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
          <TreeFlow nodes={g.tree || g.sections.map((k) => ({ key: k, parent: null }))} units={units} />
        </div>
      ))}
      {groups !== null && groups.length === 0 && <div className="muted small">هنوز گروهی تعریف نشده است.</div>}
      {groups === null && <div className="boot">در حال دریافت…</div>}
    </div>
  )
}
