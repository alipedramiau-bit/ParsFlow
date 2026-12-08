/** واحدهای سفارشی مراحل — کش مشترک فهرست واحدها + برچسب‌گذاری کلیدهای مرحله.
    کلید هر مرحله در کل سامانه یک رشته است: کلید بخش ثابت («sales» و…) یا «unit:{id}»
    برای واحد سفارشی؛ همه کامپوننت‌ها برچسب مرحله را از همین ماژول می‌گیرند. */
import { useEffect, useState } from 'react'
import { api } from './api'
import { SECTION_LABELS, SECTION_SHORT } from './labels'

let cache = null // فهرست واحدها — مشترک بین همه کامپوننت‌ها
let pending = null
const listeners = new Set() // هوک‌های useUnits که از تغییر واحدها باخبر می‌شوند

/** دریافت فهرست واحدها (با کش) — force برای تازه‌سازی پس از ساخت/ویرایش/حذف */
export function fetchUnits(force = false) {
  if (!force && cache) return Promise.resolve(cache)
  if (!force && pending) return pending
  pending = api('/stage-units')
    .then((list) => {
      cache = list
      pending = null
      return list
    })
    .catch(() => {
      pending = null
      return cache || []
    })
  return pending
}

function notify() {
  for (const l of listeners) l(cache || [])
}

/** باطل کردن کش و خبر دادن به همه هوک‌ها — پس از هر تغییر واحد باید صدا زده شود */
export function invalidateUnits() {
  return fetchUnits(true).then(notify)
}

/** هوک فهرست واحدها — بار اول از کش، همگام با سرور و همگام با تغییرهای دیگر صفحات */
export function useUnits() {
  const [units, setUnits] = useState(cache || [])
  useEffect(() => {
    const onUpdate = (list) => setUnits(list || [])
    listeners.add(onUpdate)
    fetchUnits().then((list) => setUnits(list || []))
    return () => {
      listeners.delete(onUpdate)
    }
  }, [])
  return units
}

function nameOf(units, id) {
  const u = (units || []).find((x) => x.id === Number(id))
  return u ? u.name : 'واحد سفارشی'
}

export function unitName(units, id) {
  return nameOf(units, id)
}

/** آیا کلید، کلید یک واحد سفارشی است؟ */
export function isUnitKey(key) {
  return typeof key === 'string' && key.startsWith('unit:') && key.slice(5).match(/^\d+$/)
}

/** شناسه واحد از کلید «unit:{id}» */
export function unitIdOf(key) {
  return isUnitKey(key) ? Number(key.slice(5)) : null
}

/** برچسب کامل کلید مرحله — با شماره برای بخش‌های ثابت، نام واحد برای واحدهای سفارشی */
export function stageLabel(units, key) {
  if (isUnitKey(key)) return nameOf(units, unitIdOf(key))
  return SECTION_LABELS[key] || key
}

/** برچسب کوتاه کلید مرحله — چیپ‌ها، دکمه‌های اقدام و دراپ‌داون مقصد */
export function stageShort(units, key) {
  if (isUnitKey(key)) return nameOf(units, unitIdOf(key))
  return SECTION_SHORT[key] || key
}

/** برچسب کوتاه کلید استپر (وضعیت) — کلید تائید نهایی در نوار مراحل final_approval است */
export function flowShort(units, key) {
  if (key === 'final_approval') return 'تائید نهایی'
  return stageShort(units, key)
}

/** برچسب کامل کلید استپر (وضعیت) */
export function flowLabel(units, key) {
  if (key === 'final_approval') return 'تائید نهایی'
  return stageLabel(units, key)
}
