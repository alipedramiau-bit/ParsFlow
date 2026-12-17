/** مرز خطای React (ErrorBoundary) — هر خطای رندر (مثل ReferenceError متغیر تعریف‌نشده یا
    خواندن فیلد undefined) کل صفحه را سفید نمی‌کند؛ پیام فارسی با جزئیات خطا، دکمه «تلاش دوباره»
    (بازنشانی همان بخش) و «بارگذاری کامل صفحه» نمایش داده می‌شود و نوار بالای سامانه سالم می‌ماند
    تا کاربر بتواند به بخش دیگری برود. کلید کامپوننت در App با نام نما عوض می‌شود تا با هر
    جابه‌جایی بین صفحات، وضعیت خطا از نو نشده و اگر خطا مربوط به همان صفحه بود دوباره گرفته شود. */
import { Component } from 'react'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    // ردپای خطا در کنسول برای اشکال‌زدایی — نمایش به کاربر با کارت پایین
    console.error('خطای رندر در پارس‌فلو:', error, info && info.componentStack)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="card" style={{ margin: '3rem auto', maxWidth: 680, textAlign: 'center', padding: '2rem' }}>
          <h2 style={{ marginBottom: '0.75rem' }}>⚠️ خطای غیرمنتظره در نمایش این بخش</h2>
          <p className="muted">
            نمایش این صفحه با خطا مواجه شد — بقیه سامانه سالم است و از نوار بالای صفحه می‌توانید به بخش دیگری بروید.
            با «تلاش دوباره» همان بخش از نو باز می‌شود؛ اگر خطا تکرار شد، صفحه را کامل بارگذاری کنید یا به پشتیبانی
            متن خطای زیر را اعلام کنید.
          </p>
          <pre
            className="muted small"
            style={{ direction: 'ltr', textAlign: 'left', overflowX: 'auto', border: '1px solid #ddd', borderRadius: 8, padding: '0.75rem' }}
          >
            {String((this.state.error && this.state.error.message) || this.state.error)}
          </pre>
          <div className="formactions" style={{ justifyContent: 'center' }}>
            <button className="btn primary" onClick={() => this.setState({ error: null })}>
              تلاش دوباره
            </button>
            <button className="btn ghost" onClick={() => window.location.reload()}>
              بارگذاری کامل صفحه
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
