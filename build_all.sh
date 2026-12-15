#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ID="${APP_IDENTIFIER:-HOT-123456789-1.0}"
if [[ "$APP_ID" != HOT-* ]]; then
  APP_ID="HOT-${APP_ID}-1.0"
fi
export VITE_APP_IDENTIFIER="$APP_ID"

echo "============================================================"
echo " Building HOT Recharge Web, Mobile & Android APK ($APP_ID)"
if [[ -n "${VITE_API_BASE_URL:-}" ]]; then
  echo " Mobile API Base URL: $VITE_API_BASE_URL"
fi
echo "============================================================"

cd "$ROOT_DIR/frontend"
npm install
npm run lint
npm run build
npm run build -- --mode mobile
npx cap sync android

mkdir -p "$ROOT_DIR/binaries"
cd "$ROOT_DIR/frontend/android"
chmod +x gradlew
./gradlew assembleDebug

APK_SRC="$ROOT_DIR/frontend/android/app/build/outputs/apk/debug/app-debug.apk"
APK_DST="$ROOT_DIR/binaries/${APP_ID}.apk"
if [[ -f "$APK_SRC" ]]; then
  cp "$APK_SRC" "$APK_DST"
  echo "APK copied to $APK_DST"
else
  echo "ERROR: APK not found at $APK_SRC" >&2
  exit 1
fi
