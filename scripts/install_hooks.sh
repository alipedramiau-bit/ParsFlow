#!/usr/bin/env bash
# نصب هوک‌های گیت WPARSA — هوک pre-push پیش از هر push از دیتابیس پشتیبان می‌گیرد
set -e
repo="$(git rev-parse --show-toplevel)"
cp "$repo/scripts/git-pre-push" "$repo/.git/hooks/pre-push"
chmod +x "$repo/.git/hooks/pre-push"
echo "✅ هوک pre-push نصب شد — هر push پیش از ارسال، دیتابیس را در backend/backups/ پشتیبان می‌گیرد"
