import { useEffect, useState } from 'react'
import { api, downloadFile } from '../api'
import {
  ACTION_LABELS,
  PRIORITY_COLORS,
  PRIORITY_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
  STAGES,
  ROLE_LABELS,
  fmtDate,
  fmtMoney,
  fmtSize,
} from '../labels'

export default function RequestDetail({ user, id, onBack }) {
  const [req, setReq] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  // فیلدهای اقدام‌ها
  const [note, setNote] = useState('')
  const [equipmentNote, setEquipmentNote] = useState('')
  const [estCost, setEstCost] = useState('')
  const [pct, setPct] = useState('')
  const [finalPct, setFinalPct] = useState('')
  const [upFiles, setUpFiles] = useState([])

  async function load() {
    try {
      setReq(await api(`/requests/${id}`))
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (error && !req) return <div className="alert error">{error}</div>
  if (!req) return <div className="boot">در حال دریافت جزئیات…</div>

  const admin = user.role === 'admin'
  const isOwner = req.creator && req.creator.id === user.id
  const ownerOrAdmin = isOwner || admin
  const canUpload = ownerOrAdmin && !['completed', 'rejected'].includes(req.status)
  const active = req.status !== 'completed' && req.status !== 'rejected'
  const lastReject = [...req.logs].reverse().find((l) => l.action === 'reject')

  async function run(url, body, successMsg) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(url, { method: 'POST', body })
      setNote('')
      setMsg(successMsg)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function uploadFiles() {
    if (upFiles.length === 0) {
      setError('ابتدا فایل را انتخاب کنید')
      return
    }
    setBusy(true)
    setError('')
    setMsg('')
    try {
      const fd = new FormData()
      upFiles.forEach((f) => fd.append('files', f))
      await api(`/requests/${id}/attachments`, { method: 'POST', formData: fd })
      setUpFiles([])
      setMsg('ضمیمه‌ها اضافه شد')
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  function rejectWithNote(url) {
    if (!note.trim()) {
      setError('برای رد کردن، ثبت دلیل الزامی است')
      return
    }
    run(url, { note }, 'درخواست رد شد')
  }

  const stageIdx = STAGES.indexOf(req.status)
  const pctNum = Math.round(req.progress_pct)

  return (
    <div className="detail">
      <div className="pagehead">
        <div>
          <button className="btn ghost back" onClick={onBack}>
            ← داشبورد
          </button>
          <h1>{req.title}</h1>
          <p className="muted">
            درخواست #{req.id.toLocaleString('fa-IR')} — سازمان: {req.org_name}
          </p>
        </div>
        <span className="badge big" style={{ background: STATUS_COLORS[req.status] }}>
          {STATUS_LABELS[req.status]}
        </span>
      </div>

      {error && <div className="alert error">{error}</div>}
      {msg && <div className="alert success">{msg}</div>}

      {req.status === 'rejected' && (
        <div className="alert error">
          <strong>این درخواست رد شده است.</strong>
          {lastReject && (
            <span>
              {' '}
              توسط {lastReject.actor ? lastReject.actor.full_name : '—'} — دلیل: {lastReject.note || '—'}
            </span>
          )}
        </div>
      )}

      {/* نوار مراحل چرخه کار */}
      {stageIdx >= 0 ? (
        <div className="stepper card">
          {STAGES.map((s, i) => (
            <div key={s} className={`step ${i < stageIdx ? 'done' : ''} ${i === stageIdx ? 'current' : ''}`}>
              <div className="dot">{i < stageIdx ? '✓' : (i + 1).toLocaleString('fa-IR')}</div>
              <div className="steplabel">{shortLabel(s)}</div>
              <div className="connector" />
            </div>
          ))}
        </div>
      ) : (
        <div className="muted center">چرخه کار به پایان رسیده است.</div>
      )}

      {/* خلاصه اطلاعات */}
      <div className="card">
        <h2>اطلاعات درخواست</h2>
        <div className="infogrid">
          <div>
            <span className="ilabel">ثبت‌کننده</span>
            <span>{req.creator ? req.creator.full_name : '—'} ({ROLE_LABELS[req.creator?.role] || '—'})</span>
          </div>
          <div>
            <span className="ilabel">اولویت</span>
            <span className="badge" style={{ background: PRIORITY_COLORS[req.priority] }}>
              {PRIORITY_LABELS[req.priority]}
            </span>
          </div>
          <div>
            <span className="ilabel">تاریخ ثبت</span>
            <span>{fmtDate(req.created_at)}</span>
          </div>
          <div>
            <span className="ilabel">آخرین تغییر</span>
            <span>{fmtDate(req.updated_at)}</span>
          </div>
          <div>
            <span className="ilabel">برآورد هزینه (واحد مالی)</span>
            <span className="strong">{fmtMoney(req.estimated_cost)}</span>
          </div>
          <div>
            <span className="ilabel">درصد پیشرفت</span>
            <span className="strong">{pctNum.toLocaleString('fa-IR')}٪</span>
          </div>
        </div>
        {req.description && <p className="desc">{req.description}</p>}
        <div className="progressbar">
          <div className="fill" style={{ width: req.progress_pct + '%' }} />
        </div>
      </div>

      {/* یادداشت‌های واحدها */}
      <div className="notes">
        {req.equipment_note && (
          <div className="card note">
            <h3>📦 گزارش انبار</h3>
            <p>{req.equipment_note}</p>
          </div>
        )}
        {req.technical_note && (
          <div className="card note">
            <h3>🔧 نظر واحد فنی</h3>
            <p>{req.technical_note}</p>
          </div>
        )}
        {req.finance_note && (
          <div className="card note">
            <h3>💰 توضیح واحد مالی</h3>
            <p>{req.finance_note}</p>
          </div>
        )}
        {req.office_note && (
          <div className="card note">
            <h3>🏢 نظر دفتر شرکت</h3>
            <p>{req.office_note}</p>
          </div>
        )}
      </div>

      {/* ضمیمه‌ها */}
      <div className="card">
        <h2>ضمیمه‌ها ({req.attachments.length.toLocaleString('fa-IR')})</h2>
        {req.attachments.length === 0 && <p className="muted">ضمیمه‌ای وجود ندارد.</p>}
        <ul className="attlist">
          {req.attachments.map((a) => (
            <li key={a.id}>
              <span className="attname">📎 {a.original_name}</span>
              <span className="muted">{fmtSize(a.size)}</span>
              <span className="muted">{fmtDate(a.created_at)}</span>
              <button className="btn small" onClick={() => downloadFile(a.id, a.original_name)}>
                دانلود
              </button>
            </li>
          ))}
        </ul>
        {canUpload && (
          <div className="uploadrow">
            <input type="file" multiple onChange={(e) => setUpFiles(Array.from(e.target.files || []))} className="fileinput" />
            <button className="btn" onClick={uploadFiles} disabled={busy}>
              افزودن ضمیمه
            </button>
          </div>
        )}
      </div>

      {/* پنل اقدام — فقط برای نقش مربوطه در مرحله مربوطه */}
      {active && (
        <div className="card actioncard">
          <h2>اقدام‌های شما</h2>

          {/* ۱. ارسال درخواست اولیه */}
          {ownerOrAdmin && req.status === 'draft' && (
            <div className="actionbox">
              <p className="actionhint">این درخواست در حالت اولیه است. پس از تکمیل اطلاعات (و افزودن ضمیمه‌ها) آن را برای تایید ارسال کنید.</p>
              <textarea rows={2} placeholder="یادداشت (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/submit`, { note }, 'درخواست برای تایید ارسال شد')}>
                ارسال برای تایید درخواست‌کننده
              </button>
            </div>
          )}

          {/* ۲. تایید/رد شروع چرخه */}
          {ownerOrAdmin && req.status === 'pending_approval' && (
            <div className="actionbox">
              <p className="actionhint">با تایید شما، چرخه کار واقعی آغاز می‌شود و درخواست به انبار ارجاع می‌یابد.</p>
              <textarea rows={2} placeholder="یادداشت (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/approve`, { note }, 'تایید شد؛ درخواست به انبار ارجاع یافت')}>
                  ✓ تایید و شروع چرخه کار
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/reject`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* ۳. انبار */}
          {(admin || user.role === 'warehouse') && req.status === 'warehouse' && (
            <div className="actionbox">
              <p className="actionhint">میزان تامین تجهیزات را ثبت و درخواست را به واحد فنی ارجاع دهید.</p>
              <textarea rows={3} placeholder="فهرست تجهیزات تامین‌شده / توضیحات…" value={equipmentNote} onChange={(e) => setEquipmentNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/warehouse`, { approve: true, equipment_note: equipmentNote }, 'تامین ثبت شد؛ ارجاع به واحد فنی')}
                >
                  ✓ تامین شد → واحد فنی
                </button>
                <button className="btn danger" disabled={busy} onClick={() => run(`/requests/${id}/warehouse`, { approve: false, equipment_note: equipmentNote }, 'درخواست رد شد')}>
                  ✗ امکان تامین نیست
                </button>
              </div>
            </div>
          )}

          {/* ۴. واحد فنی */}
          {(admin || user.role === 'technical') && req.status === 'technical' && (
            <div className="actionbox">
              <p className="actionhint">نظر فنی درباره انجام‌پذیری و نحوه نظارت بر کار را ثبت کنید.</p>
              <textarea rows={3} placeholder="نظر فنی…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/technical`, { approve: true, note }, 'تایید فنی ثبت شد؛ ارجاع به واحد مالی')}>
                  ✓ تایید → واحد مالی
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/technical`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* ۵. واحد مالی */}
          {(admin || user.role === 'finance') && req.status === 'finance' && (
            <div className="actionbox">
              <p className="actionhint">برآورد هزینه کل پروژه را به ریال ثبت کنید؛ با تایید، پروژه به مجریان واگذار می‌شود.</p>
              <label className="inlabel">برآورد هزینه (ریال) <span className="req">*</span></label>
              <input type="number" min="0" placeholder="مثال: 1850000000" value={estCost} onChange={(e) => setEstCost(e.target.value)} className="ltr" />
              <textarea rows={2} placeholder="توضیح برآورد (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy || estCost === ''}
                  onClick={() => run(`/requests/${id}/finance`, { approve: true, estimated_cost: Number(estCost), note }, 'برآورد ثبت شد؛ ارجاع به مجریان')}
                >
                  ✓ ثبت برآورد و ارجاع به مجریان
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/finance`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* ۶. مجریان */}
          {(admin || user.role === 'executor') && req.status === 'executing' && (
            <div className="actionbox">
              <p className="actionhint">پیشرفت کار را به‌طور دوره‌ای ثبت کنید؛ پس از اتمام، کار را برای سنجش نهایی به دفتر شرکت ارجاع دهید.</p>
              <label className="inlabel">درصد پیشرفت جدید</label>
              <input type="number" min="0" max="100" placeholder="۰ تا ۱۰۰" value={pct} onChange={(e) => setPct(e.target.value)} className="ltr" />
              <textarea rows={2} placeholder="شرح اقدامات انجام‌شده…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn"
                  disabled={busy || pct === ''}
                  onClick={() => run(`/requests/${id}/progress`, { progress_pct: Number(pct), note }, 'پیشرفت ثبت شد')}
                >
                  ثبت پیشرفت
                </button>
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm('کار را کامل‌شده اعلام و به دفتر شرکت ارجاع می‌کنید؟')) {
                      run(`/requests/${id}/submit-final`, { note: note || 'اعلام اتمام کار' }, 'کار برای تحویل نهایی به دفتر شرکت ارجاع شد')
                    }
                  }}
                >
                  ✓ اعلام اتمام کار → دفتر شرکت
                </button>
              </div>
            </div>
          )}

          {/* ۷. دفتر شرکت */}
          {(admin || user.role === 'office') && req.status === 'office_review' && (
            <div className="actionbox">
              <p className="actionhint">درصد پیشرفت واقعی کار را بسنجید و تحویل نهایی را تایید یا برای رفع نقص بازگردانید.</p>
              <label className="inlabel">درصد پیشرفت سنجیده‌شده</label>
              <input type="number" min="0" max="100" placeholder="۰ تا ۱۰۰" value={finalPct} onChange={(e) => setFinalPct(e.target.value)} className="ltr" />
              <textarea rows={2} placeholder="نتیجه بررسی / صورت‌جلسه تحویل…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy || finalPct === ''}
                  onClick={() => run(`/requests/${id}/office`, { approve: true, final_progress_pct: Number(finalPct), note }, 'تحویل نهایی تایید و چرخه کار بسته شد')}
                >
                  ✓ تایید تحویل نهایی
                </button>
                <button
                  className="btn warn"
                  disabled={busy || finalPct === ''}
                  onClick={() => run(`/requests/${id}/office`, { approve: false, final_progress_pct: Number(finalPct), note }, 'درخواست برای رفع نقص به مجریان بازگشت')}
                >
                  ↩ بازگشت برای رفع نقص
                </button>
              </div>
            </div>
          )}

          {!showAction(user, req, admin, isOwner) && (
            <p className="muted">
              در این مرحله، اقدام مربوط به واحد «{stageActor(req.status)}» است. شما فقط می‌توانید روند را مشاهده کنید.
            </p>
          )}
        </div>
      )}

      {/* تاریخچه */}
      <div className="card">
        <h2>تاریخچه چرخه کار</h2>
        <div className="timeline">
          {[...req.logs].reverse().map((l) => (
            <div key={l.id} className={`tl-item ${l.action === 'reject' ? 'bad' : ''}`}>
              <div className="tl-dot" />
              <div className="tl-body">
                <div className="tl-head">
                  <strong>{ACTION_LABELS[l.action] || l.action}</strong>
                  <span className="tl-status">{STATUS_LABELS[l.to_status]}</span>
                  <span className="muted">{l.actor ? l.actor.full_name : '—'}</span>
                  <span className="muted nowrap">{fmtDate(l.created_at)}</span>
                </div>
                {l.note && <div className="tl-note">{l.note}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function shortLabel(s) {
  const map = {
    draft: 'ثبت اولیه',
    pending_approval: 'تایید درخواست‌کننده',
    warehouse: 'انبار',
    technical: 'واحد فنی',
    finance: 'واحد مالی',
    executing: 'اجرا',
    office_review: 'دفتر شرکت',
    completed: 'تحویل نهایی',
  }
  return map[s] || s
}

function stageActor(status) {
  const map = {
    draft: 'درخواست‌کننده',
    pending_approval: 'درخواست‌کننده',
    warehouse: 'انبار',
    technical: 'واحد فنی',
    finance: 'واحد مالی',
    executing: 'مجریان',
    office_review: 'دفتر شرکت',
  }
  return map[status] || status
}

function showAction(user, req, admin, isOwner) {
  const r = user.role
  if ((admin || isOwner) && (req.status === 'draft' || req.status === 'pending_approval')) return true
  if ((admin || r === 'warehouse') && req.status === 'warehouse') return true
  if ((admin || r === 'technical') && req.status === 'technical') return true
  if ((admin || r === 'finance') && req.status === 'finance') return true
  if ((admin || r === 'executor') && req.status === 'executing') return true
  if ((admin || r === 'office') && req.status === 'office_review') return true
  return false
}
