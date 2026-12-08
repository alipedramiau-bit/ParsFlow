import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { SECTION_LABELS, faDigits, fmtDate } from '../labels'

// گزینه‌های توقف موقت آلارم — پس از پایان مدت، آلارم خودکار دوباره فعال می‌شود
const SNOOZE_OPTIONS = [
  { minutes: 30, label: '۳۰ دقیقه' },
  { minutes: 120, label: '۲ ساعت' },
  { minutes: 480, label: '۸ ساعت' },
]

/** یک کارت آلارم با دکمه‌های توقف موقت و حذف — فقط آلارم‌های مربوط به خود کاربر اینجا رندر می‌شوند */
function AlarmCard({ alarm, onChanged, onError, onOpenRequest, busyId, setBusyId }) {
  async function snooze(minutes) {
    setBusyId(alarm.id)
    onError('')
    try {
      await api(`/alarms/${alarm.id}/snooze`, { method: 'POST', body: { minutes } })
      await onChanged(`آلارم ${faDigits(minutes)} دقیقه موقتاً متوقف شد — پس از آن دوباره فعال می‌شود`)
    } catch (e) {
      onError(e.message)
    } finally {
      setBusyId(null)
    }
  }
  async function remove() {
    setBusyId(alarm.id)
    onError('')
    try {
      await api(`/alarms/${alarm.id}`, { method: 'DELETE' })
      await onChanged('آلارم حذف شد')
    } catch (e) {
      onError(e.message)
    } finally {
      setBusyId(null)
    }
  }
  return (
    <div className="alarmcard">
      <div className="alarmcardhead">
        <strong>{alarm.title}</strong>
        <span className="muted small">{fmtDate(alarm.created_at)}</span>
      </div>
      <p className="alarmmsg">{alarm.message}</p>
      <div className="alarmactions">
        {alarm.request_id && onOpenRequest && (
          <button className="btn small" onClick={() => onOpenRequest(alarm.request_id)}>
            مشاهده درخواست
          </button>
        )}
        <span className="snoozegroup">
          <span className="muted small">توقف موقت:</span>
          {SNOOZE_OPTIONS.map((o) => (
            <button key={o.minutes} className="btn small ghost" disabled={busyId === alarm.id} onClick={() => snooze(o.minutes)}>
              {o.label}
            </button>
          ))}
        </span>
        <button className="btn small danger" disabled={busyId === alarm.id} onClick={remove}>
          حذف
        </button>
      </div>
    </div>
  )
}

/** زنگ آلارم نوار بالا + پنل باکس آلارم — باج تعداد آلارم‌های فعال */
export function AlarmBell({ user, alarms, reload, onChanged, onOpenRequest }) {
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)
  const boxRef = useRef(null)
  useEffect(() => {
    function outside(e) {
      if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false)
    }
    if (open) document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [open])
  return (
    <div className="alarmbell" ref={boxRef}>
      <button className={`navbtn ${open ? 'active' : ''}`} onClick={() => setOpen((o) => !o)} title="باکس آلارم">
        🔔 آلارم‌ها
        {alarms.length > 0 && <span className="navbadge alarmbadge">{faDigits(alarms.length)}</span>}
      </button>
      {open && (
        <div className="alarmpanel">
          <div className="alarmpanelhead">
            <strong>باکس آلارم</strong>
            <span className="muted small">{alarms.length > 0 ? `${faDigits(alarms.length)} آلارم فعال` : 'آلارم فعالی ندارید'}</span>
          </div>
          {error && <div className="formerror">{error}</div>}
          {alarms.length === 0 ? (
            <p className="muted small alarmpad">آلارم‌ها بر اساس قواعد تعریف‌شده ادمین سامانه در این باکس داده می‌شوند — مثل توقف طولانی کار یک مرحله.</p>
          ) : (
            alarms.map((a) => (
              <AlarmCard key={a.id} alarm={a} onChanged={onChanged} onError={setError} onOpenRequest={onOpenRequest} busyId={busyId} setBusyId={setBusyId} />
            ))
          )}
        </div>
      )}
    </div>
  )
}

/** مودال آلارم فعال در لحظه ورود — «اول آلارم روی صفحه نمایش داده شود»: روی همه محتوا قرار می‌گیرد */
export function AlarmEntryModal({ alarms, onChanged, onClose, onOpenRequest }) {
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)
  return (
    <div className="alarmoverlay" role="dialog" aria-modal="true">
      <div className="alarmmodal">
        <div className="alarmmodalhead">
          <strong>🔔 {faDigits(alarms.length)} آلارم فعال برای شما</strong>
          <button className="btn small ghost" onClick={onClose}>
            بستن
          </button>
        </div>
        <p className="muted small">این آلارم‌ها پیش از ادامه کار نمایش داده شدند — می‌توانید هر آلارم را موقتاً متوقف یا حذف کنید.</p>
        {error && <div className="formerror">{error}</div>}
        {alarms.map((a) => (
          <AlarmCard key={a.id} alarm={a} onChanged={onChanged} onError={setError} onOpenRequest={onOpenRequest} busyId={busyId} setBusyId={setBusyId} />
        ))}
      </div>
    </div>
  )
}
