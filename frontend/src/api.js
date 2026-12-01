const TOKEN_KEY = 'wparsa_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

/** فراخوانی API بک‌اند؛ خطاها با پیام فارسی پرتاب می‌شوند */
export async function api(path, { method = 'GET', body, formData } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (body) headers['Content-Type'] = 'application/json'

  const res = await fetch('/api' + path, {
    method,
    headers,
    body: formData ? formData : body ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    let detail = res.status === 401 ? 'نشست شما منقضی شده؛ دوباره وارد شوید' : 'خطا در ارتباط با سرور'
    try {
      const j = await res.json()
      if (typeof j.detail === 'string') detail = j.detail
      else if (Array.isArray(j.detail)) detail = j.detail.map((e) => e.msg || '').join(' | ')
    } catch {}
    if (res.status === 401) window.dispatchEvent(new CustomEvent('wparsa:session-expired'))
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  return res.json()
}

/** دانلود فایل از مسیر دلخواه API با هدر توکن و ذخیره به‌صورت فایل */
export async function fetchToDisk(path, name) {
  const res = await fetch('/api' + path, {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!res.ok) {
    alert('دانلود فایل ناموفق بود')
    return
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

/** دانلود ضمیمه با هدر توکن و ذخیره به‌صورت فایل */
export async function downloadFile(id, name) {
  return fetchToDisk(`/attachments/${id}/download`, name)
}
