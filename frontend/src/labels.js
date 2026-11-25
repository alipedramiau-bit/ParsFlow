/** برچسب‌ها و ابزارهای نمایش فارسی */

export const STATUS_LABELS = {
  draft: 'درخواست اولیه',
  pending_approval: 'در انتظار تایید درخواست‌کننده',
  warehouse: 'انبار — تامین تجهیزات',
  technical: 'واحد فنی — نظارت و تایید',
  finance: 'واحد مالی — برآورد هزینه',
  executing: 'در دست اجرا — مجریان',
  office_review: 'بررسی دفتر شرکت — تحویل نهایی',
  completed: 'تحویل نهایی شده',
  rejected: 'رد شده',
}

export const STATUS_COLORS = {
  draft: '#64748b',
  pending_approval: '#d97706',
  warehouse: '#0891b2',
  technical: '#7c3aed',
  finance: '#c026d3',
  executing: '#2563eb',
  office_review: '#4f46e5',
  completed: '#16a34a',
  rejected: '#dc2626',
}

export const ROLE_LABELS = {
  admin: 'مدیر سیستم',
  requester: 'درخواست‌کننده',
  warehouse: 'انبار',
  technical: 'واحد فنی',
  finance: 'واحد مالی',
  executor: 'مجری',
  office: 'دفتر شرکت',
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

/** مراحل اصلی چرخه کار به‌ترتیب — برای نمایش گام‌به‌گام */
export const STAGES = [
  'draft',
  'pending_approval',
  'warehouse',
  'technical',
  'finance',
  'executing',
  'office_review',
  'completed',
]

export const ACTION_LABELS = {
  create: 'ثبت درخواست',
  submit: 'ارسال برای تایید',
  approve: 'تایید شروع چرخه',
  reject: 'رد درخواست',
  warehouse: 'تامین تجهیزات (انبار)',
  technical: 'تایید فنی',
  finance: 'برآورد هزینه (مالی)',
  progress: 'ثبت پیشرفت',
  final_submit: 'اعلام اتمام کار',
  office: 'تحویل نهایی (دفتر)',
  office_return: 'بازگشت برای رفع نقص',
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
