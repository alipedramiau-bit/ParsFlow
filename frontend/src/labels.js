/** برچسب‌ها و ابزارهای نمایش فارسی */

export const STATUS_LABELS = {
  initial: 'درخواست اولیه',
  sales: 'دپارتمان فروش',
  warehouse: 'دپارتمان انبار',
  technical: 'دپارتمان فنی',
  finance: 'دپارتمان مالی',
  final_approval: 'تائید نهایی',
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
  finance: 'برآورد و تایید مالی',
  final: 'تائید نهایی',
  reject: 'رد درخواست',
  stage_state: 'ثبت وضعیت مرحله',
}

/** آیا کاربر به این بخش دسترسی دارد؟ (منیجر همه‌جا مجاز است) */
export function hasSection(user, section) {
  if (!user) return false
  if (user.role === 'manager') return true
  return (user.sections || []).includes(section)
}

export function fmtMoney(n) {
  if (n === null || n === undefined) return '—'
  return n.toLocaleString('fa-IR') + ' ریال'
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
