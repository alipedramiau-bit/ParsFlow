import { useEffect, useState } from 'react'
import { api, fetchToDisk } from '../api'
import { fmtDate } from '../labels'
import { stageShort, useUnits } from '../units'

const EMPTY_MSG = { recipient_id: '', subject: '', body: '' }
const fmtSize = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024)).toLocaleString('fa-IR')} کیلوبایت` : `${(n / 1024 / 1024).toLocaleString('fa-IR', { maximumFractionDigits: 1 })} مگابایت`)

/** یک ردیف خلاصه پیام در صندوق دریافت/ارسال — پیام دریافتی دکمه «پاسخ» دارد */
function MessageRow({ m, outgoing, onOpen, onReply, units }) {
  const other = outgoing ? m.recipient : m.sender
  const body = m.body || ''
  const atts = m.attachments || []
  return (
    <div
      className={`msgrow ${!outgoing && !m.is_read ? 'unread' : ''}`}
      role="button"
      tabIndex={0}
      onClick={() => onOpen(m)}
      onKeyDown={(e) => e.key === 'Enter' && onOpen(m)}
    >
      <div className="msgmeta">
        {!outgoing && !m.is_read && <span className="unreaddot" title="خوانده‌نشده" />}
        <strong>{other ? other.full_name : 'کاربر حذف‌شده'}</strong>
        {other && other.role === 'manager' && <span className="sbadge all">منیجر</span>}
        {other && (other.sections || []).map((s) => (
          <span key={s} className="sbadge">
            {stageShort(units, s)}
          </span>
        ))}
        <span className="grow" />
        <span>{fmtDate(m.created_at)}</span>
        {!outgoing && (
          <button
            className="btn small ghost"
            title="پاسخ به فرستنده"
            onClick={(e) => {
              e.stopPropagation()
              onReply(m)
            }}
          >
            ↩ پاسخ
          </button>
        )}
      </div>
      <div className="strong">{m.subject || '(بدون موضوع)'}</div>
      <div className="muted msgsnippet">{body.length > 90 ? body.slice(0, 90) + '…' : body}</div>
      {atts.length > 0 && (
        <div className="muted small">
          📎 {atts.length.toLocaleString('fa-IR')} فایل ضمیمه
        </div>
      )}
    </div>
  )
}

/** نمای کامل یک پیام + ضمیمه‌ها + دکمه پاسخ */
function MessageDetail({ d, me, onBack, onReply }) {
  async function downloadAttachment(a) {
    await fetchToDisk(`/messages/attachments/${a.id}/download`, a.original_name)
  }
  return (
    <div className="card msgdetail">
      <div className="msgmeta">
        {d.sender && d.sender.id === me.id ? (
          <span>
            به: <strong>{d.recipient ? d.recipient.full_name : 'کاربر حذف‌شده'}</strong>
          </span>
        ) : (
          <span>
            از: <strong>{d.sender ? d.sender.full_name : 'کاربر حذف‌شده'}</strong>
          </span>
        )}
        <span className="grow" />
        <span className="muted">{fmtDate(d.created_at)}</span>
      </div>
      <h2 className="msgsubject">{d.subject || '(بدون موضوع)'}</h2>
      <p className="msgbody">{d.body}</p>
      {(d.attachments || []).length > 0 && (
        <div className="attachbox">
          <label>فایل‌های ضمیمه:</label>
          <div className="attachrow">
            {(d.attachments || []).map((a) => (
              <button key={a.id} className="btn small ghost" onClick={() => downloadAttachment(a)} title={fmtSize(a.size)}>
                📎 {a.original_name}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="formactions">
        {d.sender && d.recipient && d.recipient.id === me.id && (
          <button className="btn primary" onClick={() => onReply(d)}>
            پاسخ به فرستنده
          </button>
        )}
        <button className="btn ghost" onClick={onBack}>
          بازگشت به فهرست
        </button>
      </div>
    </div>
  )
}

/** فرم ارسال پیام جدید با ضمیمه */
function Compose({ me, contacts, units, form, setForm, files, setFiles, busy, onSubmit, onCancel }) {
  const others = (contacts || []).filter((c) => c.id !== me.id)
  return (
    <form className="card form" onSubmit={onSubmit}>
      <h2>پیام جدید</h2>
      <div className="userform">
        <div>
          <label>گیرنده <span className="req">*</span></label>
          <select value={form.recipient_id} onChange={(e) => setForm({ ...form, recipient_id: e.target.value })} required>
            <option value="">— انتخاب کاربر —</option>
            {others.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name} {c.role === 'manager' ? '(منیجر)' : (c.sections || []).length ? `(${(c.sections || []).map((s) => stageShort(units, s)).join('، ')})` : ''}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label>موضوع</label>
          <input
            value={form.subject}
            onChange={(e) => setForm({ ...form, subject: e.target.value })}
            maxLength={150}
            placeholder="مثال: هماهنگی جلسه بررسی پیشنهاد"
          />
        </div>
      </div>
      <label>متن پیام <span className="req">*</span></label>
      <textarea
        rows={5}
        value={form.body}
        onChange={(e) => setForm({ ...form, body: e.target.value })}
        required
        maxLength={5000}
        placeholder="متن پیام…"
      />
      <label>فایل‌های ضمیمه (تا ۲۰ مگابایت برای هر فایل)</label>
      <input type="file" multiple onChange={(e) => setFiles([...e.target.files])} />
      {files.length > 0 && (
        <p className="muted small">
          {files.length.toLocaleString('fa-IR')} فایل انتخاب شده: {files.map((f) => f.name).join('، ')}
        </p>
      )}
      <div className="formactions">
        <button className="btn primary" disabled={busy}>
          ارسال پیام
        </button>
        <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>
          انصراف
        </button>
      </div>
    </form>
  )
}

export default function MessagesPage({ user, onRead }) {
  const units = useUnits()
  const [tab, setTab] = useState('inbox')
  const [inbox, setInbox] = useState(null)
  const [sent, setSent] = useState(null)
  const [contacts, setContacts] = useState(null)
  const [selected, setSelected] = useState(null)
  const [form, setForm] = useState(EMPTY_MSG)
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  async function loadBoxes() {
    try {
      const [inb, snt, cts] = await Promise.all([api('/messages/inbox'), api('/messages/sent'), api('/messages/contacts')])
      setInbox(inb)
      setSent(snt)
      setContacts(cts)
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    loadBoxes()
  }, [])

  async function openMessage(m, wasUnread) {
    setError('')
    try {
      const d = await api(`/messages/${m.id}`)
      setSelected(d)
      if (wasUnread && onRead) onRead()
      setInbox((rows) => (rows || []).map((r) => (r.id === d.id ? { ...r, is_read: true } : r)))
    } catch (e) {
      setError(e.message)
    }
  }

  function switchTab(t) {
    setTab(t)
    setSelected(null)
    setMsg('')
    setError('')
  }

  function replyTo(d) {
    if (!d.sender) {
      setError('فرستنده این پیام حذف شده است و امکان پاسخ به او نیست.')
      return
    }
    setForm({
      recipient_id: String(d.sender.id),
      subject: (d.subject || '').startsWith('پاسخ:') ? d.subject : `پاسخ: ${d.subject || 'پیام'}`,
      body: '',
    })
    setFiles([])
    setSelected(null)
    setTab('compose')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function send(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const fd = new FormData()
      fd.append('recipient_id', form.recipient_id)
      fd.append('subject', form.subject)
      fd.append('body', form.body)
      files.forEach((f) => fd.append('files', f))
      await api('/messages', { method: 'POST', formData: fd })
      setMsg('پیام با موفقیت ارسال شد')
      setForm(EMPTY_MSG)
      setFiles([])
      setSelected(null)
      setTab('sent')
      await loadBoxes()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const unreadCount = (inbox || []).filter((m) => !m.is_read).length
  const rows = tab === 'inbox' ? inbox : sent

  return (
    <div>
      <div className="pagehead">
        <div>
          <button className="btn ghost back" onClick={() => switchTab('inbox')}>
            ← صندوق پیام
          </button>
          <h1>پیام‌ها</h1>
          <p className="muted">ارتباط مستقیم با همکاران — هر کاربر فقط پیام‌های خودش را می‌بیند و می‌تواند به فرستنده پاسخ دهد؛ پیام به هر کاربر سامانه با امکان فایل ضمیمه</p>
        </div>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      {selected ? (
        <MessageDetail d={selected} me={user} onBack={() => setSelected(null)} onReply={replyTo} />
      ) : (
        <>
          <div className="msgtabs">
            <button className={`msgtab ${tab === 'inbox' ? 'active' : ''}`} onClick={() => switchTab('inbox')}>
              دریافت‌شده{(inbox || []).length ? ` (${inbox.length.toLocaleString('fa-IR')})` : ''}
              {unreadCount > 0 && <span className="navbadge">{unreadCount.toLocaleString('fa-IR')}</span>}
            </button>
            <button className={`msgtab ${tab === 'sent' ? 'active' : ''}`} onClick={() => switchTab('sent')}>
              ارسال‌شده{(sent || []).length ? ` (${sent.length.toLocaleString('fa-IR')})` : ''}
            </button>
            <button className={`msgtab ${tab === 'compose' ? 'active' : ''}`} onClick={() => switchTab('compose')}>
              ✏️ پیام جدید
            </button>
          </div>

          {tab === 'compose' ? (
            <Compose
              me={user}
              contacts={contacts}
              units={units}
              form={form}
              setForm={setForm}
              files={files}
              setFiles={setFiles}
              busy={busy}
              onSubmit={send}
              onCancel={() => switchTab('inbox')}
            />
          ) : (
            <div className="msglist">
              {rows === null && <div className="boot">در حال دریافت پیام‌ها…</div>}
              {(rows || []).map((m) => (
                <MessageRow
                  key={m.id}
                  m={m}
                  outgoing={tab === 'sent'}
                  units={units}
                  onOpen={(x) => openMessage(x, tab === 'inbox' && !m.is_read)}
                  onReply={replyTo}
                />
              ))}
              {(rows || []).length === 0 && (
                <p className="muted card">{tab === 'inbox' ? 'پیامی دریافت نشده است.' : 'پیامی ارسال نکرده‌اید.'}</p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}
