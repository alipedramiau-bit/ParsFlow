import { fmtCountdown } from '../labels'

/** چیپ تایمر معکوس مهلت زمانی — نسخه فشرده برای جدول‌ها؛ شمارش هر ثانیه با re-render والد به‌روز می‌شود
 * dl: آبجکت current_deadline از API (null یعنی تعیین نشده)؛ fetchMs: زمان دریافت داده از سرور برای جبران تاخیر */
export default function DeadlineChip({ dl, fetchMs }) {
  if (!dl) return <span className="dlchip dl-none">—</span>
  if (dl.timer_status === 'pending') return <span className="dlchip dl-pending">شروع نشده</span>
  let rem = dl.remaining_seconds
  if (dl.timer_status === 'running') rem -= (Date.now() - (fetchMs || Date.now())) / 1000
  const st = dl.timer_status === 'running' && rem <= 0 ? 'expired' : dl.timer_status
  if (st === 'expired') return <span className="dlchip dl-expired">⏱ منقضی شده</span>
  if (st === 'paused') return <span className="dlchip dl-paused">⏸ متوقف — {fmtCountdown(dl.remaining_seconds)}</span>
  return <span className="dlchip dl-run">⏱ {fmtCountdown(rem)}</span>
}
