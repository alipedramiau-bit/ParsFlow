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
  hasSection,
} from '../labels'

const STAGE_SHORT = {
  initial: 'درخواست اولیه',
  sales: 'فروش',
  warehouse: 'انبار',
  technical: 'فنی',
  finance: 'مالی',
  final_approval: 'تائید نهایی',
}

const STAGE_ACTOR = {
  initial: 'کارشناس ثبت',
  sales: 'دپارتمان فروش',
  warehouse: 'دپارتمان انبار',
  technical: 'دپارتمان فنی',
  finance: 'دپارتمان مالی',
  final_approval: 'کارشناس تائید نهایی',
}

export default function RequestDetail({ user, id, onBack }) {
  const [req, setReq] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  // فیلدهای اقدام‌ها
  const [note, setNote] = useState('')
  const [estCost, setEstCost] = useState('')
  const [upFiles, setUpFiles] = useState([])

  async function load(showErr = true) {
    try {
      setReq(await api(`/requests/${id}`))
      setError('')
      return true
    } catch (e) {
      if (showErr) setError(e.message)
      return false
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (error && !req) return <div className="alert error">{error}</div>
  if (!req) return <div className="boot">در حال دریافت جزئیات…</div>

  const isManager = user.role === 'manager'
  const isOwner = req.creator && req.creator.id === user.id
  const canUpload = (isManager || isOwner) && !['completed', 'rejected'].includes(req.status)
  const active = !['completed', 'rejected'].includes(req.status)
  const lastReject = [...req.logs].reverse().find((l) => l.action === 'reject')

  async function run(url, body, successMsg) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(url, { method: 'POST', body })
      setNote('')
      const ok = await load(false)
      if (ok) {
        setMsg(successMsg)
      } else {
        // پس از اقدام، درخواست به بخش بعدی رفته و از دید این کاربر خارج شده است
        setMsg(successMsg + ' — درخواست از دید شما خارج شد؛ بازگشت به داشبورد…')
        setTimeout(onBack, 1600)
      }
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

  function rejectWithNote(url, hint) {
    if (!note.trim()) {
      setError(hint || 'برای رد کردن، ثبت دلیل الزامی است')
      return
    }
    run(url, { approve: false, note }, 'درخواست رد شد')
  }

  function withdraw() {
    if (!note.trim()) {
      setError('برای انصراف، ثبت دلیل الزامی است')
      return
    }
    run(`/requests/${id}/reject`, { note }, 'درخواست رد شد')
  }

  const stageIdx = STAGES.indexOf(req.status)
  const isCurrent = (section, status) => req.status === status && hasSection(user, section)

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
      {req.status === 'completed' && (
        <div className="alert success">
          <strong>چرخه کار با تائید نهایی کامل شد.</strong> {req.final_note && <span> — {req.final_note}</span>}
        </div>
      )}

      {/* نوار بخش‌های چرخه کار */}
      {stageIdx >= 0 ? (
        <div className="stepper card">
          {STAGES.map((s, i) => (
            <div key={s} className={`step ${i < stageIdx ? 'done' : ''} ${i === stageIdx ? 'current' : ''}`}>
              <div className="dot">{i < stageIdx ? '✓' : (i + 1).toLocaleString('fa-IR')}</div>
              <div className="steplabel">{STAGE_SHORT[s]}</div>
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
            <span>
              {req.creator ? req.creator.full_name : '—'} ({ROLE_LABELS[req.creator?.role] || '—'})
            </span>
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
            <span className="ilabel">برآورد هزینه (دپارتمان مالی)</span>
            <span className="strong">{fmtMoney(req.estimated_cost)}</span>
          </div>
        </div>
        {req.description && <p className="desc">{req.description}</p>}
      </div>

      {/* یادداشت‌های بخش‌ها */}
      <div className="notes">
        {req.sales_note && (
          <div className="card note">
            <h3>🛒 گزارش دپارتمان فروش</h3>
            <p>{req.sales_note}</p>
          </div>
        )}
        {req.warehouse_note && (
          <div className="card note">
            <h3>📦 گزارش دپارتمان انبار</h3>
            <p>{req.warehouse_note}</p>
          </div>
        )}
        {req.technical_note && (
          <div className="card note">
            <h3>🔧 نظر دپارتمان فنی</h3>
            <p>{req.technical_note}</p>
          </div>
        )}
        {req.finance_note && (
          <div className="card note">
            <h3>💰 توضیح دپارتمان مالی</h3>
            <p>{req.finance_note}</p>
          </div>
        )}
        {req.final_note && (
          <div className="card note">
            <h3>✅ نظر تائید نهایی</h3>
            <p>{req.final_note}</p>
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

      {/* پنل اقدام — فقط برای بخش مربوطه در مرحله مربوطه */}
      {active && (
        <div className="card actioncard">
          <h2>اقدام‌های شما</h2>

          {/* بخش ۱: درخواست اولیه */}
          {(isManager || isOwner) && req.status === 'initial' && (
            <div className="actionbox">
              <p className="actionhint">این درخواست در بخش «درخواست اولیه» است. پس از تکمیل اطلاعات آن را به دپارتمان فروش ارسال کنید یا از درخواست انصراف دهید.</p>
              <textarea rows={2} placeholder="یادداشت (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/submit`, { note }, 'درخواست به دپارتمان فروش ارسال شد')}>
                  ارسال به دپارتمان فروش
                </button>
                <button className="btn danger" disabled={busy} onClick={withdraw}>
                  ✗ انصراف از درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۲: دپارتمان فروش */}
          {isCurrent('sales', 'sales') && (
            <div className="actionbox">
              <p className="actionhint">درخواست را از نظر نیازسنجی و توجیه بررسی کنید؛ با تایید به دپارتمان انبار ارجاع می‌شود.</p>
              <textarea rows={3} placeholder="نتیجه بررسی فروش…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/sales`, { approve: true, note }, 'تایید شد؛ ارجاع به دپارتمان انبار')}>
                  ✓ تایید → دپارتمان انبار
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/sales`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۳: دپارتمان انبار */}
          {isCurrent('warehouse', 'warehouse') && (
            <div className="actionbox">
              <p className="actionhint">میزان تامین تجهیزات را ثبت و درخواست را به دپارتمان فنی ارجاع دهید.</p>
              <textarea rows={3} placeholder="فهرست تجهیزات تامین‌شده / توضیحات…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/warehouse`, { approve: true, note }, 'تامین ثبت شد؛ ارجاع به دپارتمان فنی')}>
                  ✓ تامین شد → دپارتمان فنی
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/warehouse`)}>
                  ✗ امکان تامین نیست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۴: دپارتمان فنی */}
          {isCurrent('technical', 'technical') && (
            <div className="actionbox">
              <p className="actionhint">نظر فنی درباره انجام‌پذیری و نحوه اجرا را ثبت کنید؛ با تایید به دپارتمان مالی ارجاع می‌شود.</p>
              <textarea rows={3} placeholder="نظر فنی…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/technical`, { approve: true, note }, 'تایید فنی ثبت شد؛ ارجاع به دپارتمان مالی')}>
                  ✓ تایید → دپارتمان مالی
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/technical`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۵: دپارتمان مالی */}
          {isCurrent('finance', 'finance') && (
            <div className="actionbox">
              <p className="actionhint">برآورد هزینه کل پروژه را به ریال ثبت کنید؛ با تایید، درخواست به مرحله تائید نهایی می‌رود.</p>
              <label className="inlabel">برآورد هزینه (ریال) <span className="req">*</span></label>
              <input type="number" min="0" placeholder="مثال: 1850000000" value={estCost} onChange={(e) => setEstCost(e.target.value)} className="ltr" />
              <textarea rows={2} placeholder="توضیح برآورد (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy || estCost === ''}
                  onClick={() => run(`/requests/${id}/finance`, { approve: true, estimated_cost: Number(estCost), note }, 'برآورد ثبت شد؛ ارجاع به تائید نهایی')}
                >
                  ✓ ثبت برآورد → تائید نهایی
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/finance`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۶: تائید نهایی */}
          {isCurrent('final', 'final_approval') && (
            <div className="actionbox">
              <p className="actionhint">با تائید شما چرخه کار کامل می‌شود؛ در صورت رد، دلیل باید ثبت شود.</p>
              <textarea rows={2} placeholder="نتیجه بررسی نهایی…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/final`, { approve: true, note }, 'تائید نهایی ثبت شد؛ چرخه کار کامل شد')}>
                  ✓ تائید نهایی چرخه کار
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/final`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {!(
            ((isManager || isOwner) && req.status === 'initial') ||
            isCurrent('sales', 'sales') ||
            isCurrent('warehouse', 'warehouse') ||
            isCurrent('technical', 'technical') ||
            isCurrent('finance', 'finance') ||
            isCurrent('final', 'final_approval')
          ) && (
            <p className="muted">
              در این مرحله، اقدام مربوط به بخش «{STAGE_ACTOR[req.status] || req.status}» است. شما فقط می‌توانید روند را مشاهده کنید.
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
