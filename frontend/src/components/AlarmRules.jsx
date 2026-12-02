import { useEffect, useState } from 'react'
import { api } from '../api'
import { faDigits } from '../labels'

const EMPTY_RULE = { title: '', days: '', hours: 1, scope: 'related', message_template: '', is_active: true }

function thresholdText(minutes) {
  const days = Math.floor(minutes / 1440)
  const hours = Math.floor((minutes % 1440) / 60)
  const parts = []
  if (days) parts.push(`${faDigits(days)} روز`)
  if (hours) parts.push(`${faDigits(hours)} ساعت`)
  return parts.join(' و ') || `${faDigits(minutes)} دقیقه`
}

/** بخش تعریف آلارم — فقط ادمین سامانه (منیجر): گروه آلارم با آستانه توقف، گیرنده‌ها و متن */
export default function AlarmRules() {
  const [rules, setRules] = useState(null)
  const [form, setForm] = useState(EMPTY_RULE)
  const [editingId, setEditingId] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      setRules(await api('/alarms/rules'))
    } catch (e) {
      setError(e.message)
    }
  }
  useEffect(() => {
    load()
  }, [])

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const body = { ...form, days: Number(form.days) || 0, hours: Number(form.hours) || 0 }
      if (editingId) {
        await api(`/alarms/rules/${editingId}`, { method: 'PATCH', body })
        setMsg(`قاعده «${body.title}» ویرایش شد`)
      } else {
        await api('/alarms/rules', { method: 'POST', body })
        setMsg(`گروه آلارم «${body.title}» تعریف شد — از این پس توقف کار بیش از ${thresholdText(body.days * 1440 + body.hours * 60)} آلارم می‌دهد`)
      }
      setForm(EMPTY_RULE)
      setEditingId(null)
      await load()
    } catch (e2) {
      setError(e2.message)
    } finally {
      setBusy(false)
    }
  }

  async function toggleActive(rule) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const days = Math.floor(rule.threshold_minutes / 1440)
      const hours = Math.round((rule.threshold_minutes % 1440) / 60)
      await api(`/alarms/rules/${rule.id}`, {
        method: 'PATCH',
        body: { title: rule.title, days, hours, scope: rule.scope, message_template: rule.message_template, is_active: !rule.is_active },
      })
      setMsg(rule.is_active ? `قاعده «${rule.title}» غیرفعال شد — دیگر آلارم نمی‌دهد` : `قاعده «${rule.title}» فعال شد`)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(rule) {
    if (!window.confirm(`قاعده آلارم «${rule.title}» حذف شود؟ آلارم‌های قبلاً تحویل‌شده در باکس کاربران باقی می‌مانند.`)) return
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/alarms/rules/${rule.id}`, { method: 'DELETE' })
      setMsg(`قاعده «${rule.title}» حذف شد`)
      if (editingId === rule.id) {
        setEditingId(null)
        setForm(EMPTY_RULE)
      }
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card">
      <h2>{editingId ? 'ویرایش قاعده آلارم' : 'تعریف آلارم'}</h2>
      <p className="muted small">
        ادمین سامانه گروه‌های آلارم را اینجا تعریف می‌کند: اگر توقف کار یک مرحله (توقف موقت تایمر مهلت زمانی) بیش از آستانه تعیین‌شده طول بکشد، آلارم با متن مناسب در باکس آلارم گیرنده‌ها نمایش داده می‌شود — در لحظه ورود کاربر به سامانه، مودال آلارم اول روی صفحه می‌آید و کاربر می‌تواند آلارم‌های خودش را موقتاً متوقف یا حذف کند. در هر قاعده مشخص می‌شود آلارم به همه کاربران برود یا فقط کاربران مرتبط با آلارم (کاربران همان بخش متوقف‌شده + منیجرها).
      </p>
      {error && <div className="formerror">{error}</div>}
      {msg && <div className="formmsg">{msg}</div>}
      <form className="alarmruleform" onSubmit={submit}>
        <div className="alarmrulegrid">
          <label>
            عنوان گروه آلارم
            <input
              required
              minLength={2}
              maxLength={150}
              placeholder="مثلاً: توقف طولانی کار"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </label>
          <label>
            اگر توقف کار بیش از این مدت طول کشید (روز)
            <input type="number" min="0" max="365" value={form.days} onChange={(e) => setForm({ ...form, days: e.target.value })} />
          </label>
          <label>
            (ساعت)
            <input type="number" min="0" max="23" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} />
          </label>
          <label>
            گیرنده آلارم
            <select value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
              <option value="related">کاربران مرتبط با آلارم (بخش متوقف‌شده + منیجرها)</option>
              <option value="all">همه کاربران</option>
            </select>
          </label>
        </div>
        <label>
          متن آلارم (اختیاری — خالی یعنی متن خودکار مرتبط با توقف)
          <textarea
            rows={2}
            maxLength={2000}
            placeholder="مثلاً: توقف کار {stage_fa} درخواست {request_code} به {pause_duration} رسید؛ لطفاً بررسی کنید."
            value={form.message_template}
            onChange={(e) => setForm({ ...form, message_template: e.target.value })}
          />
        </label>
        <div className="muted small alarmpad">
          متغیرهای متن: <span className="ltr">{'{stage_fa} {request_title} {request_code} {pause_duration} {threshold}'}</span>
        </div>
        <label className="alarmcheck">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          قاعده فعال است
        </label>
        <div className="formactions">
          <button className="btn primary" disabled={busy || (Number(form.days) || 0) * 1440 + (Number(form.hours) || 0) * 60 <= 0}>
            {editingId ? 'ثبت ویرایش' : 'تعریف گروه آلارم'}
          </button>
          {editingId && (
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => {
                setEditingId(null)
                setForm(EMPTY_RULE)
              }}
            >
              انصراف از ویرایش
            </button>
          )}
        </div>
      </form>

      <div className="tablewrap">
        <table className="grid">
          <thead>
            <tr>
              <th>#</th>
              <th>عنوان</th>
              <th>آستانه توقف</th>
              <th>گیرنده</th>
              <th>متن</th>
              <th>وضعیت</th>
              <th>اقدام</th>
            </tr>
          </thead>
          <tbody>
            {(rules || []).map((r, i) => (
              <tr key={r.id} className={r.is_active ? '' : 'inactiverow'}>
                <td>{faDigits(i + 1)}</td>
                <td className="strong">{r.title}</td>
                <td>توقف بیش از {thresholdText(r.threshold_minutes)}</td>
                <td>{r.scope === 'all' ? 'همه کاربران' : 'کاربران مرتبط'}</td>
                <td className="small">{r.message_template ? 'قالب دلخواه' : 'متن خودکار'}</td>
                <td>
                  <span className={`badge ${r.is_active ? 'onbadge' : 'offbadge'}`}>{r.is_active ? 'فعال' : 'غیرفعال'}</span>
                </td>
                <td className="nowrap">
                  <button
                    className="btn small"
                    onClick={() => {
                      setEditingId(r.id)
                      setForm({
                        title: r.title,
                        days: Math.floor(r.threshold_minutes / 1440),
                        hours: Math.round((r.threshold_minutes % 1440) / 60),
                        scope: r.scope,
                        message_template: r.message_template,
                        is_active: r.is_active,
                      })
                      window.scrollTo({ top: 0, behavior: 'smooth' })
                    }}
                  >
                    ویرایش
                  </button>{' '}
                  <button className="btn small" disabled={busy} onClick={() => toggleActive(r)}>
                    {r.is_active ? 'غیرفعال' : 'فعال'}
                  </button>{' '}
                  <button className="btn small danger" disabled={busy} onClick={() => remove(r)}>
                    حذف
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rules !== null && rules.length === 0 && <div className="muted small">هنوز گروه آلارمی تعریف نشده است — اولین گروه را با آستانه مثلاً ۱ ساعت بسازید.</div>}
        {rules === null && <div className="boot">در حال دریافت…</div>}
      </div>
    </div>
  )
}
