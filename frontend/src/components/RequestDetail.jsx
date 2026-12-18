import { Fragment, useEffect, useRef, useState } from 'react'
import { api, downloadFile } from '../api'
import {
  ACTION_LABELS,
  PRIORITY_COLORS,
  PRIORITY_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
  ROLE_LABELS,
  faDigits,
  fmtCountdown,
  fmtDate,
  fmtDuration,
  fmtElapsed,
  fmtSize,
  hasSection,
  scoreBandColor,
} from '../labels'
import { isUnitKey, stageLabel, stageShort, flowShort, useUnits, unitIdOf, unitName } from '../units'
import DeadlineChip from './DeadlineChip'

const STAGE_ACTOR = {
  initial: 'کارشناس ثبت',
  sales: 'دپارتمان فروش',
  warehouse: 'دپارتمان انبار',
  technical: 'دپارتمان فنی',
  finance: 'دپارتمان مالی',
  final_approval: 'کارشناس تائید نهایی',
}

// وضعیت‌های کاری مرحله جاری — کاربران همان بخش (یا منیجر) ثبت می‌کنند
const STAGE_STATES = [
  { key: 'in_progress', label: 'کار در حال انجام', cls: 'ss-progress' },
  { key: 'under_review', label: 'کار در حالت بررسی', cls: 'ss-review' },
  { key: 'stopped', label: 'کار متوقف است', cls: 'ss-stopped' },
]
const STATE_META = Object.fromEntries(STAGE_STATES.map((s) => [s.key, s]))

// ردیف‌های کارت مهلت زمانی — مراحل جریان گروه درخواست (کلید API مهلت زمانی هر مرحله = کلید جریان؛ تائید نهایی «final»)
const DL_STATUS_TEXT = {
  running: 'در حال شمارش',
  paused: 'متوقف موقت',
  expired: 'منقضی شده',
  pending: 'شروع نشده — با ورود درخواست به این مرحله شروع می‌شود',
}

const STATUS_SECTION = {
  initial: 'initial',
  sales: 'sales',
  warehouse: 'warehouse',
  technical: 'technical',
  finance: 'finance',
  final_approval: 'final',
}

/** انتخاب فرزندان برای «ارسال مجزا و همزمان» — فقط وقتی گره فعلی بیش از یک فرزند دارد نمایش داده می‌شود؛
    هر فرزند تیک‌خورده یک شاخهٔ موازی جداگانه می‌سازد (جریان درختی نسخه ۱٫۱۷) */
function ForkPicker({ stage, childrenKeys, forkMap, toggleFork, units }) {
  if (!childrenKeys || childrenKeys.length < 2) return null
  const sel = forkMap[stage] || []
  return (
    <div className="forkbox">
      <span className="inlabel">
        ارسال مجزا به مراحل بعدی <span className="muted">(هر انتخاب تیک‌خورده یک شاخهٔ جداگانهٔ موازی می‌سازد — می‌توانید هر دو را همزمان بفرستید)</span>
      </span>
      <div className="forkchips">
        {childrenKeys.map((k) => (
          <label key={k} className={`forkchip ${sel.includes(k) ? 'sel' : ''}`}>
            <input type="checkbox" checked={sel.includes(k)} onChange={() => toggleFork(stage, k)} />
            {stageLabel(units, k)}
          </label>
        ))}
      </div>
    </div>
  )
}

