# ---------- مرحله ۱: ساخت فرانت‌اند (Vite) ----------
FROM node:20-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- مرحله ۲: اجرا (پایتون) ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Tehran

# tzdata برای ساعت تهران (زمان‌بند پشتیبان روزانه ۱۶:۰۰) — curl/hlthcheck با پایتون انجام می‌شود
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY scripts/ /app/scripts/
COPY --from=frontend /build/dist /app/frontend/dist

# داده‌های ماندگار (دیتابیس، ضمیمه‌ها، پشتیبان‌ها) با volume روی /data — see docker-compose.yml
ENV WPARSA_DB=sqlite:////data/wparsa.db \
    WPARSA_UPLOADS=/data/uploads \
    WPARSA_BACKUPS=/data/backups \
    WPARSA_AUTOBACKUP=/data/auto_backup
VOLUME /data

EXPOSE 8004
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8004/api/health', timeout=4)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8004"]
