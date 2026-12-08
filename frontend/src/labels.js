/** برچسب‌ها و ابزارهای نمایش فارسی */

export const STATUS_LABELS = {
  initial: 'درخواست اولیه',
  sales: 'دپارتمان فروش',
  warehouse: 'دپارتمان انبار',
  technical: 'دپارتمان فنی',
  finance: 'دپارتمان مالی',
  final_approval: 'تائید نهایی',
  custom_stage: 'در واحد سفارشی',
  completed: 'تائید و تکمیل‌شده',
  rejected: 'رد شده',
}

export const STATUS_COLORS = {
  initial: '#64748b',
  sales: '#d97706',
  warehouse: '#0891b2',
  technical: '#7c3aed',
  finance: '#c026d3',
  final_approval: '#4f46e5',
  custom_stage: '#0d9488',
  completed: '#16a34a',
  rejected: '#dc2626',
}

/** شش بخش چرخه کار — دامنه دسترسی کاربران را منیجر تعیین می‌کند */
export const SECTION_LABELS = {
  initial: '۱. درخواست اولیه',
  sales: '۲. دپارتمان فروش',
  warehouse: '۳. دپارتمان انبار',
  technical: '۴. دپارتمان فنی',
  finance: '۵. دپارتمان مالی',
  final: '۶. تائید نهایی',
}

export const SECTION_SHORT = {
  initial: 'درخواست اولیه',
  sales: 'فروش',
  warehouse: 'انبار',
  technical: 'فنی',
  finance: 'مالی',
  final: 'تائید نهایی',
}

export const ROLE_LABELS = {
  manager: 'منیجر سامانه',
  user: 'کاربر',
}

export const PRIORITY_LABELS = {
  low: 'کم',
  normal: 'معمولی',
  high: 'زیاد',
  urgent: 'فوری',
}

export const PRIORITY_COLORS = {
  low: '#64748b',
  normal: '#2563eb',
  high: '#d97706',
  urgent: '#dc2626',
}

/** شش بخش اصلی چرخه کار به‌ترتیب — برای نمایش گام‌به‌گام */
export const STAGES = ['initial', 'sales', 'warehouse', 'technical', 'finance', 'final_approval']

export const ACTION_LABELS = {
  create: 'ثبت درخواست اولیه',
  submit: 'ارسال به دپارتمان فروش',
  sales: 'تایید فروش',
  warehouse: 'تامین تجهیزات (انبار)',
  technical: 'تایید فنی',
  finance: 'تایید مالی',
  final: 'تائید نهایی',
  unit: 'اقدام واحد سفارشی',
  reject: 'رد درخواست',
  stage_state: 'ثبت وضعیت مرحله',
  opinion_set: 'ثبت نظر کاربر',
  opinion_updated: 'ویرایش نظر کاربر',
  opinion_removed: 'لغو نظر کاربر',
  deadline_set: 'تعیین مهلت زمانی',
  deadline_paused: 'توقف موقت تایمر',
  deadline_resumed: 'ادامه تایمر',
  deadline_removed: 'حذف مهلت زمانی',
}

/** تبدیل ارقام لاتین به فارسی */
const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹'
export function faDigits(str) {
  return String(str).replace(/[0-9]/g, (d) => FA_DIGITS[Number(d)])
}

/** شمارش معکوس به شکل «۲ روز + ۱۲:۳۰:۰۵» — منفی یعنی از مهلت زمانی گذشته است */
export function fmtCountdown(sec) {
  if (sec === null || sec === undefined) return '—'
  const neg = sec < 0
  const s = Math.abs(Math.floor(sec))
  const d = Math.floor(s / 86400)
  const h = Math.floor((s % 86400) / 3600)
  const m = Math.floor((s % 3600) / 60)
  const ss = s % 60
  const pad = (n) => String(n).padStart(2, '0')
  const clock = `${pad(h)}:${pad(m)}:${pad(ss)}`
  return (neg ? '− ' : '') + faDigits(d > 0 ? `${d} روز + ${clock}` : clock)
}

/** مدت بر حسب دقیقه به شکل «۲ روز و ۵ ساعت» */
export function fmtDuration(minutes) {
  if (minutes === null || minutes === undefined) return '—'
  const d = Math.floor(minutes / 1440)
  const h = Math.round((minutes % 1440) / 60)
  const parts = []
  if (d) parts.push(`${d.toLocaleString('fa-IR')} روز`)
  if (h) parts.push(`${h.toLocaleString('fa-IR')} ساعت`)
  return parts.join(' و ') || '—'
}

/** زمان اجرا بر حسب دقیقه به شکل «۲ روز و ۳ ساعت و ۱۲ دقیقه» — زیر هر مرحله نوار مراحل */
export function fmtElapsed(minutes) {
  if (minutes === null || minutes === undefined) return '—'
  const total = Math.max(Math.round(minutes), 0)
  const d = Math.floor(total / 1440)
  const h = Math.floor((total % 1440) / 60)
  const m = total % 60
  const parts = []
  if (d) parts.push(`${d.toLocaleString('fa-IR')} روز`)
  if (h) parts.push(`${h.toLocaleString('fa-IR')} ساعت`)
  if (m) parts.push(`${m.toLocaleString('fa-IR')} دقیقه`)
  return parts.join(' و ') || 'کمتر از یک دقیقه'
}

/** آیا کاربر به این بخش دسترسی دارد؟ (منیجر همه‌جا مجاز است) */
export function hasSection(user, section) {
  if (!user) return false
  if (user.role === 'manager') return true
  // دسترسی مؤثر: مستقیم + مراحل گروه‌های کاری (بک‌اند در effective_sections می‌فرستد)
  const keys = user.effective_sections || user.sections || []
  return keys.includes(section)
}

export function fmtDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('fa-IR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function fmtSize(bytes) {
  if (bytes === null || bytes === undefined) return ''
  if (bytes < 1024) return bytes + ' بایت'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1).toLocaleString('fa-IR') + ' کیلوبایت'
  return (bytes / (1024 * 1024)).toFixed(1).toLocaleString('fa-IR') + ' مگابایت'
}

/** نگاشت وضعیت درخواست به بخش چرخه کار — برای یافتن مرحله‌های امتیازپذیر از تاریخچه */
export const STATUS_TO_SECTION = {
  initial: 'initial',
  sales: 'sales',
  warehouse: 'warehouse',
  technical: 'technical',
  finance: 'finance',
  final_approval: 'final',
}

/** بازه‌های تحلیل امتیاز کیفیت (از ۱۰۰) — از بالا به پایین بررسی می‌شوند */
export const SCORE_BANDS = [
  { key: 'excellent', label: 'عالی (۹۰ تا ۱۰۰)', min: 90, color: '#16a34a' },
  { key: 'good', label: 'خوب (۷۵ تا ۸۹)', min: 75, color: '#2563eb' },
  { key: 'medium', label: 'متوسط (۶۰ تا ۷۴)', min: 60, color: '#d97706' },
  { key: 'weak', label: 'ضعیف (کمتر از ۶۰)', min: 0, color: '#dc2626' },
]

/** رنگ بازه یک امتیاز */
export function scoreBandColor(score) {
  const band = SCORE_BANDS.find((b) => score >= b.min)
  return band ? band.color : '#dc2626'
}