export default function RequestDetail({ user, id, onBack }) {
  const [req, setReq] = useState(null)
  const units = useUnits()
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  // ناوبری نوار مراحل — دکمه‌های «قبلی/بعدی» زیر هر واحد، واحد مقصد را هایلایت و به دید می‌آورند
  const [focusIdx, setFocusIdx] = useState(-1)
  const stepRefs = useRef([])

  // امتیاز کیفیت مراحل (فقط منیجر)
  const [scores, setScores] = useState([])
  const [scoreDrafts, setScoreDrafts] = useState({})
  const [scoreBusy, setScoreBusy] = useState(false)

  // وضعیت کاری مرحله جاری — پیش‌نویس {state, note} هنگام ویرایش
  const [ssDraft, setSsDraft] = useState(null)
  const [ssBusy, setSsBusy] = useState(false)

  // نظر کاربر درباره بخش ارجاع‌شده — پیش‌نویس متن هنگام نوشتن/ویرایش
  const [opDraft, setOpDraft] = useState(null)
  const [opBusy, setOpBusy] = useState(false)

  // مهلت زمانی مراحل + تایمر معکوس — منیجر تعیین می‌کند؛ کاربران همان بخش با دلیل توقف/ادامه می‌دهند
  const [deadlines, setDeadlines] = useState([])
  const [dlFetchAt, setDlFetchAt] = useState(Date.now()) // زمان دریافت داده — برای جبران تاخیر شمارش
  const [dlDraft, setDlDraft] = useState(null)           // {stage, days, hours, note} فرم تعیین/ویرایش منیجر
  const [dlControl, setDlControl] = useState(null)       // {stage, mode: pause|resume, note} فرم توقف/ادامه
  const [dlBusy, setDlBusy] = useState(false)
  const dlFormRef = useRef(null)
  const dlFormKey = dlControl ? `${dlControl.stage}:${dlControl.mode}` : dlDraft ? `draft:${dlDraft.stage}` : ''
  // فرم توقف/ویرایش دقیقا زیر ردیف همان مرحله باز می‌شود و به مرکز دید اسکرول و فوکوس می‌کند —
  // تا کلیک روی «توقف موقت» همیشه نتیجه قابل مشاهده داشته باشد
  useEffect(() => {
    if (dlFormKey && dlFormRef.current) {
      dlFormRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
      const field = dlFormRef.current.querySelector('textarea, input.dlnote')
      if (field) setTimeout(() => field.focus(), 200)
    }
  }, [dlFormKey])

  // تیک هر ثانیه — شمارش معکوس روی صفحه زنده به‌روز می‌شود
  const [, setTick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 1000)
    return () => clearInterval(t)
  }, [])

  // فیلدهای اقدام‌ها
  const [note, setNote] = useState('')
  const [upFiles, setUpFiles] = useState([])
  const [target, setTarget] = useState('') // مقصد انتخابی در دراپ‌داون «انتقال به مرحله»
  // انتخاب شاخه‌های ارسال مجزا — به ازای هر مرحلهِ با چند فرزند: {کلید مرحله: [فرزندهای تیک‌خورده]}
  const [forkMap, setForkMap] = useState({})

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

  async function reloadDeadlines() {
    try {
      const d = await api(`/requests/${id}/deadlines`)
      setDeadlines(d)
      setDlFetchAt(Date.now())
    } catch {}
  }

  useEffect(() => {
    load()
    reloadDeadlines()
    if (user.role === 'manager') {
      api(`/requests/${id}/scores`)
        .then(setScores)
        .catch(() => {})
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  // با تغییر وضعیت درخواست، انتخاب مقصد و تیک شاخه‌ها به پیش‌فرض برمی‌گردد
  useEffect(() => {
    setTarget('')
    setForkMap({})
  }, [req?.status])

  if (error && !req) return <div className="alert error">{error}</div>
  if (!req) return <div className="boot">در حال دریافت جزئیات…</div>

  const isManager = user.role === 'manager'
  const isOwner = req.creator && req.creator.id === user.id
  const canUpload = (isManager || isOwner) && !['completed', 'rejected'].includes(req.status)
  const active = !['completed', 'rejected'].includes(req.status)
  const lastReject = [...req.logs].reverse().find((l) => l.action === 'reject')
  // کلید مرحله جاری — بخش ثابت یا «unit:{id}» برای واحد سفارشی
  const curKey =
    req.status === 'custom_stage' ? `unit:${req.stage_unit_id}` : STATUS_SECTION[req.status]
  // ثبت وضعیت کاری مرحله: کاربرِ همان بخش/واحدِ فعال (یا منیجر) — روی درخواست‌های تکمیل/ردشده غیرفعال است
  const canSetStageState = active && curKey && (isManager || (user.sections || []).includes(curKey))

  // ---------- نظر کاربر درباره بخش ارجاع‌شده ----------
  const opinions = req.stage_opinions || []
  const currentOpinion = active && curKey ? opinions.find((o) => o.stage_key === curKey) : null
  const otherOpinions = active ? opinions.filter((o) => o.stage_key !== curKey) : opinions
  // ثبت نظر: منیجر یا کاربرِ همان بخش/واحد؛ لغو نظر: نویسنده یا منیجر
  const canWriteOpinion = active && (isManager || (user.sections || []).includes(curKey))
  const canCancelOpinion = !!currentOpinion && (isManager || currentOpinion.author?.id === user.id)

  // مرحله‌های امتیازپذیر: هر مرحله‌ای که در تاریخچه این درخواست کار شده (به ترتیب چرخه) — فقط منیجر امتیاز می‌دهد
  // جریان این درخواست از گروه مراحل — کلیدهای مراحل میانی؛ درخواست‌های قدیمی: گروه اصلی
  const groupSecs = req.stage_group_sections?.length ? req.stage_group_sections : ['sales', 'warehouse', 'technical', 'finance']
  // ساختار درختی گروه — خروجی API (fallback: زنجیره خطی برای گروه‌های بسیار قدیمی)
  const treeNodes =
    req.stage_group_tree && req.stage_group_tree.length ? req.stage_group_tree : groupSecs.map((k, i) => ({ key: k, parent: i === 0 ? null : groupSecs[i - 1] }))
  // نقشه فرزندان هر گره — ریشه‌ها زیر «initial»؛ برگ‌های درخت به تائید نهایی ختم می‌شوند
  const childrenMap = {}
  treeNodes.forEach((n) => {
    const p = n.parent || 'initial'
    ;(childrenMap[p] = childrenMap[p] || []).push(n.key)
  })
  const childrenOf = (key) => childrenMap[key] || []
  // عمق هر گره در درخت — برای تودرتوه نشان دادن فرزندان در نوار مراحل
  const depthOf = {}
  const depthWalk = (key, d) => (childrenMap[key] || []).forEach((c) => {
    depthOf[c] = d
    depthWalk(c, d + 1)
  })
  depthOf.initial = 0
  depthWalk('initial', 1)
  depthOf.final_approval = 1
  // کلیدهای استپر (وضعیت) به‌ترتیب DFS — والد پیش از فرزند؛ درخواست اولیه و تائید نهایی ابتدا و انتها
  const flowKeys = ['initial', ...groupSecs, 'final_approval']
  // شاخه‌های فعال — در جریان تک‌مسیره همان مرحله جاری است؛ پس از انشعاب چند کلید موازی
  const activeBranchKeys = (req.branches || []).filter((b) => b.is_active).map((b) => b.stage_key)
  const currentKeys = activeBranchKeys.length ? activeBranchKeys : curKey && active ? [curKey] : []
  // مرحله‌های تکمیل‌شده — کلیدی که در تاریخچه از آن خارج شده‌ایم (لاگِ مبدأ)؛ کلید تائید نهایی در لاگ‌ها final است
  const logKey = (l, side) => {
    const st = l[`${side}_status`]
    if (!st) return null
    if (st === 'custom_stage') return `unit:${side === 'to' ? l.to_unit_id : l.from_unit_id}`
    return STATUS_SECTION[st]
  }
  const exitedKeys = new Set(req.logs.map((l) => logKey(l, 'from')).filter(Boolean))
  const isNodeDone = (key) => exitedKeys.has(key === 'final_approval' ? 'final' : key)
  const isNodeCurrent = (key) => currentKeys.includes(key === 'final_approval' ? 'final' : key)
  // زمان اجرا و تکمیل هر مرحله (دقیقه) — زیر همان مرحله در نوار مراحل نمایش داده می‌شود
  const durations = req.stage_durations || {}
  const touchedKeys = [...new Set(req.logs.flatMap((l) => [logKey(l, 'from'), logKey(l, 'to')]).filter(Boolean))]
  const scoreableStages = ['initial', ...groupSecs, 'final'].filter((s) => touchedKeys.includes(s))
  const avgScore = scores.length ? scores.reduce((s, x) => s + x.score, 0) / scores.length : null
  // زمان ورود به هر مرحله — اولین لاگی که مقصدش آن مرحله است (تاریخ و ساعت روی نوار مراحل)
  const stageEnter = {}
  req.logs.forEach((l) => {
    const k = logKey(l, 'to')
    if (k && stageEnter[k] === undefined) stageEnter[k] = l.created_at
  })

  // پرش به واحد قبل/بعد در نوار مراحل — واحد مقصد هایلایت و به مرکز دید اسکرول می‌شود
  const gotoStep = (j) => {
    if (j < 0 || j >= flowKeys.length) return
    setFocusIdx(j)
    requestAnimationFrame(() => {
      stepRefs.current[j]?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' })
    })
  }

  async function run(url, body, successMsg) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await api(url, { method: 'POST', body })
      setNote('')
      reloadDeadlines() // با گذار به مرحله بعد، تایمر مهلت زمانی آن مرحله ممکن است شروع شود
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

  async function saveScore(sec) {
    const draft = scoreDrafts[sec] || {}
    if (draft.score === '' || draft.score === undefined) {
      setError('امتیاز را وارد کنید (۰ تا ۱۰۰)')
      return
    }
    setScoreBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/requests/${id}/scores`, { method: 'POST', body: { stage: sec, score: Number(draft.score), note: draft.note || '' } })
      setMsg(`امتیاز «${stageLabel(units, sec)}» ثبت شد`)
      setScores(await api(`/requests/${id}/scores`))
      setScoreDrafts((d) => ({ ...d, [sec]: { score: '', note: '' } }))
    } catch (e) {
      setError(e.message)
    } finally {
      setScoreBusy(false)
    }
  }

  // ثبت وضعیت کاری مرحله جاری (در حال انجام / در حالت بررسی / متوقف) + یک توضیح
  async function saveStageState() {
    setSsBusy(true)
    setError('')
    setMsg('')
    try {
      const updated = await api(`/requests/${id}/stage-state`, { method: 'POST', body: { state: ssDraft.state, note: ssDraft.note || '' } })
      setReq(updated)
      setSsDraft(null)
      setMsg('وضعیت این مرحله با موفقیت ثبت شد')
    } catch (e) {
      setError(e.message)
    } finally {
      setSsBusy(false)
    }
  }

  // ---------- نظر کاربر درباره بخش ارجاع‌شده ----------

  // ثبت یا ویرایش «نظر کاربر» درباره مرحله جاری
  async function saveOpinion() {
    if (!opDraft || !opDraft.trim()) {
      setError('متن نظر را بنویسید')
      return
    }
    setOpBusy(true)
    setError('')
    setMsg('')
    try {
      const updated = await api(`/requests/${id}/opinion`, { method: 'POST', body: { text: opDraft.trim() } })
      setReq(updated)
      setOpDraft(null)
      setMsg('نظر کاربر با موفقیت ثبت شد')
    } catch (e) {
      setError(e.message)
    } finally {
      setOpBusy(false)
    }
  }

  // لغو نظر کاربر مرحله جاری — فقط نویسنده نظر یا منیجر
  async function cancelOpinion() {
    if (!window.confirm('نظر کاربر این مرحله لغو (حذف) شود؟')) return
    setOpBusy(true)
    setError('')
    setMsg('')
    try {
      const updated = await api(`/requests/${id}/opinion`, { method: 'DELETE' })
      setReq(updated)
      setOpDraft(null)
      setMsg('نظر کاربر لغو شد')
    } catch (e) {
      setError(e.message)
    } finally {
      setOpBusy(false)
    }
  }

  // ---------- مهلت زمانی مراحل ----------

  // تعیین/ویرایش مهلت زمانی یک مرحله بر حسب روز و ساعت — فقط منیجر
  async function saveDeadline() {
    const d = dlDraft
    const days = Number(d.days) || 0
    const hours = Number(d.hours) || 0
    if (days + hours <= 0) {
      setError('مدت مهلت زمانی را وارد کنید — روز یا ساعت باید بیشتر از صفر باشد')
      return
    }
    setDlBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/requests/${id}/deadlines`, { method: 'POST', body: { stage: d.stage, days, hours, note: d.note || '' } })
      setDlDraft(null)
      setMsg('مهلت زمانی با موفقیت ثبت شد')
      await reloadDeadlines()
    } catch (e) {
      setError(e.message)
    } finally {
      setDlBusy(false)
    }
  }

  // حذف مهلت زمانی یک مرحله — فقط منیجر
  async function removeDeadline(stage) {
    if (!window.confirm('مهلت زمانی این مرحله حذف شود؟')) return
    setDlBusy(true)
    setError('')
    try {
      await api(`/requests/${id}/deadlines/${stage}`, { method: 'DELETE' })
      setMsg('مهلت زمانی حذف شد')
      await reloadDeadlines()
    } catch (e) {
      setError(e.message)
    } finally {
      setDlBusy(false)
    }
  }

  // توقف موقت یا ادامه تایمر توسط کاربران همان بخش — ثبت دلیل الزامی است
  async function saveDlControl() {
    const d = dlControl
    if (!d.note || d.note.trim().length < 3) {
      setError('ثبت دلیل الزامی است — دلیل توقف یا ادامه را بنویسید (حداقل ۳ نویسه)')
      return
    }
    setDlBusy(true)
    setError('')
    setMsg('')
    try {
      await api(`/requests/${id}/deadlines/${d.stage}/${d.mode}`, { method: 'POST', body: { note: d.note.trim() } })
      setDlControl(null)
      await reloadDeadlines() // اول وضعیت تایمر تازه شود تا چیپ همین لحظه منجمد شود، بعد پیام موفقیت
      setMsg(d.mode === 'pause' ? 'تایمر موقتاً متوقف شد — مدت توقف به انتهای مهلت زمانی اضافه می‌شود' : 'تایمر ادامه یافت')
    } catch (e) {
      setError(e.message)
    } finally {
      setDlBusy(false)
    }
  }

  function withdraw() {
    if (!note.trim()) {
      setError('برای انصراف، ثبت دلیل الزامی است')
      return
    }
    run(`/requests/${id}/reject`, { note }, 'درخواست رد شد')
  }

  // حذف نرم درخواست — فقط منیجر؛ به سطل درخواست‌های حذف‌شده می‌رود
  async function deleteRequest() {
    if (!window.confirm('این درخواست به سطل «درخواست‌های حذف‌شده» می‌رود و می‌توان آن را بازیابی کرد. حذف شود؟')) return
    setBusy(true)
    setError('')
    try {
      await api(`/requests/${id}`, { method: 'DELETE' })
      onBack()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  // آیا این درخواست الان روی شاخهٔ مرحله کلید داده‌شده است و کاربر به آن دسترسی دارد؟
  const isCurrent = (key) => currentKeys.includes(key) && hasSection(user, key)
  // مقصد پیش‌فرض تایید یک مرحله — تک‌فرزندِ همان گره در درخت؛ برگ درخت → تائید نهایی
  const nextOf = (sec) => {
    const kids = childrenOf(sec)
    return kids.length === 1 ? kids[0] : kids.length === 0 ? 'final' : null
  }
  // تیک/برداشتن تیک یک فرزند برای ارسال مجزا
  const toggleFork = (stage, kid) =>
    setForkMap((m) => {
      const cur = m[stage] || []
      return { ...m, [stage]: cur.includes(kid) ? cur.filter((x) => x !== kid) : [...cur, kid] }
    })
  // بدنه ارسال اقدام یک مرحله — اگر فرزندی تیک خورده باشد ارسال مجزا با to_stages انجام می‌شود
  const actionBody = (stage, nextKey) => {
    const sel = forkMap[stage] || []
    const body = { approve: true, note }
    if (sel.length) body.to_stages = sel
    else body.to_stage = dest(nextKey)
    return body
  }
  const forkCount = (stage) => (forkMap[stage] || []).length

  // دراپ‌داون «انتقال به مرحله»: فقط مراحل جریانِ گروه این درخواست به‌جز مرحله فعلی — پیش‌فرض: مرحله بعد
  function destinationSelect(currentKey, nextKey) {
    const allowed = ['initial', ...groupSecs, 'final']
    return (
      <>
        <label className="inlabel">
          انتقال به مرحله <span className="muted">(می‌توانید چند مرحله جلو بروید یا به مرحله قبل برگردید — فقط مراحل گروه «{req.stage_group_name}»)</span>
        </label>
        <select value={target || nextKey} onChange={(e) => setTarget(e.target.value)}>
          {allowed.filter((s) => s !== currentKey).map((s) => (
            <option key={s} value={s}>
              {s === nextKey
                ? `مرحله بعد — ${stageLabel(units, s)}`
                : allowed.indexOf(s) < allowed.indexOf(currentKey)
                  ? `بازگشت به ${stageLabel(units, s)}`
                  : `پرش به ${stageLabel(units, s)}`}
            </option>
          ))}
        </select>
      </>
    )
  }
  // مقصد ثبت اقدام — target انتخاب کاربر؛ خالی یعنی پیش‌فرض (nextKey یک کلید مرحله است)
  const dest = (nextKey) => target || nextKey
  const destMsg = (nextKey) => `ثبت شد؛ ارجاع به «${stageShort(units, dest(nextKey))}»`
  // برچسب مقصد روی دکمه اقدام — وقتی گره چندفرزند است و هنوز مقصدی انتخاب نشده
  const destLabel = (nextKey) => stageShort(units, dest(nextKey)) || 'مقصد انتخابی از فهرست'
  // پیام موفقیت اقدام با درنظرگرفتن تیک ارسال مجزا
  const actionMsg = (stage, nextKey) => {
    const sel = forkMap[stage] || []
    if (sel.length > 1) return `ثبت شد؛ ارسال مجزا به ${sel.length.toLocaleString('fa-IR')} شاخه: ${sel.map((k) => stageShort(units, k)).join(' و ')}`
    if (sel.length === 1) return `ثبت شد؛ ارجاع به «${stageShort(units, sel[0])}»`
    return nextKey ? destMsg(nextKey) : 'ثبت شد'
  }

  return (
    <div className="detail">
      <div className="pagehead">
        <div>
          <button className="btn ghost back" onClick={onBack}>
            ← داشبورد
          </button>
          <h1>{req.title}</h1>
          <p className="muted">
            درخواست شماره <strong className="ltr">{req.code ? req.code.toLocaleString('fa-IR') : '—'}</strong> (شناسه سیستمی{' '}
            {req.id.toLocaleString('fa-IR')}) — سازمان: {req.org_name}
          </p>
        </div>
        <div className="headdanger">
          {isManager && (
            <button className="btn danger" onClick={deleteRequest} disabled={busy}>
              🗑 حذف درخواست
            </button>
          )}
        </div>
        <span className="badge big" style={{ background: STATUS_COLORS[req.status] }}>
          {req.status === 'custom_stage' ? unitName(units, req.stage_unit_id) : STATUS_LABELS[req.status]}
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
              توسط {lastReject.actor ? lastReject.actor.full_name : 'کاربر حذف‌شده'} — دلیل: {lastReject.note || '—'}
            </span>
          )}
        </div>
      )}
      {req.status === 'completed' && (
        <div className="alert success">
          <strong>چرخه کار با تائید نهایی کامل شد.</strong> {req.final_note && <span> — {req.final_note}</span>}
        </div>
      )}

      {/* بنر شاخه‌های موازی — پس از انشعاب درختی، مراحل فعال همزمان نشان داده می‌شوند */}
      {active && activeBranchKeys.length > 1 && (
        <div className="alert info branchnote">
          ⎇ این درخواست به‌طور همزمان در{' '}
          <strong>{activeBranchKeys.length.toLocaleString('fa-IR')} شاخهٔ موازی</strong> در جریان است:{' '}
          {activeBranchKeys.map((k) => stageShort(units, k)).join('، ')} — هر شاخه مستقل توسط بخش خودش تایید یا رد می‌شود و چرخه با تکمیل همه شاخه‌ها به تائید نهایی می‌رسد.
        </div>
      )}

      {/* نوار بخش‌های چرخه کار — ساختار درختی گروه (فرزندان با تودرتویی زیر والد)؛ زیر هر مرحله
          تایمر مهلت زمانی/تاریخ ورود + زمان اجرا؛ مراحل از گروه مراحلِ درخواست می‌آیند */}
      {active || req.status === 'completed' ? (
        <div className="stepper card">
          {flowKeys.map((s, i) => {
            const dl = deadlines.find((x) => x.stage_key === (s === 'final_approval' ? 'final' : s))
            const dur = durations[s === 'final_approval' ? 'final_approval' : s]
            const depth = depthOf[s] || 0
            const done = isNodeDone(s)
            const current = isNodeCurrent(s)
            const kids = childrenOf(s)
            return (
              <div
                key={s}
                ref={(el) => (stepRefs.current[i] = el)}
                data-depth={depth}
                className={`step ${done ? 'done' : ''} ${current ? 'current' : ''} ${focusIdx === i ? 'focused' : ''}`}
              >
                <div className="dot">{done ? '✓' : (i + 1).toLocaleString('fa-IR')}</div>
                <div className="steplabel">{flowShort(units, s)}</div>
                {depth > 0 && <div className="stepparent">↳ زیرمجموعهٔ «{flowShort(units, treeNodes.find((n) => n.key === s)?.parent || 'درخواست اولیه')}»</div>}
                {kids.length > 1 && <div className="stepfork">⎇ انشا به {kids.length.toLocaleString('fa-IR')} شاخه</div>}
                <div className="steptime">
                  {dl ? (
                    <DeadlineChip dl={dl} fetchMs={dlFetchAt} />
                  ) : stageEnter[s] ? (
                    fmtDate(stageEnter[s])
                  ) : (
                    '—'
                  )}
                </div>
                {dur !== undefined && (
                  <div className="stepdur">{current ? `⏱ اجرا تاکنون: ${fmtElapsed(dur)}` : `⏱ اجرا و تکمیل: ${fmtElapsed(dur)}`}</div>
                )}
                <div className="stepnav">
                  <button
                    type="button"
                    className="stepbtn"
                    disabled={i === 0}
                    onClick={() => gotoStep(i - 1)}
                    aria-label={i > 0 ? `واحد قبلی: ${flowShort(units, flowKeys[i - 1])}` : 'واحد قبلی وجود ندارد'}
                  >
                    قبلی
                  </button>
                  <button
                    type="button"
                    className="stepbtn"
                    disabled={i === flowKeys.length - 1}
                    onClick={() => gotoStep(i + 1)}
                    aria-label={i < flowKeys.length - 1 ? `واحد بعدی: ${flowShort(units, flowKeys[i + 1])}` : 'واحد بعدی وجود ندارد'}
                  >
                    بعدی
                  </button>
                </div>
                <div className="connector" />
              </div>
            )
          })}
        </div>
      ) : (
        <div className="muted center">این درخواست رد شده و از چرخه کار خارج است.</div>
      )}

      {/* خلاصه اطلاعات */}
      <div className="card">
        <h2>اطلاعات درخواست</h2>
        <div className="infogrid">
          <div>
            <span className="ilabel">ثبت‌کننده</span>
            <span>
              {req.creator ? req.creator.full_name : 'کاربر حذف‌شده'} ({ROLE_LABELS[req.creator?.role] || '—'})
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

      {/* گزارش واحدهای سفارشی — معادل گزارش بخش‌های ثابت */}
      {(req.stage_notes || []).length > 0 && (
        <div className="notes">
          {(req.stage_notes || []).map((n) => (
            <div key={n.id} className="card note">
              <h3>🧩 گزارش «{unitName(units, n.stage_unit_id)}»</h3>
              <p>{n.body}</p>
              <p className="muted small">
                {n.author ? `ثبت‌کننده: ${n.author.full_name}` : ''} {n.updated_at ? `— ${fmtDate(n.updated_at)}` : ''}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* ضمیمه‌ها */}
      <div className="card">
        <h2>ضمیمه‌ها ({(req.attachments || []).length.toLocaleString('fa-IR')})</h2>
        {(req.attachments || []).length === 0 && <p className="muted">ضمیمه‌ای وجود ندارد.</p>}
        <ul className="attlist">
          {(req.attachments || []).map((a) => (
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

      {/* وضعیت کاری مرحله جاری — ثبت توسط کاربران همان بخش یا منیجر */}
      {(req.stage_state || canSetStageState) && (
        <div className="card">
          <h2>وضعیت کار این مرحله</h2>
          <div className="staterow">
            {req.stage_state ? (
              <>
                <span className={`sschip ${STATE_META[req.stage_state]?.cls || ''}`}>{STATE_META[req.stage_state]?.label || req.stage_state}</span>
                {req.stage_state_note && <span className="statenote">«{req.stage_state_note}»</span>}
                <span className="muted small">
                  {req.stage_state_by ? `ثبت‌کننده: ${req.stage_state_by.full_name}` : ''}
                  {req.stage_state_at ? `${req.stage_state_by ? ' — ' : ''}${fmtDate(req.stage_state_at)}` : ''}
                </span>
              </>
            ) : (
              <span className="muted">برای این مرحله هنوز وضعیتی ثبت نشده است (پیش‌فرض: کار در حال انجام).</span>
            )}
          </div>
          {canSetStageState &&
            (ssDraft ? (
              <div className="stateform">
                <div className="ssoptions">
                  {STAGE_STATES.map((s) => (
                    <button key={s.key} type="button" className={`sschip opt ${ssDraft.state === s.key ? s.cls + ' sel' : ''}`} onClick={() => setSsDraft({ ...ssDraft, state: s.key })}>
                      {s.label}
                    </button>
                  ))}
                </div>
                <textarea
                  rows={2}
                  maxLength={1000}
                  placeholder="دلیل / توضیح وضعیت (اختیاری)…"
                  value={ssDraft.note}
                  onChange={(e) => setSsDraft({ ...ssDraft, note: e.target.value })}
                />
                <div className="formactions">
                  <button className="btn primary" disabled={ssBusy || !ssDraft.state} onClick={saveStageState}>
                    ثبت وضعیت
                  </button>
                  <button className="btn ghost" disabled={ssBusy} onClick={() => setSsDraft(null)}>
                    انصراف
                  </button>
                </div>
              </div>
            ) : (
              <button className="btn small" onClick={() => setSsDraft({ state: req.stage_state || 'in_progress', note: req.stage_state_note || '' })}>
                ثبت / ویرایش وضعیت این مرحله
              </button>
            ))}
        </div>
      )}

      {/* نظر کاربر درباره بخش ارجاع‌شده — ثبت/ویرایش توسط کاربران همان بخش یا منیجر، لغو توسط نویسنده یا منیجر */}
      {(active || opinions.length > 0) && (
        <div className="card">
          <h2>نظر کاربر</h2>
          <p className="muted small">
            نظر شما درباره بخش ارجاع‌شده ({curKey ? stageShort(units, curKey) : '—'}) — نظر ثبت‌شده برای همهٔ بینندگان این درخواست قابل مشاهده است و تا وقتی لغو نشود باقی می‌ماند.
          </p>
          <div className="staterow">
            {currentOpinion ? (
              <>
                <span className="sschip ss-progress">نظر ثبت‌شده</span>
                <span>«{currentOpinion.body}»</span>
                <span className="muted small">
                  {currentOpinion.author ? `ثبت‌کننده: ${currentOpinion.author.full_name}` : ''}
                  {currentOpinion.updated_at ? `${currentOpinion.author ? ' — ' : ''}${fmtDate(currentOpinion.updated_at)}` : ''}
                </span>
              </>
            ) : (
              <span className="muted">
                {active ? 'برای این بخش هنوز نظری ثبت نشده است.' : 'این درخواست از چرخه کار خارج است و نظر جدیدی ثبت نمی‌شود.'}
              </span>
            )}
          </div>
          {canWriteOpinion &&
            (opDraft !== null ? (
              <div className="stateform">
                <textarea
                  rows={3}
                  maxLength={2000}
                  placeholder={currentOpinion ? 'ویرایش نظر کاربر این بخش…' : 'نظر خود را درباره این بخش ارجاع‌شده بنویسید…'}
                  value={opDraft}
                  onChange={(e) => setOpDraft(e.target.value)}
                />
                <div className="formactions">
                  <button className="btn primary" disabled={opBusy || !opDraft.trim()} onClick={saveOpinion}>
                    {currentOpinion ? 'ثبت ویرایش نظر' : 'ثبت نظر'}
                  </button>
                  <button className="btn ghost" disabled={opBusy} onClick={() => setOpDraft(null)}>
                    انصراف
                  </button>
                </div>
              </div>
            ) : (
              <div className="formactions">
                <button className="btn small" disabled={opBusy} onClick={() => setOpDraft(currentOpinion ? currentOpinion.body : '')}>
                  {currentOpinion ? 'ویرایش نظر کاربر' : 'نوشتن نظر کاربر'}
                </button>
                {canCancelOpinion && (
                  <button className="btn small danger" disabled={opBusy} onClick={cancelOpinion}>
                    ✕ لغو نظر کاربر
                  </button>
                )}
              </div>
            ))}
          {otherOpinions.length > 0 && (
            <div className="opinionlist">
              <div className="muted small">نظرهای مراحل دیگر این درخواست:</div>
              {otherOpinions.map((o) => (
                <div key={o.id} className="opinionrow">
                  <strong>{stageShort(units, o.stage_key) || o.stage_key}:</strong> «{o.body}»
                  <span className="muted small">
                    {' '}— {o.author ? o.author.full_name : 'کاربر حذف‌شده'} ({fmtDate(o.updated_at || o.created_at)})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* مهلت زمانی مراحل + تایمر معکوس — منیجر تعیین می‌کند؛ کاربران همان بخش با دلیل توقف/ادامه می‌دهند */}
      <div className="card dlcard">
        <h2>مهلت زمانی مراحل و تایمر معکوس</h2>
        <p className="muted small">
          منیجر برای هر مرحله مدت زمان (روز و ساعت) تعیین می‌کند؛ تایمر مرحله جاری بلافاصله شروع می‌شود و تایمر مراحل آینده با ورود درخواست به آن مرحله خودکار فعال می‌گردد. کاربران هر بخش می‌توانند تایمر را با ثبت دلیل موقتاً متوقف یا دوباره ادامه دهند — مدت هر توقف به انتهای مهلت زمانی اضافه می‌شود و در تاریخچه ثبت می‌ماند.
        </p>
        <div className="dlrows">
          {['initial', ...groupSecs, 'final'].map((sec) => {
            const dl = deadlines.find((x) => x.stage_key === sec)
            let rem = null
            if (dl && dl.timer_status === 'running') rem = dl.remaining_seconds - (Date.now() - dlFetchAt) / 1000
            if (dl && dl.timer_status === 'paused') rem = dl.remaining_seconds
            const st = !dl ? null : dl.timer_status === 'running' && rem <= 0 ? 'expired' : dl.timer_status
            const canControl = dl && dl.is_started && active && (isManager || (user.sections || []).includes(sec))
            return (
              <Fragment key={sec}>
                <div className={`dlrow ${dlFormKey.includes(sec) ? 'openform' : ''}`}>
                  <div className="dlstage">{stageLabel(units, sec)}</div>
                  <div className="dltimer">
                    {dl ? (
                      <>
                        <span className={`dlchip dl-${st}`}>
                          {st === 'expired' ? '⏱ منقضی شده' : st === 'pending' ? '⏱ شروع نشده' : st === 'paused' ? `⏸ متوقف — ${fmtCountdown(rem)}` : `⏱ ${fmtCountdown(rem)}`}
                        </span>
                        <span className="muted small">مدت: {fmtDuration(dl.duration_minutes)}</span>
                        {dl.paused_minutes > 0 && <span className="muted small">جمع توقف‌ها: {faDigits(Math.round(dl.paused_minutes))} دقیقه</span>}
                      </>
                    ) : (
                      <span className="muted small">مهلت زمانی تعیین نشده است</span>
                    )}
                  </div>
                  <div className="dlactions">
                    {isManager && (
                      <>
                        <button
                          className="btn small"
                          disabled={dlBusy}
                          onClick={() => setDlDraft({ stage: sec, days: dl ? Math.floor(dl.duration_minutes / 1440) : '', hours: dl ? Math.round((dl.duration_minutes % 1440) / 60) : '', note: '' })}
                        >
                          {dl ? 'ویرایش مهلت زمانی' : 'تعیین مهلت زمانی'}
                        </button>
                        {dl && (
                          <button className="btn small danger" disabled={dlBusy} onClick={() => removeDeadline(sec)}>
                            حذف
                          </button>
                        )}
                      </>
                    )}
                    {canControl && (
                      <button
                        className={`btn small ${dl.timer_status === 'paused' ? 'primary' : ''}`}
                        disabled={dlBusy}
                        onClick={() => setDlControl({ stage: sec, mode: dl.timer_status === 'paused' ? 'resume' : 'pause', note: '' })}
                      >
                        {dl.timer_status === 'paused' ? '▶ ادامه تایمر' : '⏸ توقف موقت'}
                      </button>
                    )}
                  </div>
                  <div className="dlhint muted small">{dl ? DL_STATUS_TEXT[st] : ''}</div>
                </div>
                {/* فرم‌ها بلافاصله زیر ردیف همان مرحله باز می‌شوند — نه انتهای کارت، تا از دید خارج نباشند */}
                {dlDraft && dlDraft.stage === sec && (
                  <div className="dlform" ref={dlFormRef}>
                    <strong>{stageLabel(units, dlDraft.stage)}</strong>
                    <div className="dlduration">
                      <label>
                        روز
                        <input type="number" min="0" max="365" value={dlDraft.days} onChange={(e) => setDlDraft({ ...dlDraft, days: e.target.value })} />
                      </label>
                      <label>
                        ساعت
                        <input type="number" min="0" max="23" value={dlDraft.hours} onChange={(e) => setDlDraft({ ...dlDraft, hours: e.target.value })} />
                      </label>
                    </div>
                    <input
                      className="dlnote"
                      placeholder="توضیح مهلت زمانی (اختیاری)…"
                      maxLength={1000}
                      value={dlDraft.note}
                      onChange={(e) => setDlDraft({ ...dlDraft, note: e.target.value })}
                    />
                    <div className="formactions">
                      <button className="btn primary" disabled={dlBusy} onClick={saveDeadline}>
                        {deadlines.some((x) => x.stage === dlDraft.stage) ? 'ثبت ویرایش' : 'ثبت مهلت زمانی'}
                      </button>
                      <button className="btn ghost" disabled={dlBusy} onClick={() => setDlDraft(null)}>
                        انصراف
                      </button>
                    </div>
                  </div>
                )}
                {dlControl && dlControl.stage === sec && (
                  <div className="dlform" ref={dlFormRef}>
                    <strong>
                      {dlControl.mode === 'pause' ? 'توقف موقت تایمر «' : 'ادامه تایمر «'}
                      {stageLabel(units, dlControl.stage)}» — ثبت دلیل الزامی است
                    </strong>
                    <textarea
                      rows={2}
                      maxLength={1000}
                      placeholder={dlControl.mode === 'pause' ? 'چرا کار این مرحله موقتاً متوقف می‌شود؟' : 'چرا تایمر ادامه پیدا می‌کند؟'}
                      value={dlControl.note}
                      onChange={(e) => setDlControl({ ...dlControl, note: e.target.value })}
                    />
                    <div className="formactions">
                      <button className="btn primary" disabled={dlBusy} onClick={saveDlControl}>
                        {dlControl.mode === 'pause' ? 'ثبت توقف موقت' : 'ثبت و ادامه تایمر'}
                      </button>
                      <button className="btn ghost" disabled={dlBusy} onClick={() => setDlControl(null)}>
                        انصراف
                      </button>
                    </div>
                  </div>
                )}
              </Fragment>
            )
          })}
        </div>
      </div>

      {/* امتیاز کیفیت مراحل — فقط منیجر، از ۱۰۰ */}
      {isManager && (
        <div className="card">
          <h2>امتیاز کیفیت مراحل (از ۱۰۰)</h2>
          <p className="muted small">
            کیفیت کار هر بخش در این درخواست را تخمین بزنید و امتیاز دهید؛ امتیاز هر مرحله قابل ویرایش است (آخرین امتیاز معتبر است) و در گزارش «تحلیل امتیازها» جمع می‌شود.
          </p>
          {scoreableStages.length === 0 ? (
            <p className="muted">هنوز مرحله‌ای در این درخواست کار نشده تا امتیاز بگیرد.</p>
          ) : (
            <div className="scorerows">
              {scoreableStages.map((sec) => {
                const existing = scores.find((s) => s.stage === sec)
                const draft = scoreDrafts[sec] || {}
                return (
                  <div key={sec} className="scorerow">
                    <div className="scorewho">
                      <strong>{stageLabel(units, sec)}</strong>
                      {existing && (
                        <span className="scorechip" style={{ background: scoreBandColor(existing.score) }}>
                          {existing.score.toLocaleString('fa-IR')}
                        </span>
                      )}
                      {existing && <span className="muted small">آخرین ثبت: {fmtDate(existing.updated_at || existing.created_at)}</span>}
                    </div>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      className="ltr scoreinput"
                      placeholder="۰ تا ۱۰۰"
                      value={draft.score ?? ''}
                      onChange={(e) => setScoreDrafts({ ...scoreDrafts, [sec]: { ...draft, score: e.target.value } })}
                    />
                    <input
                      className="scorenote"
                      placeholder="توضیح (اختیاری)…"
                      value={draft.note ?? ''}
                      onChange={(e) => setScoreDrafts({ ...scoreDrafts, [sec]: { ...draft, note: e.target.value } })}
                    />
                    <button
                      className="btn small primary"
                      disabled={scoreBusy || draft.score === '' || draft.score === undefined || Number(draft.score) < 0 || Number(draft.score) > 100}
                      onClick={() => saveScore(sec)}
                    >
                      {existing ? 'ویرایش امتیاز' : 'ثبت امتیاز'}
                    </button>
                  </div>
                )
              })}
            </div>
          )}
          {scores.length > 0 && (
            <p className="scoreavg">
              میانگین امتیاز این درخواست: <strong>{avgScore.toLocaleString('fa-IR', { maximumFractionDigits: 1 })}</strong> از ۱۰۰ —{' '}
              {scores.length.toLocaleString('fa-IR')} مرحله امتیاز گرفته است
            </p>
          )}
        </div>
      )}

      {/* پنل اقدام — فقط برای بخش مربوطه در مرحله مربوطه */}
      {active && (
        <div className="card actioncard">
          <h2>اقدام‌های شما</h2>

          {/* بخش ۱: درخواست اولیه */}
          {(isManager || isOwner) && req.status === 'initial' && (
            <div className="actionbox">
              <p className="actionhint">
                این درخواست در بخش «درخواست اولیه» است. مرحله مقصد را انتخاب کنید (پیش‌فرض: نخستین مرحله گروه «{req.stage_group_name}»)؛ اگر ریشه‌های درخت چند مرحله باشند می‌توانید با تیک زدن چند مرحله، درخواست را همزمان و مجزا به هر شاخه بفرستید — یا از درخواست انصراف دهید.
              </p>
              <ForkPicker stage="initial" childrenKeys={childrenOf('initial')} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect('initial', groupSecs[0])}
              <textarea rows={2} placeholder="یادداشت (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() =>
                    run(
                      `/requests/${id}/submit`,
                      (() => {
                        const sel = forkMap['initial'] || []
                        if (sel.length) return { note, to_stages: sel }
                        return { note, to_stage: dest(groupSecs[0]) }
                      })(),
                      actionMsg('initial', groupSecs[0]),
                    )
                  }
                >
                  {forkCount('initial') > 1
                    ? `⎇ ارسال مجزا به ${forkCount('initial').toLocaleString('fa-IR')} شاخه`
                    : `ارسال به «${stageShort(units, (forkMap['initial'] || [])[0]) || stageShort(units, dest(groupSecs[0]))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={withdraw}>
                  ✗ انصراف از درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۲: دپارتمان فروش */}
          {isCurrent('sales') && (
            <div className="actionbox">
              <p className="actionhint">درخواست را از نظر نیازسنجی و توجیه بررسی کنید — اگر این مرحله در درخت گروه چند فرزند دارد می‌توانید درخواست را همزمان و مجزا به چند شاخه بفرستید؛ پیش‌فرض تک‌فرزندِ گره (یا تائید نهایی برای برگ درخت) و پرش/بازگشت هم از دراپ‌داون ممکن است.</p>
              <ForkPicker stage="sales" childrenKeys={childrenOf('sales')} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect('sales', nextOf('sales'))}
              <textarea rows={3} placeholder="نتیجه بررسی فروش…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/sales`, actionBody('sales', nextOf('sales')), actionMsg('sales', nextOf('sales')))}
                >
                  {forkCount('sales') > 1
                    ? `⎇ ثبت و ارسال مجزا به ${forkCount('sales').toLocaleString('fa-IR')} شاخه`
                    : `✓ ثبت و انتقال به «${destLabel(nextOf('sales'))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/sales`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۳: دپارتمان انبار */}
          {isCurrent('warehouse') && (
            <div className="actionbox">
              <p className="actionhint">میزان تامین تجهیزات را ثبت کنید — اگر این مرحله چند فرزند دارد با تیک چند مرحله، درخواست همزمان و مجزا به شاخه‌ها می‌رود؛ پیش‌فرض مرحله بعد جریان است و پرش/بازگشت هم ممکن است.</p>
              <ForkPicker stage="warehouse" childrenKeys={childrenOf('warehouse')} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect('warehouse', nextOf('warehouse'))}
              <textarea rows={3} placeholder="فهرست تجهیزات تامین‌شده / توضیحات…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/warehouse`, actionBody('warehouse', nextOf('warehouse')), actionMsg('warehouse', nextOf('warehouse')))}
                >
                  {forkCount('warehouse') > 1
                    ? `⎇ ثبت و ارسال مجزا به ${forkCount('warehouse').toLocaleString('fa-IR')} شاخه`
                    : `✓ ثبت و انتقال به «${destLabel(nextOf('warehouse'))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/warehouse`)}>
                  ✗ امکان تامین نیست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۴: دپارتمان فنی */}
          {isCurrent('technical') && (
            <div className="actionbox">
              <p className="actionhint">نظر فنی درباره انجام‌پذیری و نحوه اجرا را ثبت کنید — در درخت چندفرزندی، انتخاب چند مقصد یعنی ارسال همزمان و مجزا به هر شاخه؛ پیش‌فرض مرحله بعد جریان است.</p>
              <ForkPicker stage="technical" childrenKeys={childrenOf('technical')} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect('technical', nextOf('technical'))}
              <textarea rows={3} placeholder="نظر فنی…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/technical`, actionBody('technical', nextOf('technical')), actionMsg('technical', nextOf('technical')))}
                >
                  {forkCount('technical') > 1
                    ? `⎇ ثبت و ارسال مجزا به ${forkCount('technical').toLocaleString('fa-IR')} شاخه`
                    : `✓ ثبت و انتقال به «${destLabel(nextOf('technical'))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/technical`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۵: دپارتمان مالی */}
          {isCurrent('finance') && (
            <div className="actionbox">
              <p className="actionhint">توضیح تایید مالی را ثبت کنید — در درخت چندفرزندی می‌توانید درخواست را همزمان و مجزا به چند شاخه بفرستید؛ برگ درخت به‌طور خودکار به تائید نهایی ختم می‌شود.</p>
              <ForkPicker stage="finance" childrenKeys={childrenOf('finance')} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect('finance', nextOf('finance'))}
              <textarea rows={2} placeholder="توضیح تایید مالی (اختیاری)…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/finance`, actionBody('finance', nextOf('finance')), actionMsg('finance', nextOf('finance')))}
                >
                  {forkCount('finance') > 1
                    ? `⎇ ثبت و ارسال مجزا به ${forkCount('finance').toLocaleString('fa-IR')} شاخه`
                    : `✓ ثبت تایید مالی و انتقال به «${destLabel(nextOf('finance'))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/finance`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* مرحله واحد سفارشی — اقدام کاربران همان واحد (یا منیجر) */}
          {curKey && isUnitKey(curKey) && currentKeys.includes(curKey) && (
            <div className="actionbox">
              <p className="actionhint">
                این درخواست در مرحله واحد «{unitName(units, unitIdOf(curKey))}» است. گزارش اقدام را ثبت کنید و مرحله مقصد را انتخاب کنید (پیش‌فرض مرحله بعد درخت جریان) — انتخاب چند فرزند یعنی ارسال مجزا و موازی به هر شاخه.
              </p>
              <ForkPicker stage={curKey} childrenKeys={childrenOf(curKey)} forkMap={forkMap} toggleFork={toggleFork} units={units} />
              {destinationSelect(curKey, nextOf(curKey))}
              <textarea rows={3} placeholder={`گزارش واحد «${unitName(units, unitIdOf(curKey))}»…`} value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() => run(`/requests/${id}/unit/${unitIdOf(curKey)}`, actionBody(curKey, nextOf(curKey)), actionMsg(curKey, nextOf(curKey)))}
                >
                  {forkCount(curKey) > 1
                    ? `⎇ ثبت و ارسال مجزا به ${forkCount(curKey).toLocaleString('fa-IR')} شاخه`
                    : `✓ ثبت و انتقال به «${destLabel(nextOf(curKey))}»`}
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/unit/${unitIdOf(curKey)}`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {/* بخش ۶: تائید نهایی */}
          {isCurrent('final') && (
            <div className="actionbox">
              <p className="actionhint">با «تائید نهایی چرخه کار» درخواست تکمیل می‌شود؛ یا مرحله‌ای برای بازگشت انتخاب کنید تا درخواست برای بررسی مجدد به آن بخش برود — رد با ثبت دلیل هم ممکن است.</p>
              <label className="inlabel">
                بازگشت به مرحله <span className="muted">(خالی = تائید نهایی و پایان چرخه)</span>
              </label>
              <select value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">— بدون بازگشت: تائید نهایی و اتمام چرخه —</option>
                {['initial', ...groupSecs].map((s) => (
                  <option key={s} value={s}>بازگشت به {stageLabel(units, s)}</option>
                ))}
              </select>
              <textarea rows={2} placeholder="نتیجه بررسی نهایی…" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="btngroup">
                <button className="btn primary" disabled={busy} onClick={() => run(`/requests/${id}/final`, { approve: true, note }, 'تائید نهایی ثبت شد؛ چرخه کار کامل شد')}>
                  ✓ تائید نهایی چرخه کار
                </button>
                <button
                  className="btn"
                  disabled={busy || !target}
                  onClick={() => run(`/requests/${id}/final`, { approve: true, note, to_stage: target }, `درخواست به «${stageShort(units, target)}» بازگشت`)}
                >
                  ↩ بازگشت به مرحله انتخاب‌شده
                </button>
                <button className="btn danger" disabled={busy} onClick={() => rejectWithNote(`/requests/${id}/final`)}>
                  ✗ رد درخواست
                </button>
              </div>
            </div>
          )}

          {!(
            ((isManager || isOwner) && req.status === 'initial') ||
            isCurrent('sales') ||
            isCurrent('warehouse') ||
            isCurrent('technical') ||
            isCurrent('finance') ||
            isCurrent('final') ||
            (curKey && isUnitKey(curKey))
          ) && (
            <p className="muted">
              در این مرحله، اقدام مربوط به «{req.status === 'custom_stage' ? `واحد ${unitName(units, req.stage_unit_id)}` : STAGE_ACTOR[req.status] || req.status}» است. شما فقط می‌توانید روند را مشاهده کنید.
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
                  <strong>
                    {l.action === 'unit' && l.to_unit_id ? `اقدام واحد «${unitName(units, l.to_unit_id)}»` : ACTION_LABELS[l.action] || l.action}
                  </strong>
                  <span className="tl-status">
                    {l.to_status === 'custom_stage' ? `واحد «${unitName(units, l.to_unit_id)}»` : STATUS_LABELS[l.to_status]}
                  </span>
                  <span className="muted">{l.actor ? l.actor.full_name : 'کاربر حذف‌شده'}</span>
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
